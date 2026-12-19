#include "StarshipGameMode.h"
#include "LaunchSiteProps.h"
#include "RolloutTransportActor.h"
#include "AerialLaunchDirector.h"
#include "TowerKitActor.h"
#include "StarshipCinematicCamera.h"
#include "StarshipHUD.h"
#include "StarshipLanding.h"
#include "StarshipPawn.h"
#include "StarshipPlayerController.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/ExponentialHeightFogComponent.h"
#include "Components/SkyAtmosphereComponent.h"
#include "Components/SkyLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Components/VolumetricCloudComponent.h"
#include "Engine/DirectionalLight.h"
#include "Engine/ExponentialHeightFog.h"
#include "Engine/PostProcessVolume.h"
#include "Engine/SkyLight.h"
#include "Engine/StaticMesh.h"
#include "Engine/StaticMeshActor.h"
#include "EngineUtils.h"
#include "Kismet/GameplayStatics.h"
#include "Misc/PackageName.h"

namespace StarshipGameModePrivate
{
	FlightCore::EBody ParseBody(const FString& S)
	{
		if (S == TEXT("moon")) { return FlightCore::EBody::Moon; }
		if (S == TEXT("mars")) { return FlightCore::EBody::Mars; }
		return FlightCore::EBody::Earth;
	}

	// Metres east/south (Unreal X/Y) to FlightCore x east / z south.
	void PadToFlightCore(const FPadInfo* Pad, double& OutX, double& OutZ)
	{
		OutX = Pad ? Pad->LocalM.X : 0.0;
		OutZ = Pad ? Pad->LocalM.Y : 0.0;
	}
}

FString FFlightSelection::ToOptions() const
{
	FString Opt = FString::Printf(TEXT("?Site=%s?Pad=%s?Vehicle=%s?Dest=%s"), *SiteId, *PadId, *Vehicle, *Body);
	if (Mission == TEXT("full")) { Opt += TEXT("?Mission=full"); }
	return Opt;
}

FFlightSelection FFlightSelection::FromOptions(const FString& Options)
{
	FFlightSelection Out;
	const FString Site = UGameplayStatics::ParseOption(Options, TEXT("Site"));
	const FString Pad = UGameplayStatics::ParseOption(Options, TEXT("Pad"));
	const FString Vehicle = UGameplayStatics::ParseOption(Options, TEXT("Vehicle"));
	const FString Dest = UGameplayStatics::ParseOption(Options, TEXT("Dest"));
	const FString Mission = UGameplayStatics::ParseOption(Options, TEXT("Mission"));
	if (!Site.IsEmpty()) { Out.SiteId = Site.ToLower(); }
	if (!Pad.IsEmpty()) { Out.PadId = Pad; }
	if (!Vehicle.IsEmpty()) { Out.Vehicle = Vehicle.ToLower(); }
	if (!Dest.IsEmpty()) { Out.Body = Dest.ToLower(); }
	if (!Mission.IsEmpty()) { Out.Mission = Mission.ToLower(); }
	return Out;
}

AStarshipGameMode::AStarshipGameMode()
{
	DefaultPawnClass = nullptr;
	PlayerControllerClass = AStarshipPlayerController::StaticClass();
	HUDClass = AStarshipHUD::StaticClass();
}

void AStarshipGameMode::InitGame(const FString& MapName, const FString& Options, FString& ErrorMessage)
{
	Super::InitGame(MapName, Options, ErrorMessage);
	bMenu = !UGameplayStatics::HasOption(Options, TEXT("Site"));
	bStartCinematic = UGameplayStatics::ParseOption(Options, TEXT("Cam")).Equals(TEXT("cine"), ESearchCase::IgnoreCase);
	Selection = FFlightSelection::FromOptions(Options);
	const FSiteDatabase& Db = FSiteDatabase::Get();
	const FSiteInfo* Site = Db.FindSite(Selection.SiteId);
	if (!Site && Db.Sites.Num() > 0) { Selection.SiteId = Db.Sites[0].Id; Site = &Db.Sites[0]; }
	if (Site && !Site->Pads.FindByPredicate([this](const FPadInfo& P) { return P.Id == Selection.PadId; }) && Site->Pads.Num() > 0)
	{
		Selection.PadId = Site->Pads[0].Id;
	}
}

const FSiteInfo* AStarshipGameMode::GetSite() const
{
	return FSiteDatabase::Get().FindSite(Selection.SiteId);
}

const FPadInfo* AStarshipGameMode::GetPad() const
{
	const FSiteInfo* Site = GetSite();
	if (!Site || Selection.Body != TEXT("earth")) { return nullptr; }
	return Site->Pads.FindByPredicate([this](const FPadInfo& P) { return P.Id == Selection.PadId; });
}

