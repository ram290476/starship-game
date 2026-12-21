#include "StarshipPawn.h"
#include "FlightUnits.h"
#include "StarshipLanding.h"
#include "VehicleMeshBuilder.h"
#include "Camera/CameraComponent.h"
#include "EngineUtils.h"
#include "LevelSequence.h"
#include "LevelSequenceActor.h"
#include "LevelSequencePlayer.h"
#include "Components/PointLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "GameFramework/SpringArmComponent.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Materials/MaterialInterface.h"
#include "NiagaraComponent.h"
#include "NiagaraSystem.h"
#include "ProceduralMeshComponent.h"
#include "UObject/ConstructorHelpers.h"

namespace StarshipPawnPrivate
{
	// game assumption: manual throttle slew, full range in 2 s.
	constexpr double ThrottleSlewPerS = 0.5;
	// game assumption: never run more than this many physics steps per rendered frame.
	constexpr int32 MaxStepsPerFrame = 12;
	constexpr int32 MaxEnginePlumeSockets = 33;
	constexpr int32 NumMachDiamonds = 5;
}

AStarshipPawn::AStarshipPawn()
{
	PrimaryActorTick.bCanEverTick = true;
	ShipMeshPath = FSoftObjectPath(TEXT("/Game/Vehicles/SM_Starship.SM_Starship"));
	BoosterMeshPath = FSoftObjectPath(TEXT("/Game/Vehicles/SM_SuperHeavy.SM_SuperHeavy"));
	PlumeSystemPath = FSoftObjectPath(TEXT("/Game/FX/NS_RaptorPlume.NS_RaptorPlume"));

	Root = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	SetRootComponent(Root);

	static ConstructorHelpers::FObjectFinder<UStaticMesh> Cone(TEXT("/Engine/BasicShapes/Cone.Cone"));
	static ConstructorHelpers::FObjectFinder<UStaticMesh> Sphere(TEXT("/Engine/BasicShapes/Sphere.Sphere"));

	BodyMesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Body"));
	BodyMesh->SetupAttachment(Root);
	BodyMesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	BodyMesh->SetVisibility(false);

	ProcBody = CreateDefaultSubobject<UProceduralMeshComponent>(TEXT("ProcBody"));
	ProcBody->SetupAttachment(Root);
	ProcBody->SetCollisionEnabled(ECollisionEnabled::NoCollision);

	// One lightweight emissive cone per Raptor nozzle socket (33 Booster / 6 Ship: 3 SL + 3 RVac).
	EnginePlumeMeshes.Reserve(StarshipPawnPrivate::MaxEnginePlumeSockets);
	for (int32 I = 0; I < StarshipPawnPrivate::MaxEnginePlumeSockets; ++I)
	{
		UStaticMeshComponent* P = CreateDefaultSubobject<UStaticMeshComponent>(*FString::Printf(TEXT("EnginePlume_%d"), I));
		P->SetupAttachment(Root);
		P->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		P->SetCastShadow(false);
		if (Cone.Succeeded()) { P->SetStaticMesh(Cone.Object); }
		P->SetRelativeRotation(FRotator(180.f, 0.f, 0.f));
		P->SetVisibility(false);
		EnginePlumeMeshes.Add(P);
	}

	for (int32 I = 0; I < StarshipPawnPrivate::NumMachDiamonds; ++I)
	{
		UStaticMeshComponent* D = CreateDefaultSubobject<UStaticMeshComponent>(*FString::Printf(TEXT("MachDiamond_%d"), I));
		D->SetupAttachment(Root);
		D->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		D->SetCastShadow(false);
		if (Sphere.Succeeded()) { D->SetStaticMesh(Sphere.Object); }
		D->SetVisibility(false);
		MachDiamonds.Add(D);
	}

	GroundDust = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("GroundDust"));
	GroundDust->SetupAttachment(Root);
	GroundDust->SetUsingAbsoluteLocation(true);
	GroundDust->SetUsingAbsoluteRotation(true);
	GroundDust->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	GroundDust->SetCastShadow(false);
	if (Sphere.Succeeded()) { GroundDust->SetStaticMesh(Sphere.Object); }
	GroundDust->SetVisibility(false);

	PlumeLight = CreateDefaultSubobject<UPointLightComponent>(TEXT("PlumeLight"));
	PlumeLight->SetupAttachment(Root);
	PlumeLight->SetRelativeLocation(FVector(0.0, 0.0, -500.0));
	PlumeLight->SetLightColor(FLinearColor(0.72f, 0.78f, 1.0f));
	PlumeLight->SetAttenuationRadius(35000.f);
	PlumeLight->SetSourceRadius(350.f);
	PlumeLight->SetIntensity(0.f);
	PlumeLight->SetCastShadows(false);

	Plume = CreateDefaultSubobject<UNiagaraComponent>(TEXT("Plume"));
	Plume->SetupAttachment(Root);
	Plume->SetAutoActivate(false);

	CameraArm = CreateDefaultSubobject<USpringArmComponent>(TEXT("CameraArm"));
	CameraArm->SetupAttachment(Root);
	CameraArm->bDoCollisionTest = false;
	CameraArm->bInheritPitch = false;
	CameraArm->bInheritRoll = false;
	CameraArm->bInheritYaw = false;
	CameraArm->bEnableCameraLag = true;
	CameraArm->CameraLagSpeed = 6.f;
	CameraArm->SetRelativeRotation(FRotator(-8.f, 35.f, 0.f));

	ChaseCamera = CreateDefaultSubobject<UCameraComponent>(TEXT("ChaseCamera"));
	ChaseCamera->SetupAttachment(CameraArm);
	ChaseCamera->SetFieldOfView(50.f);
}

