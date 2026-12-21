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
#include "SpaceportLook.h"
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
#include "Misc/CommandLine.h"
#include "Misc/PackageName.h"
#include "Misc/Parse.h"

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
	if (Mission != TEXT("descent") && !Mission.IsEmpty()) { Opt += TEXT("?Mission=") + Mission; }
	return Opt;
}

const FlightCore::FMissionSpec* FFlightSelection::GetMissionSpec() const
{
	if (Mission == TEXT("descent") || Mission == TEXT("full")) { return nullptr; }
	return FlightCore::FindMission(std::string(TCHAR_TO_UTF8(*Mission)));
}

FString FFlightSelection::TerminalBody() const
{
	const FlightCore::FMissionSpec* Spec = GetMissionSpec();
	if (!Spec) { return Body; }
	if (Vehicle != TEXT("ship")) { return TEXT("earth"); }
	switch (Spec->Destination)
	{
	case FlightCore::EBody::Moon: return TEXT("moon");
	case FlightCore::EBody::Mars: return TEXT("mars");
	default: return TEXT("earth");
	}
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
	// A catalogue mission decides where its flyable end happens.
	if (Out.GetMissionSpec()) { Out.Body = Out.TerminalBody(); }
	return Out;
}

AStarshipGameMode::AStarshipGameMode()
{
	DefaultPawnClass = nullptr;
	PlayerControllerClass = AStarshipPlayerController::StaticClass();
	HUDClass = AStarshipHUD::StaticClass();
}