FString AStarshipGameMode::GetScenarioLabel() const
{
	const FString Veh = Selection.Vehicle == TEXT("ship") ? TEXT("Starship (ship)") : TEXT("Super Heavy");
	if (Selection.Body != TEXT("earth"))
	{
		const FDestinationInfo* D = FSiteDatabase::Get().FindDestination(Selection.Body);
		return FString::Printf(TEXT("%s -> %s"), *Veh, D ? *D->Name : *Selection.Body);
	}
	const FSiteInfo* Site = GetSite();
	const FPadInfo* Pad = GetPad();
	return FString::Printf(TEXT("%s -> %s, %s"), *Veh, Site ? *Site->Name : TEXT("?"), Pad ? *Pad->Name : TEXT("?"));
}

FString AStarshipGameMode::GetDisclaimer() const
{
	if (Selection.Body != TEXT("earth")) { return FString(); }
	const FSiteInfo* Site = GetSite();
	if (!Site) { return FString(); }
	if (Site->bFictional) { return TEXT("FICTIONAL SITE: ") + Site->Note; }
	if (Site->bHypothetical) { return TEXT("HYPOTHETICAL SCENARIO: ") + Site->Note; }
	return FString();
}

void AStarshipGameMode::HandleStartingNewPlayer_Implementation(APlayerController* NewPlayer)
{
	EnsureEnvironment();
	if (bMenu)
	{
		NewPlayer->SetControlRotation(FRotator(-10.f, 30.f, 0.f));
		return;
	}
	SpawnSiteProps();

	using namespace StarshipGameModePrivate;
	const FPadInfo* Pad = GetPad();
	double PadX = 0, PadZ = 0;
	PadToFlightCore(Pad, PadX, PadZ);
	const FlightCore::EVehicle Vehicle = Selection.Vehicle == TEXT("ship") ? FlightCore::EVehicle::Ship : FlightCore::EVehicle::Booster;
	const bool bFullFlight = Selection.Mission == TEXT("full");
	const FlightCore::EBody DestBody = ParseBody(Selection.Body);
	const bool bHasTower = Pad && Pad->bHasTower;
	const bool bShipCatch = Pad && Pad->bShipCatch;
	const FlightCore::FScenario Scenario = bFullFlight
		? (Vehicle == FlightCore::EVehicle::Ship
			? FlightCore::MakeShipFullFlightScenario(DestBody, PadX, PadZ, bHasTower, bShipCatch)
			: FlightCore::MakeBoosterFullFlightScenario(DestBody, PadX, PadZ, bHasTower))
		: FlightCore::MakeScenario(Vehicle, DestBody, PadX, PadZ, bHasTower, bShipCatch);

	FActorSpawnParameters Params;
	Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	AStarshipPawn* Vessel = GetWorld()->SpawnActor<AStarshipPawn>(AStarshipPawn::StaticClass(), FTransform::Identity, Params);
	Vessel->StartFlight(Scenario);
	NewPlayer->Possess(Vessel);

	// Ground telephoto tracking camera 360 m from the target pad, 4 m up (reads like launch broadcast footage).
	const FVector PadCm(PadX * 100.0, PadZ * 100.0, 0.0);
	CinematicCamera = GetWorld()->SpawnActor<AStarshipCinematicCamera>(AStarshipCinematicCamera::StaticClass(),
		FTransform(PadCm + FVector(-24000.0, 26500.0, 400.0)), Params);
	CinematicCamera->SetTarget(Vessel);
	if (bStartCinematic)
	{
		NewPlayer->SetViewTarget(CinematicCamera);
		if (AStarshipPlayerController* SPC = Cast<AStarshipPlayerController>(NewPlayer)) { SPC->bCinematic = true; }
	}
	UE_LOG(LogStarship, Log, TEXT("Flight: %s"), *GetScenarioLabel());
}

