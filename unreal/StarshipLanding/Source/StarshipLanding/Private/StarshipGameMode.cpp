#include "StarshipGameMode.h"
#include "LaunchSiteProps.h"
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
#include "Engine/DirectionalLight.h"
#include "Engine/ExponentialHeightFog.h"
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
	return FString::Printf(TEXT("?Site=%s?Pad=%s?Vehicle=%s?Dest=%s"), *SiteId, *PadId, *Vehicle, *Body);
}

FFlightSelection FFlightSelection::FromOptions(const FString& Options)
{
	FFlightSelection Out;
	const FString Site = UGameplayStatics::ParseOption(Options, TEXT("Site"));
	const FString Pad = UGameplayStatics::ParseOption(Options, TEXT("Pad"));
	const FString Vehicle = UGameplayStatics::ParseOption(Options, TEXT("Vehicle"));
	const FString Dest = UGameplayStatics::ParseOption(Options, TEXT("Dest"));
	if (!Site.IsEmpty()) { Out.SiteId = Site.ToLower(); }
	if (!Pad.IsEmpty()) { Out.PadId = Pad; }
	if (!Vehicle.IsEmpty()) { Out.Vehicle = Vehicle.ToLower(); }
	if (!Dest.IsEmpty()) { Out.Body = Dest.ToLower(); }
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
	if (!Site || Selection.Body != TEXT("earth")) { return nullptr; } // Moon and Mars: single landing zone at the origin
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
	// No Super call: the default would try to spawn DefaultPawnClass.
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
	const FlightCore::FScenario Scenario = FlightCore::MakeScenario(Vehicle, ParseBody(Selection.Body), PadX, PadZ,
		Pad && Pad->bHasTower, Pad && Pad->bShipCatch);

	FActorSpawnParameters Params;
	Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	AStarshipPawn* Vessel = GetWorld()->SpawnActor<AStarshipPawn>(AStarshipPawn::StaticClass(), FTransform::Identity, Params);
	Vessel->StartFlight(Scenario);
	NewPlayer->Possess(Vessel);

	// Cinematic camera 450 m from the target pad, 2 m up (game assumption: a typical long-lens spot).
	const FVector PadCm(PadX * 100.0, PadZ * 100.0, 0.0);
	CinematicCamera = GetWorld()->SpawnActor<AStarshipCinematicCamera>(AStarshipCinematicCamera::StaticClass(),
		FTransform(PadCm + FVector(-30000.0, 33000.0, 200.0)), Params);
	CinematicCamera->SetTarget(Vessel);
	UE_LOG(LogStarship, Log, TEXT("Flight: %s"), *GetScenarioLabel());
}

void AStarshipGameMode::EnsureEnvironment()
{
	UWorld* World = GetWorld();
	const FString Body = bMenu ? FString(TEXT("earth")) : Selection.Body;
	bool bHasLight = false, bHasGround = false;
	for (TActorIterator<AActor> It(World); It; ++It)
	{
		if (It->IsA<ADirectionalLight>()) { bHasLight = true; }
		const FString ClassName = It->GetClass()->GetName();
		if (ClassName.Contains(TEXT("Landscape")) || It->ActorHasTag(TEXT("Terrain"))) { bHasGround = true; }
	}
	FActorSpawnParameters P;
	P.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	if (!bHasLight)
	{
		ADirectionalLight* Sun = World->SpawnActor<ADirectionalLight>(ADirectionalLight::StaticClass(), FTransform(FRotator(-28.f, -60.f, 0.f)), P);
		UDirectionalLightComponent* SunLight = Cast<UDirectionalLightComponent>(Sun->GetLightComponent());
		SunLight->SetMobility(EComponentMobility::Movable);
		SunLight->SetAtmosphereSunLight(Body != TEXT("moon"));
		SunLight->SetIntensity(Body == TEXT("mars") ? 6.f : 10.f);
		if (Body != TEXT("moon"))
		{
			ASkyAtmosphere* Sky = World->SpawnActor<ASkyAtmosphere>(ASkyAtmosphere::StaticClass(), FTransform::Identity, P);
			if (Body == TEXT("mars"))
			{
				// game assumption: dusty butterscotch sky tint, not a measured Mars scattering model.
				Sky->GetComponent()->SetRayleighScattering(FLinearColor(0.20f, 0.10f, 0.05f));
				Sky->GetComponent()->SetMieScatteringScale(0.08f);
			}
			AExponentialHeightFog* Fog = World->SpawnActor<AExponentialHeightFog>(AExponentialHeightFog::StaticClass(), FTransform::Identity, P);
			Fog->GetComponent()->SetFogDensity(Body == TEXT("mars") ? 0.01f : 0.004f);
		}
		ASkyLight* SkyLight = World->SpawnActor<ASkyLight>(ASkyLight::StaticClass(), FTransform::Identity, P);
		SkyLight->GetLightComponent()->SetMobility(EComponentMobility::Movable);
		SkyLight->GetLightComponent()->RecaptureSky();
	}
	if (!bHasGround)
	{
		// No landscape yet (the per-site level has not been built): a flat 8 km plane at altitude 0.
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
		GetWorld()->SpawnActor<ALaunchPadProp>(ALaunchPadProp::StaticClass(), FTransform(FVector(0, 0, -50.0)));
		return;
	}
	for (const FPadInfo& Pad : Site->Pads)
	{
		const FVector PadCm(Pad.LocalM.X * 100.0, Pad.LocalM.Y * 100.0, -50.0);
		GetWorld()->SpawnActor<ALaunchPadProp>(ALaunchPadProp::StaticClass(), FTransform(PadCm));
		if (Pad.bHasTower)
		{
			const FVector TowerCm(Pad.TowerLocalM.X * 100.0, Pad.TowerLocalM.Y * 100.0, 0.0);
			ALaunchTowerProp* Tower = GetWorld()->SpawnActor<ALaunchTowerProp>(ALaunchTowerProp::StaticClass(), FTransform(TowerCm));
			Tower->Configure(Pad.TowerHeightM, PadCm);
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