void AStarshipGameMode::InitGame(const FString& MapName, const FString& InOptions, FString& ErrorMessage)
{
	Super::InitGame(MapName, InOptions, ErrorMessage);
	// Render runs also pass the options on the command line (-StarshipOptions="?Site=...?Pad=..."), which survives
	// any map reload that Movie Render Queue makes before it renders. The level URL comes first, so it wins.
	FString Options = InOptions;
	FString CommandLineOptions;
	if (FParse::Value(FCommandLine::Get(), TEXT("StarshipOptions="), CommandLineOptions, false))
	{
		Options += CommandLineOptions;
	}
	bMenu = !UGameplayStatics::HasOption(Options, TEXT("Site"));
	bStartCinematic = UGameplayStatics::ParseOption(Options, TEXT("Cam")).Equals(TEXT("cine"), ESearchCase::IgnoreCase);
	// Render options: each Movie Render Queue shot starts the scenario at a set time with a set camera.
	bSkipTimeline = UGameplayStatics::HasOption(Options, TEXT("SkipTimeline"))
		&& UGameplayStatics::ParseOption(Options, TEXT("SkipTimeline")) != TEXT("0");
	StartAtS = FMath::Max(0.0, FCString::Atod(*UGameplayStatics::ParseOption(Options, TEXT("StartAt"))));
	ShotOverride = UGameplayStatics::ParseOption(Options, TEXT("Shot")).ToLower();
	TArray<FString> OffsetParts;
	UGameplayStatics::ParseOption(Options, TEXT("CamOffset")).ParseIntoArray(OffsetParts, TEXT(","), true);
	bHasCamOffset = OffsetParts.Num() == 3;
	if (bHasCamOffset)
	{
		CamOffsetM = FVector(FCString::Atod(*OffsetParts[0]), FCString::Atod(*OffsetParts[1]), FCString::Atod(*OffsetParts[2]));
	}
	FillOverride = FMath::Clamp(FCString::Atof(*UGameplayStatics::ParseOption(Options, TEXT("Fill"))), 0.f, 1.f);
	{
		// Camera options matched to Ram's launch references: where to aim, a fixed lens, a slow drift, engine shake,
		// aperture, slow motion and the mission clock.
		const FString Aim = UGameplayStatics::ParseOption(Options, TEXT("Aim")).ToLower();
		AimAlong = Aim == TEXT("base") ? -1.f : (Aim == TEXT("nose") ? 1.f : FMath::Clamp(FCString::Atof(*Aim), -1.f, 1.f));
		FixedFocalMm = FMath::Clamp(FCString::Atof(*UGameplayStatics::ParseOption(Options, TEXT("Focal"))), 0.f, 1200.f);
		TArray<FString> DollyParts;
		UGameplayStatics::ParseOption(Options, TEXT("Dolly")).ParseIntoArray(DollyParts, TEXT(","), true);
		if (DollyParts.Num() == 3)
		{
			DollyMs = FVector(FCString::Atod(*DollyParts[0]), FCString::Atod(*DollyParts[1]), FCString::Atod(*DollyParts[2]));
		}
		ShakeAmount = FMath::Clamp(FCString::Atof(*UGameplayStatics::ParseOption(Options, TEXT("Shake"))), 0.f, 2.f);
		FStop = FMath::Clamp(FCString::Atof(*UGameplayStatics::ParseOption(Options, TEXT("FStop"))), 0.f, 32.f);
		const double Slow = FCString::Atod(*UGameplayStatics::ParseOption(Options, TEXT("Slowmo")));
		Slowmo = Slow > 0.0 ? FMath::Clamp(Slow, 0.05, 4.0) : 1.0;
		bShowClock = UGameplayStatics::ParseOption(Options, TEXT("Clock")) == TEXT("1");
	}
	bStartCinematicQuality = UGameplayStatics::ParseOption(Options, TEXT("Quality")).Equals(TEXT("cine"), ESearchCase::IgnoreCase);
	LookName = UGameplayStatics::ParseOption(Options, TEXT("Look")).ToLower();
	if (LookName == TEXT("dusk")) { LookName = TEXT("spaceport_dusk"); }
	else if (LookName == TEXT("golden")) { LookName = TEXT("launch_golden"); }
	bSyncToSequence = UGameplayStatics::ParseOption(Options, TEXT("Sync")).Equals(TEXT("seq"), ESearchCase::IgnoreCase);
	bHideHud = UGameplayStatics::HasOption(Options, TEXT("Hud")) && UGameplayStatics::ParseOption(Options, TEXT("Hud")) == TEXT("0");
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
	if (const FlightCore::FMissionSpec* Spec = Selection.GetMissionSpec())
	{
		const FSiteInfo* LaunchSite = GetSite();
		return FString::Printf(TEXT("%s from %s: %s"), UTF8_TO_TCHAR(Spec->Name), LaunchSite ? *LaunchSite->Name : TEXT("?"), *Veh);
	}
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
	// Missions keep their launch site's banner even when the flyable end is on the Moon or Mars.
	if (Selection.Body != TEXT("earth") && !Selection.GetMissionSpec()) { return FString(); }
	const FSiteInfo* Site = GetSite();
	if (!Site) { return FString(); }
	if (Site->bFictional) { return TEXT("FICTIONAL SITE: ") + Site->Note; }
	if (Site->bHypothetical) { return TEXT("HYPOTHETICAL SCENARIO: ") + Site->Note; }
	if (Site->bPlanned) { return Site->Note; } // the note itself starts "PLANNED SITE: "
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
	// Site look: dress and light every Earth site like Ram's Starbase, Louisiana reference (SiteLook.json).
	if (Selection.Body == TEXT("earth") && LookName != TEXT("day"))
	{
		const FSpaceportLook Look = FSpaceportLook::Load(LookName);
		const FSiteInfo* LookSite = GetSite();
		if (Look.bValid && LookSite)
		{
			ASpaceportLookActor::ApplyLighting(GetWorld(), Look);
			FActorSpawnParameters LookParams;
			LookParams.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
			if (ASpaceportLookActor* LookActor = GetWorld()->SpawnActor<ASpaceportLookActor>(ASpaceportLookActor::StaticClass(),
				FTransform::Identity, LookParams))
			{
				LookActor->Build(*LookSite, Selection.PadId, Look);
			}
		}
	}

	using namespace StarshipGameModePrivate;
	const FPadInfo* Pad = GetPad();
	double PadX = 0, PadZ = 0;
	PadToFlightCore(Pad, PadX, PadZ);
	const FlightCore::EVehicle Vehicle = Selection.Vehicle == TEXT("ship") ? FlightCore::EVehicle::Ship : FlightCore::EVehicle::Booster;
	const bool bFullFlight = Selection.Mission == TEXT("full");
	const FlightCore::EBody DestBody = ParseBody(Selection.Body);
	const bool bHasTower = Pad && Pad->bHasTower;
	const bool bShipCatch = Pad && Pad->bShipCatch;
	const FlightCore::FMissionSpec* MissionSpec = Selection.GetMissionSpec();
	const FlightCore::FScenario Scenario = MissionSpec
		? FlightCore::MakeTerminalScenario(*MissionSpec, Vehicle, PadX, PadZ, bHasTower, bShipCatch)
		: (bFullFlight
			? (Vehicle == FlightCore::EVehicle::Ship
				? FlightCore::MakeShipFullFlightScenario(DestBody, PadX, PadZ, bHasTower, bShipCatch)
				: FlightCore::MakeBoosterFullFlightScenario(DestBody, PadX, PadZ, bHasTower))
			: FlightCore::MakeScenario(Vehicle, DestBody, PadX, PadZ, bHasTower, bShipCatch));

	FActorSpawnParameters Params;
	Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	AStarshipPawn* Vessel = GetWorld()->SpawnActor<AStarshipPawn>(AStarshipPawn::StaticClass(), FTransform::Identity, Params);
	if (MissionSpec)
	{
		// The mission timeline plays first (time-warped, Enter skips), then the flyable end starts.
		Vessel->StartMission(FlightCore::BuildMissionPlan(*MissionSpec), Scenario);
	}
	else
	{
		Vessel->StartFlight(Scenario);
	}
	// Render shots skip the mission timeline and can start part-way through the flight (the simulation is
	// stepped ahead at its fixed 120 Hz on autopilot, so the shot shows exactly what the full flight would).
	if (bSkipTimeline && MissionSpec) { Vessel->SkipMission(); }
	if (StartAtS > 0.0) { Vessel->FastForward(StartAtS); }
	if (bSyncToSequence) { Vessel->SyncToRenderSequence(); Vessel->SetSyncTimeScale(Slowmo); }
	NewPlayer->Possess(Vessel);

	const FVector PadCm(Scenario.TargetX * 100.0, Scenario.TargetZ * 100.0, 0.0);
	PlaceCinematicCamera(Vessel, PadCm, Scenario.bCatch, NewPlayer);
	UE_LOG(LogStarship, Log, TEXT("Flight: %s"), *GetScenarioLabel());
}