void AStarshipPawn::StartFlight(const FlightCore::FScenario& InScenario)
{
	Scenario = InScenario;
	Session = MakeUnique<FlightCore::FFlightSession>(Scenario);
	Accumulator = 0.0;
	bAutopilot = true;
	Manual = FlightCore::FControl{};
	Manual.Engines = FMath::Min(3, Scenario.Vehicle.MaxLandingEngines);
	BuildVisual(Scenario.Vehicle);

	if (UMaterialInterface* PM = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Materials/M_RaptorPlume.M_RaptorPlume")))
	{
		PlumeSlMid = UMaterialInstanceDynamic::Create(PM, this);
		PlumeRvacMid = UMaterialInstanceDynamic::Create(PM, this);
		const std::vector<FlightCore::FEngineSlot>& Layout = FlightCore::GetEngineLayout(Scenario.VehicleId);
		for (int32 I = 0; I < EnginePlumeMeshes.Num(); ++I)
		{
			const bool bVac = (I < static_cast<int32>(Layout.size())) && (Layout[I].Ring == FlightCore::EEngineRing::VacuumOuter);
			EnginePlumeMeshes[I]->SetMaterial(0, bVac ? PlumeRvacMid : PlumeSlMid);
		}
	}
	if (UMaterialInterface* DM = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Materials/M_MachDiamond.M_MachDiamond")))
	{
		DiamondMid = UMaterialInstanceDynamic::Create(DM, this);
		for (UStaticMeshComponent* D : MachDiamonds) { D->SetMaterial(0, DiamondMid); }
	}
	if (UMaterialInterface* DustM = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Materials/M_ExhaustDust.M_ExhaustDust")))
	{
		DustMid = UMaterialInstanceDynamic::Create(DustM, this);
		const FLinearColor Tint = Scenario.BodyId == FlightCore::EBody::Mars
			? FLinearColor(0.68f, 0.38f, 0.22f, 1.f)
			: (Scenario.BodyId == FlightCore::EBody::Moon ? FLinearColor(0.62f, 0.62f, 0.64f, 1.f) : FLinearColor(0.86f, 0.84f, 0.80f, 1.f));
		DustMid->SetVectorParameterValue(TEXT("DustColor"), Tint);
		GroundDust->SetMaterial(0, DustMid);
	}

	if (UNiagaraSystem* System = Cast<UNiagaraSystem>(PlumeSystemPath.TryLoad()))
	{
		Plume->SetAsset(System);
		Plume->Activate(true);
	}
	else
	{
		UE_LOG(LogStarship, Log, TEXT("No Niagara plume at %s; using per-engine emissive Mach-diamond fallback."), *PlumeSystemPath.ToString());
	}
	ApplyState();
}

void AStarshipPawn::StartMission(const FlightCore::FMissionPlan& Plan, const FlightCore::FScenario& TerminalScenario)
{
	MissionPlan = Plan;
	MissionSession = MakeUnique<FlightCore::FMissionSession>(MissionPlan);
	StartFlight(TerminalScenario);
	SetActorHiddenInGame(!MissionSession->IsAtTerminal());
}

void AStarshipPawn::SkipMission()
{
	if (!MissionSession) { return; }
	MissionSession->SkipToTerminal();
	SetActorHiddenInGame(false);
}

void AStarshipPawn::FastForward(double Seconds)
{
	if (!Session || IsMissionTimelineActive() || Seconds <= 0.0) { return; }
	const double EndTime = Session->GetTime() + Seconds;
	while (Session->GetOutcome() == FlightCore::EOutcome::Flying && Session->GetTime() < EndTime)
	{
		Session->Step(bAutopilot, Manual);
	}
	Accumulator = 0.0;
	ApplyState();
}

void AStarshipPawn::SyncToRenderSequence()
{
	if (!Session) { return; }
	bSyncToSequence = true;
	SequenceStartS = Session->GetTime();
	SyncSequence.Reset();
}

void AStarshipPawn::RestartFlight()
{
	if (MissionSession)
	{
		StartMission(MissionPlan, Scenario);
		return;
	}
	if (Session) { StartFlight(Scenario); }
}

void AStarshipPawn::BuildVisual(const FlightCore::FVehicleConstants& Vehicle)
{
	const bool bShip = Vehicle.Id == FlightCore::EVehicle::Ship;
	const FSoftObjectPath& Path = bShip ? ShipMeshPath : BoosterMeshPath;
	UStaticMesh* Custom = Cast<UStaticMesh>(Path.TryLoad());
	bHasCustomMesh = Custom != nullptr;
	const double H = Vehicle.Height;
	if (Custom)
	{
		BodyMesh->SetStaticMesh(Custom);
		const FBox Box = Custom->GetBoundingBox();
		const double ModelH = FMath::Max(1.0, Box.Max.Z - Box.Min.Z);
		const double S = H * 100.0 / ModelH;
		BodyMesh->SetRelativeScale3D(FVector(S));
		BodyMesh->SetRelativeLocation(FVector(0, 0, -Box.Min.Z * S));
		BodyMesh->SetVisibility(true);
		ProcBody->SetVisibility(false);
	}
	else
	{
		BodyMesh->SetVisibility(false);
		ProcBody->SetVisibility(true);
		if (bShip) { VehicleMeshBuilder::BuildStarship(ProcBody, Vehicle.Height, Vehicle.Diameter); }
		else { VehicleMeshBuilder::BuildSuperHeavy(ProcBody, Vehicle.Height, Vehicle.Diameter); }
	}
	CameraArm->TargetArmLength = static_cast<float>(H * 100.0 * 3.0);
	CameraArm->TargetOffset = FVector(0, 0, H * 50.0);
}

void AStarshipPawn::SetManualAxes(float InThrottleRate, float InPitch, float InYaw, float InRoll)
{
	ThrottleRate = FMath::Clamp(InThrottleRate, -1.f, 1.f);
	PitchInput = FMath::Clamp(InPitch, -1.f, 1.f);
	YawInput = FMath::Clamp(InYaw, -1.f, 1.f);
	RollInput = FMath::Clamp(InRoll, -1.f, 1.f);
}

void AStarshipPawn::AdjustEngines(int32 Delta)
{
	Manual.Engines = FMath::Clamp(Manual.Engines + Delta, 1, Scenario.Vehicle.MaxLandingEngines);
}

void AStarshipPawn::ToggleAutopilot()
{
	bAutopilot = !bAutopilot;
	if (!bAutopilot && Session)
	{
		const FlightCore::FStepInfo& Last = Session->GetLastStep();
		if (Last.Engines > 0) { Manual.Engines = Last.Engines; Manual.Throttle = Last.Throttle; }
	}
}

void AStarshipPawn::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (MissionSession && !MissionSession->IsAtTerminal())
	{
		// The mission timeline plays before the flyable end; an impossible plan never reaches it.
		MissionSession->Advance(DeltaSeconds);
		if (MissionSession->IsAtTerminal()) { SetActorHiddenInGame(false); }
		return;
	}
	if (!Session || Session->GetOutcome() != FlightCore::EOutcome::Flying) { return; }

	if (bSyncToSequence)
	{
		// Render shots: Movie Render Queue drives the LS_Render_* sequence at a fixed frame rate (warm-up and
		// temporal samples included), and the flight is stepped to match its clock, so every frame shows the
		// same moment of the flight on every run.
		if (!SyncSequence.IsValid())
		{
			for (TActorIterator<ALevelSequenceActor> It(GetWorld()); It; ++It)
			{
				const ULevelSequence* Seq = It->GetSequence();
				if (Seq && Seq->GetName().StartsWith(TEXT("LS_Render_"))) { SyncSequence = *It; break; }
			}
		}
		const ULevelSequencePlayer* Player = SyncSequence.IsValid() ? SyncSequence->GetSequencePlayer() : nullptr;
		if (Player)
		{
			const double Target = SequenceStartS + SyncTimeScale * FMath::Max(0.0, Player->GetCurrentTime().AsSeconds());
			while (Session->GetTime() + 0.5 * FlightCore::FixedDt < Target && Session->GetOutcome() == FlightCore::EOutcome::Flying)
			{
				Session->Step(bAutopilot, Manual);
			}
		}
		ApplyState();
		return;
	}

	const FlightCore::FVehicleConstants& V = Scenario.Vehicle;
	Manual.Throttle = FMath::Clamp(Manual.Throttle + ThrottleRate * StarshipPawnPrivate::ThrottleSlewPerS * DeltaSeconds, 0.0, 1.0);
	Manual.GimbalX = PitchInput * V.MaxGimbal;
	Manual.GimbalZ = -YawInput * V.MaxGimbal;
	Manual.RcsX = PitchInput * V.RcsTorque;
	Manual.RcsZ = -YawInput * V.RcsTorque;
	Manual.RcsY = RollInput * V.RcsTorque;

	Accumulator = FMath::Min(Accumulator + DeltaSeconds, StarshipPawnPrivate::MaxStepsPerFrame * FlightCore::FixedDt);
	while (Accumulator >= FlightCore::FixedDt && Session->GetOutcome() == FlightCore::EOutcome::Flying)
	{
		Session->Step(bAutopilot, Manual);
		Accumulator -= FlightCore::FixedDt;
	}
	ApplyState();
}

void AStarshipPawn::ApplyState()
{
	if (!Session) { return; }
	const FlightCore::FState& St = Session->GetState();
	const FlightCore::FKinematics K = FlightCore::ComputeKinematics(St, Scenario.Vehicle.Height);
	const FVector BaseCm = FlightUnits::ToUnrealCm(K.Base);
	SetActorLocationAndRotation(BaseCm, FlightUnits::ToUnrealQuat(St.Q));

	// Single source of truth for per-engine plumes (#26) sharing EngineBitmask with telemetry (#25).
	const FlightCore::FPlumeFrame Plumes = FlightCore::BuildPlumeFrameFromSession(*Session);
	const bool bOn = Plumes.ActivePlumes > 0;
	const double T = Session->GetTime();
	const double Flicker = 1.0 + 0.05 * FMath::Sin(T * 53.0) + 0.03 * FMath::Sin(T * 119.0);

	const FlightCore::FEnginePlumeState* RefSl = nullptr;
	const FlightCore::FEnginePlumeState* RefRvac = nullptr;
	for (const FlightCore::FEnginePlumeState& E : Plumes.Engines)
	{
		if (E.bActive && !E.bVacuumNozzle && !RefSl) { RefSl = &E; }
		if (E.bActive && E.bVacuumNozzle && !RefRvac) { RefRvac = &E; }
	}
	const FlightCore::FEnginePlumeState* RefAny = RefSl ? RefSl : RefRvac;

	if (Plume->GetAsset())
	{
		Plume->SetVariableFloat(TEXT("User.Throttle"), static_cast<float>(Plumes.Throttle));
		Plume->SetVariableFloat(TEXT("User.Engines"), static_cast<float>(Plumes.ActivePlumes));
		Plume->SetVariableInt(TEXT("User.EngineBitmaskLow"), static_cast<int32>(Plumes.EngineBitmask & 0xFFFFFFFFULL));
		Plume->SetVariableInt(TEXT("User.EngineBitmaskHigh"), static_cast<int32>((Plumes.EngineBitmask >> 32) & 0xFFFFFFFFULL));
		Plume->SetVariableFloat(TEXT("User.AmbientDensity"), static_cast<float>(Plumes.AmbientPressureRatio));
		Plume->SetVariableFloat(TEXT("User.AmbientPressureRatio"), static_cast<float>(Plumes.AmbientPressureRatio));
		Plume->SetVariableFloat(TEXT("User.PlumeLengthM"), static_cast<float>(Plumes.ClusterLengthM));
		Plume->SetVariableFloat(TEXT("User.PlumeDiameterM"), static_cast<float>(Plumes.ClusterDiameterM));
		Plume->SetVariableFloat(TEXT("User.ShockDiamondContrast"), static_cast<float>(RefSl ? RefSl->ShockDiamondContrast : 0.0));
		Plume->SetVariableInt(TEXT("User.IsShip"), Scenario.VehicleId == FlightCore::EVehicle::Ship ? 1 : 0);
		Plume->SetVariableInt(TEXT("User.RVacActiveCount"), Plumes.VacuumActive);
		if (RefAny)
		{
			Plume->SetVariableLinearColor(TEXT("User.CoreColor"),
				FLinearColor(static_cast<float>(RefAny->CoreColor.R), static_cast<float>(RefAny->CoreColor.G), static_cast<float>(RefAny->CoreColor.B), 1.f));
			Plume->SetVariableLinearColor(TEXT("User.OuterColor"),
				FLinearColor(static_cast<float>(RefAny->OuterColor.R), static_cast<float>(RefAny->OuterColor.G), static_cast<float>(RefAny->OuterColor.B), 1.f));
		}
	}

	// Per-engine emissive methalox plumes on nozzle sockets (always active as lightweight Mac fallback).
	PlumeLight->SetIntensity(bOn ? static_cast<float>(450000.0 * Plumes.Throttle * FMath::Sqrt(static_cast<double>(Plumes.ActivePlumes)) * Flicker) : 0.f);
	if (RefAny)
	{
		PlumeLight->SetLightColor(FLinearColor(
			static_cast<float>(RefAny->OuterColor.R),
			static_cast<float>(RefAny->OuterColor.G),
			static_cast<float>(RefAny->OuterColor.B)));
	}

	for (int32 I = 0; I < EnginePlumeMeshes.Num(); ++I)
	{
		UStaticMeshComponent* Comp = EnginePlumeMeshes[I];
		if (I < static_cast<int32>(Plumes.Engines.size()) && Plumes.Engines[I].bActive)
		{
			const FlightCore::FEnginePlumeState& E = Plumes.Engines[I];
			const double EngFlicker = 1.0 + 0.04 * FMath::Sin(T * 57.0 + I * 1.7);
			const double LenM = E.PlumeLengthM * EngFlicker;
			const double DiamM = E.PlumeDiameterM;
			Comp->SetVisibility(true);
			Comp->SetRelativeLocation(FVector(E.SocketX * 100.0, E.SocketZ * 100.0, -LenM * 50.0));
			Comp->SetRelativeScale3D(FVector(DiamM, DiamM, LenM));
		}
		else
		{
			Comp->SetVisibility(false);
		}
	}

	if (PlumeSlMid && RefSl)
	{
		PlumeSlMid->SetScalarParameterValue(TEXT("Throttle"), static_cast<float>(Plumes.Throttle));
		PlumeSlMid->SetScalarParameterValue(TEXT("AmbientDensity"), static_cast<float>(Plumes.AmbientPressureRatio));
		PlumeSlMid->SetVectorParameterValue(TEXT("OuterColor"), FLinearColor(
			static_cast<float>(RefSl->OuterColor.R), static_cast<float>(RefSl->OuterColor.G), static_cast<float>(RefSl->OuterColor.B), 1.f));
		PlumeSlMid->SetVectorParameterValue(TEXT("CoreColor"), FLinearColor(
			static_cast<float>(RefSl->CoreColor.R), static_cast<float>(RefSl->CoreColor.G), static_cast<float>(RefSl->CoreColor.B), 1.f));
	}
	if (PlumeRvacMid && RefRvac)
	{
		PlumeRvacMid->SetScalarParameterValue(TEXT("Throttle"), static_cast<float>(Plumes.Throttle * 0.85));
		PlumeRvacMid->SetScalarParameterValue(TEXT("AmbientDensity"), static_cast<float>(Plumes.AmbientPressureRatio));
		PlumeRvacMid->SetVectorParameterValue(TEXT("OuterColor"), FLinearColor(
			static_cast<float>(RefRvac->OuterColor.R), static_cast<float>(RefRvac->OuterColor.G), static_cast<float>(RefRvac->OuterColor.B), 1.f));
		PlumeRvacMid->SetVectorParameterValue(TEXT("CoreColor"), FLinearColor(
			static_cast<float>(RefRvac->CoreColor.R), static_cast<float>(RefRvac->CoreColor.G), static_cast<float>(RefRvac->CoreColor.B), 1.f));
	}

	// Sea-level Mach shock diamonds along the active SL core; fade out monotonically with altitude.
	const bool bShowDiamonds = RefSl && RefSl->ShockDiamondCount > 0 && RefSl->ShockDiamondContrast > 0.02;
	for (int32 I = 0; I < MachDiamonds.Num(); ++I)
	{
		UStaticMeshComponent* D = MachDiamonds[I];
		const bool bVis = bShowDiamonds && (I < RefSl->ShockDiamondCount);
		D->SetVisibility(bVis);
		if (bVis)
		{
			const double Taper = FMath::Max(0.28, 1.0 - 0.14 * I);
			const double DW = RefSl->NozzleExitDiameterM * 0.85 * Taper * FMath::Sqrt(Plumes.Throttle);
			const double DL = RefSl->ShockDiamondSpacingM * 0.65 * Taper * Flicker;
			const double ZOffsetCm = -(I + 0.75) * RefSl->ShockDiamondSpacingM * 100.0;
			D->SetRelativeScale3D(FVector(DW, DW, DL));
			D->SetRelativeLocation(FVector(0.0, 0.0, ZOffsetCm));
		}
	}
	if (DiamondMid)
	{
		const double Contrast = bShowDiamonds ? RefSl->ShockDiamondContrast * Flicker : 0.0;
		DiamondMid->SetScalarParameterValue(TEXT("Intensity"), static_cast<float>(Contrast));
	}

	// Ground dust / steam / regolith impingement cloud below 120 m altitude.
	const bool bDust = bOn && K.Base.Y < 120.0 && K.Base.Y > -5.0;
	GroundDust->SetVisibility(bDust);
	if (bDust)
	{
		const double Prox = FMath::Clamp(1.0 - K.Base.Y / 120.0, 0.0, 1.0);
		const double RadiusM = (18.0 + 75.0 * Prox * Plumes.Throttle) * (0.95 + 0.05 * FMath::Sin(T * 17.0));
		const double HeightM = 5.0 + 18.0 * Prox * Plumes.Throttle;
		GroundDust->SetWorldLocation(FVector(BaseCm.X, BaseCm.Y, HeightM * 30.0));
		GroundDust->SetWorldScale3D(FVector(RadiusM, RadiusM, HeightM));
		if (DustMid)
		{
			DustMid->SetScalarParameterValue(TEXT("Opacity"), static_cast<float>(0.55 * Prox * Plumes.Throttle));
		}
	}
}

FVector AStarshipPawn::GetVehicleCenter() const
{
	return GetActorLocation() + GetActorUpVector() * (Scenario.Vehicle.Height * 50.0);
}

float AStarshipPawn::GetVehicleHeightCm() const
{
	return static_cast<float>(Scenario.Vehicle.Height * 100.0);
}