void AStarshipGameMode::EnsureEnvironment()
{
	UWorld* World = GetWorld();
	const FString Body = bMenu ? FString(TEXT("earth")) : Selection.Body;
	bool bHasLight = false, bHasGround = false, bHasPostProcess = false;
	for (TActorIterator<AActor> It(World); It; ++It)
	{
		if (It->IsA<ADirectionalLight>()) { bHasLight = true; }
		if (It->IsA<APostProcessVolume>()) { bHasPostProcess = true; }
		const FString ClassName = It->GetClass()->GetName();
		if (ClassName.Contains(TEXT("Landscape")) || It->ActorHasTag(TEXT("Terrain"))) { bHasGround = true; }
	}
	FActorSpawnParameters P;
	P.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	if (!bHasLight)
	{
		const FRotator SunRot = Body == TEXT("moon") ? FRotator(-22.f, -45.f, 0.f)
			: (Body == TEXT("mars") ? FRotator(-20.f, -55.f, 0.f) : FRotator(-18.f, -52.f, 0.f));
		ADirectionalLight* Sun = World->SpawnActor<ADirectionalLight>(ADirectionalLight::StaticClass(), FTransform(SunRot), P);
		UDirectionalLightComponent* SunLight = Cast<UDirectionalLightComponent>(Sun->GetLightComponent());
		SunLight->SetMobility(EComponentMobility::Movable);
		SunLight->SetAtmosphereSunLight(Body != TEXT("moon"));
		SunLight->SetIntensity(Body == TEXT("mars") ? 6.5f : (Body == TEXT("moon") ? 12.f : 10.f));
		SunLight->SetLightColor(Body == TEXT("mars") ? FLinearColor(1.0f, 0.85f, 0.72f)
			: (Body == TEXT("moon") ? FLinearColor(1.0f, 1.0f, 1.0f) : FLinearColor(1.0f, 0.94f, 0.86f)));
		if (Body != TEXT("moon"))
		{
			ASkyAtmosphere* Sky = World->SpawnActor<ASkyAtmosphere>(ASkyAtmosphere::StaticClass(), FTransform::Identity, P);
			if (Body == TEXT("mars"))
			{
				Sky->GetComponent()->SetRayleighScattering(FLinearColor(0.24f, 0.11f, 0.05f));
				Sky->GetComponent()->SetMieScatteringScale(0.09f);
			}
			else
			{
				World->SpawnActor<AVolumetricCloud>(AVolumetricCloud::StaticClass(), FTransform::Identity, P);
			}
			AExponentialHeightFog* Fog = World->SpawnActor<AExponentialHeightFog>(AExponentialHeightFog::StaticClass(), FTransform::Identity, P);
			Fog->GetComponent()->SetFogDensity(Body == TEXT("mars") ? 0.008f : 0.002f);
		}
		ASkyLight* SkyLight = World->SpawnActor<ASkyLight>(ASkyLight::StaticClass(), FTransform::Identity, P);
		SkyLight->GetLightComponent()->SetMobility(EComponentMobility::Movable);
		// Real-time capture avoids a synchronous Frame-0 CubemapCapture Metal OOM on unified-memory Macs.
		SkyLight->GetLightComponent()->bRealTimeCapture = (Body != TEXT("moon"));
		SkyLight->GetLightComponent()->SetIntensity(Body == TEXT("moon") ? 0.15f : 1.0f);
	}
	if (!bHasPostProcess)
	{
		APostProcessVolume* PP = World->SpawnActor<APostProcessVolume>(APostProcessVolume::StaticClass(), FTransform::Identity, P);
		PP->bUnbound = true;
		PP->Settings.bOverride_AutoExposureMethod = true;
		PP->Settings.AutoExposureMethod = EAutoExposureMethod::AEM_Histogram;
		PP->Settings.bOverride_AutoExposureBias = true;
		PP->Settings.AutoExposureBias = Body == TEXT("moon") ? -0.4f : 0.15f;
		PP->Settings.bOverride_BloomIntensity = true;
		PP->Settings.BloomIntensity = 0.45f;
		PP->Settings.bOverride_VignetteIntensity = true;
		PP->Settings.VignetteIntensity = 0.25f;
	}
	if (!bHasGround)
	{
		UStaticMesh* Plane = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Plane.Plane"));
		AStaticMeshActor* Ground = World->SpawnActor<AStaticMeshActor>(AStaticMeshActor::StaticClass(), FTransform::Identity, P);
		Ground->GetStaticMeshComponent()->SetMobility(EComponentMobility::Movable);
		Ground->GetStaticMeshComponent()->SetStaticMesh(Plane);
		Ground->SetActorScale3D(FVector(8000.0, 8000.0, 1.0));
		Ground->Tags.Add(TEXT("Terrain"));
	}
}

