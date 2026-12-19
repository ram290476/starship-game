#include "StarshipPawn.h"
#include "FlightUnits.h"
#include "StarshipLanding.h"
#include "VehicleMeshBuilder.h"
#include "Camera/CameraComponent.h"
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
	constexpr int32 NumMachDiamonds = 4;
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

	PlumeOuter = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("PlumeOuter"));
	PlumeOuter->SetupAttachment(Root);
	PlumeOuter->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	PlumeOuter->SetCastShadow(false);
	if (Cone.Succeeded()) { PlumeOuter->SetStaticMesh(Cone.Object); }
	PlumeOuter->SetRelativeRotation(FRotator(180.f, 0.f, 0.f));
	PlumeOuter->SetVisibility(false);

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
	PlumeLight->SetLightColor(FLinearColor(0.85f, 0.90f, 1.0f));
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
		PlumeMid = UMaterialInstanceDynamic::Create(PM, this);
		PlumeOuter->SetMaterial(0, PlumeMid);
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
		UE_LOG(LogStarship, Log, TEXT("No Niagara plume at %s; using emissive Mach-diamond plume."), *PlumeSystemPath.ToString());
	}
	ApplyState();
}

void AStarshipPawn::RestartFlight()
{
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
		// Scale the imported model so its height matches the sourced vehicle height, base at the pivot.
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
		// Take over from what the autopilot was doing, so the switch does not jolt the vehicle.
		const FlightCore::FStepInfo& Last = Session->GetLastStep();
		if (Last.Engines > 0) { Manual.Engines = Last.Engines; Manual.Throttle = Last.Throttle; }
	}
}

void AStarshipPawn::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (!Session || Session->GetOutcome() != FlightCore::EOutcome::Flying) { return; }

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

	const FlightCore::FStepInfo& Step = Session->GetLastStep();
	const bool bOn = Step.Engines > 0 && Session->GetOutcome() == FlightCore::EOutcome::Flying;
	const double Throttle = bOn ? Step.Throttle : 0.0;
	const FlightCore::FBodyConstants& Body = FlightCore::GetBody(Scenario.BodyId);
	const double Ambient = Body.bAtmosphere ? FMath::Clamp(FlightCore::AtmosphericDensity(Body, K.Base.Y) / FlightCore::GetBody(FlightCore::EBody::Earth).Rho0, 0.0, 1.0) : 0.0;
	const double T = Session->GetTime();
	const double Flicker = 1.0 + 0.07 * FMath::Sin(T * 53.0) + 0.04 * FMath::Sin(T * 119.0);

	if (Plume->GetAsset())
	{
		Plume->SetVariableFloat(TEXT("User.Throttle"), static_cast<float>(Throttle));
		Plume->SetVariableFloat(TEXT("User.Engines"), static_cast<float>(bOn ? Step.Engines : 0));
		const uint64 Mask = bOn ? Step.EngineBitmask : 0ULL;
		Plume->SetVariableInt(TEXT("User.EngineBitmaskLow"), static_cast<int32>(Mask & 0xFFFFFFFFULL));
		Plume->SetVariableInt(TEXT("User.EngineBitmaskHigh"), static_cast<int32>((Mask >> 32) & 0xFFFFFFFFULL));
		Plume->SetVariableFloat(TEXT("User.AmbientDensity"), static_cast<float>(Ambient));
	}

	// Emissive methalox plume + Mach shock diamonds + dynamic engine illumination.
	PlumeOuter->SetVisibility(bOn);
	PlumeLight->SetIntensity(bOn ? static_cast<float>(450000.0 * Throttle * FMath::Sqrt(static_cast<double>(Step.Engines)) * Flicker) : 0.f);
	if (bOn)
	{
		const double EngScale = FMath::Sqrt(static_cast<double>(Step.Engines));
		const double LenM = (12.0 + 34.0 * Throttle * EngScale) * Flicker;
		const double VacuumSpread = 1.0 + 1.8 * (1.0 - Ambient);
		const double WidthM = Scenario.Vehicle.Diameter * (0.42 + 0.14 * EngScale) * VacuumSpread;
		PlumeOuter->SetRelativeScale3D(FVector(WidthM, WidthM, LenM));
		PlumeOuter->SetRelativeLocation(FVector(0.0, 0.0, -LenM * 50.0));
		if (PlumeMid)
		{
			PlumeMid->SetScalarParameterValue(TEXT("Throttle"), static_cast<float>(Throttle));
			PlumeMid->SetScalarParameterValue(TEXT("AmbientDensity"), static_cast<float>(Ambient));
		}

		// Sea-level Mach shock diamonds along the core; fade out in vacuum.
		const bool bShowDiamonds = Ambient > 0.05;
		for (int32 I = 0; I < MachDiamonds.Num(); ++I)
		{
			UStaticMeshComponent* D = MachDiamonds[I];
			D->SetVisibility(bShowDiamonds);
			if (bShowDiamonds)
			{
				const double Frac = (I + 0.8) / (MachDiamonds.Num() + 1.2);
				const double Taper = FMath::Max(0.25, 1.0 - Frac * 0.65);
				const double DW = Scenario.Vehicle.Diameter * 0.24 * Taper * FMath::Sqrt(Throttle);
				const double DL = (3.5 + 2.5 * Throttle) * Taper * Flicker;
				D->SetRelativeScale3D(FVector(DW, DW, DL));
				D->SetRelativeLocation(FVector(0.0, 0.0, -LenM * 100.0 * Frac * 0.75));
			}
		}
		if (DiamondMid)
		{
			DiamondMid->SetScalarParameterValue(TEXT("Intensity"), static_cast<float>(Ambient * Throttle * Flicker));
		}
	}
	else
	{
		for (UStaticMeshComponent* D : MachDiamonds) { D->SetVisibility(false); }
	}

	// Ground dust / steam / regolith impingement cloud below 120 m altitude.
	const bool bDust = bOn && K.Base.Y < 120.0 && K.Base.Y > -5.0;
	GroundDust->SetVisibility(bDust);
	if (bDust)
	{
		const double Prox = FMath::Clamp(1.0 - K.Base.Y / 120.0, 0.0, 1.0);
		const double RadiusM = (18.0 + 75.0 * Prox * Throttle) * (0.95 + 0.05 * FMath::Sin(T * 17.0));
		const double HeightM = 5.0 + 18.0 * Prox * Throttle;
		GroundDust->SetWorldLocation(FVector(BaseCm.X, BaseCm.Y, HeightM * 30.0));
		GroundDust->SetWorldScale3D(FVector(RadiusM, RadiusM, HeightM));
		if (DustMid)
		{
			DustMid->SetScalarParameterValue(TEXT("Opacity"), static_cast<float>(0.55 * Prox * Throttle));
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