void AStarshipGameMode::PlaceCinematicCamera(AStarshipPawn* Vessel, const FVector& PadCm, bool bCatch, APlayerController* NewPlayer)
{
	FActorSpawnParameters Params;
	Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	// Shot presets (game assumptions, chosen to read like real footage):
	//  * Earth catch: tower-level telephoto 360 m out, 60 m up, so the chopsticks and the vehicle share the frame;
	//  * Earth pad landing: the launch-broadcast ground telephoto 360 m out, 4 m up;
	//  * Moon and Mars: a low surface camera 250 m out, 2 m up, wider and with more of the ground in frame,
	//    like a lander's or rover's view (no tower, no water, long hard shadows on the Moon).
	FVector Offset(-24000.0, 26500.0, 400.0);
	float Fill = 0.35f;
	EStarshipShot Shot = EStarshipShot::GroundTelephoto;
	if (Selection.Body == TEXT("moon") || Selection.Body == TEXT("mars"))
	{
		Offset = FVector(-17000.0, 18000.0, 200.0);
		Fill = 0.28f;
		Shot = EStarshipShot::LowSurface;
	}
	else if (bCatch)
	{
		Offset = FVector(-24000.0, 26500.0, 6000.0);
		Fill = 0.42f;
		Shot = EStarshipShot::TowerLevel;
	}
	// Render shots can move the camera, change the preset or the framing (Content/Data/RenderScenarios.json).
	if (bHasCamOffset) { Offset = CamOffsetM * 100.0; }
	if (FillOverride > 0.f) { Fill = FillOverride; }
	if (ShotOverride == TEXT("ground")) { Shot = EStarshipShot::GroundTelephoto; }
	else if (ShotOverride == TEXT("tower")) { Shot = EStarshipShot::TowerLevel; }
	else if (ShotOverride == TEXT("surface")) { Shot = EStarshipShot::LowSurface; }
	CinematicCamera = GetWorld()->SpawnActor<AStarshipCinematicCamera>(AStarshipCinematicCamera::StaticClass(),
		FTransform(PadCm + Offset), Params);
	CinematicCamera->FrameFill = Fill;
	CinematicCamera->AimAlong = AimAlong;
	CinematicCamera->FixedFocalMm = FixedFocalMm;
	CinematicCamera->DollyCmPerS = DollyMs * 100.0;
	CinematicCamera->ShakeAmount = ShakeAmount;
	CinematicCamera->FStop = FStop;
	CinematicCamera->SetShot(Shot);
	CinematicCamera->SetTarget(Vessel);
	if (bStartCinematic)
	{
		NewPlayer->SetViewTarget(CinematicCamera);
		if (AStarshipPlayerController* SPC = Cast<AStarshipPlayerController>(NewPlayer)) { SPC->bCinematic = true; }
	}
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
			// Gulf-coast sites (Starbase, Louisiana) get a humid marine haze; game assumption values.
			const bool bGulf = !bMenu && Body == TEXT("earth") && (Selection.SiteId == TEXT("starbase") || Selection.SiteId == TEXT("louisiana"));
			Fog->GetComponent()->SetFogDensity(Body == TEXT("mars") ? 0.008f : (bGulf ? 0.0035f : 0.002f));
			Fog->GetComponent()->SetVolumetricFog(true);
			Fog->GetComponent()->SetVolumetricFogScatteringDistribution(Body == TEXT("mars") ? 0.6f : 0.75f);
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
		// Filmic touches, kept light so they cost almost nothing (see unreal/README.md, "Cinematic look"):
		// a little lens flare from the plume and sun, faint grain, and per-body colour.
		PP->Settings.bOverride_LensFlareIntensity = true;
		PP->Settings.LensFlareIntensity = 0.35f;
		PP->Settings.bOverride_FilmGrainIntensity = true;
		PP->Settings.FilmGrainIntensity = 0.08f;
		PP->Settings.bOverride_SceneFringeIntensity = true;
		PP->Settings.SceneFringeIntensity = 0.15f;
		PP->Settings.bOverride_ColorSaturation = true;
		PP->Settings.ColorSaturation = Body == TEXT("moon") ? FVector4(0.85f, 0.85f, 0.85f, 1.f)
			: (Body == TEXT("mars") ? FVector4(1.05f, 0.98f, 0.92f, 1.f) : FVector4(1.f, 1.f, 1.f, 1.f));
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
	for (const FPadInfo& Pad : Site->Pads)
	{
		// Per-pad propellant farms (Starbase, Louisiana).
		if (Pad.bHasTankFarm)
		{
			const FVector FarmCm(Pad.TankFarmLocalM.X * 100.0, Pad.TankFarmLocalM.Y * 100.0, 0.0);
			GetWorld()->SpawnActor<ATankFarmProp>(ATankFarmProp::StaticClass(), FTransform(FarmCm));
		}
	}
	for (const FGigabayInfo& Bay : Site->Gigabays)
	{
		// Gigabays outside the terrain tile (Florida, Roberts Road) are listed in the menu, not placed.
		if (!Bay.bOnTile) { continue; }
		const FVector BayCm(Bay.LocalM.X * 100.0, Bay.LocalM.Y * 100.0, 0.0);
		if (AGigabayProp* BayActor = GetWorld()->SpawnActor<AGigabayProp>(AGigabayProp::StaticClass(), FTransform(BayCm)))
		{
			BayActor->Configure(Bay.HeightM);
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
		FActorSpawnParameters DirectorParams;
		DirectorParams.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
		AerialLaunchDirector = GetWorld()->SpawnActor<AAerialLaunchDirector>(
			AAerialLaunchDirector::StaticClass(), FTransform::Identity, DirectorParams);
		if (AerialLaunchDirector)
		{
			AerialLaunchDirector->Configure(ProdSite, RolloutTransport, PadBTowerKit ? PadBTowerKit : PadATowerKit);
		}
	}
}

void AStarshipGameMode::Fly(const FFlightSelection& InSelectionRaw)
{
	FFlightSelection InSelection = InSelectionRaw;
	// A catalogue mission flies its flyable end where the mission ends (Moon, Mars or the launch site).
	if (InSelection.GetMissionSpec()) { InSelection.Body = InSelection.TerminalBody(); }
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