void AStarshipGameMode::SpawnSiteProps()
{
	const FSiteInfo* Site = GetSite();
	if (!Site || Selection.Body != TEXT("earth"))
	{
		ALaunchPadProp* Pad = GetWorld()->SpawnActor<ALaunchPadProp>(ALaunchPadProp::StaticClass(), FTransform(FVector(0, 0, -50.0)));
		if (Pad) { Pad->Configure(false); }
		return;
	}
	ATowerKitActor* PadATowerKit = nullptr;
	ATowerKitActor* PadBTowerKit = nullptr;
	for (const FPadInfo& Pad : Site->Pads)
	{
		const FVector PadCm(Pad.LocalM.X * 100.0, Pad.LocalM.Y * 100.0, -50.0);
		const bool bUseTowerKit = Pad.bHasTower && ATowerKitActor::HasTowerKit(Pad.TowerVariant);
		const bool bUseMountKit = bUseTowerKit && ATowerKitActor::HasMountKit(Pad.MountVariant);
		if (!bUseMountKit)
		{
			ALaunchPadProp* PadActor = GetWorld()->SpawnActor<ALaunchPadProp>(ALaunchPadProp::StaticClass(), FTransform(PadCm));
			if (PadActor) { PadActor->Configure(Pad.bHasTower); }
		}
		if (bUseTowerKit)
		{
			const FVector TowerCm(Pad.TowerLocalM.X * 100.0, Pad.TowerLocalM.Y * 100.0, 0.0);
			ATowerKitActor* Kit = GetWorld()->SpawnActor<ATowerKitActor>(ATowerKitActor::StaticClass(), FTransform(TowerCm));
			if (Kit)
			{
				Kit->Configure(Pad.TowerVariant, bUseMountKit ? Pad.MountVariant : FString(), Pad.TowerHeightM, PadCm, Pad.bShipCatch);
				if (Pad.Id == TEXT("A")) { PadATowerKit = Kit; }
				else if (Pad.Id == TEXT("B")) { PadBTowerKit = Kit; }
			}
		}
		else if (Pad.bHasTower)
		{
			const FVector TowerCm(Pad.TowerLocalM.X * 100.0, Pad.TowerLocalM.Y * 100.0, 0.0);
			ALaunchTowerProp* Tower = GetWorld()->SpawnActor<ALaunchTowerProp>(ALaunchTowerProp::StaticClass(), FTransform(TowerCm));
			if (Tower) { Tower->Configure(Pad.TowerHeightM, PadCm); }
		}
	}
	if (Site->bHasTankFarm)
	{
		const FVector TankCm(Site->TankFarmLocalM.X * 100.0, Site->TankFarmLocalM.Y * 100.0, 0.0);
		GetWorld()->SpawnActor<ATankFarmProp>(ATankFarmProp::StaticClass(), FTransform(TankCm));
	}
	if (Site->bHasProductionSite)
	{
		const FVector ProdCm(Site->ProductionSiteLocalM.X * 100.0, Site->ProductionSiteLocalM.Y * 100.0, 0.0);
		AProductionSiteProp* ProdSite = GetWorld()->SpawnActor<AProductionSiteProp>(AProductionSiteProp::StaticClass(), FTransform(ProdCm));
		RolloutTransport = GetWorld()->SpawnActor<ARolloutTransportActor>(ARolloutTransportActor::StaticClass(), FTransform::Identity);
		if (RolloutTransport)
		{
			const bool bUsePadB = (Selection.PadId == TEXT("B") || PadBTowerKit != nullptr);
			RolloutTransport->Configure(
				ProdSite,
				bUsePadB ? PadBTowerKit : PadATowerKit,
				bUsePadB ? ERolloutTargetPad::PadB : ERolloutTargetPad::PadA);
		}
		AerialLaunchDirector = GetWorld()->SpawnActor<AAerialLaunchDirector>(
			AAerialLaunchDirector::StaticClass(), FTransform::Identity, P);
		if (AerialLaunchDirector)
		{
			AerialLaunchDirector->Configure(ProductionSite, RolloutTransport, PadBTowerKit ? PadBTowerKit : PadATowerKit);
		}
	}
}

void AStarshipGameMode::Fly(const FFlightSelection& InSelection)
{
	const FSiteDatabase& Db = FSiteDatabase::Get();
	FString Level;
	if (InSelection.Body == TEXT("earth"))
	{
		if (const FSiteInfo* Site = Db.FindSite(InSelection.SiteId)) { Level = Site->Level; }
	}
	else if (const FDestinationInfo* D = Db.FindDestination(InSelection.Body))
	{
		Level = D->Level;
	}
	FString Map = FallbackMap;
	if (!Level.IsEmpty() && FPackageName::DoesPackageExist(MapsFolder + Level)) { Map = MapsFolder + Level; }
	else { UE_LOG(LogStarship, Warning, TEXT("Level %s%s not found; flying over flat ground on %s"), *MapsFolder, *Level, *Map); }
	UGameplayStatics::OpenLevel(this, FName(*Map), true, InSelection.ToOptions().RightChop(1));
}

void AStarshipGameMode::ReturnToMenu()
{
	UGameplayStatics::OpenLevel(this, FName(*FallbackMap), true, FString());
}
