#include "StarshipPawn.h"
#include "FlightUnits.h"
#include "StarshipLanding.h"
#include "Camera/CameraComponent.h"
#include "Components/StaticMeshComponent.h"
#include "GameFramework/SpringArmComponent.h"
#include "NiagaraComponent.h"
#include "NiagaraSystem.h"
#include "UObject/ConstructorHelpers.h"

namespace StarshipPawnPrivate
{
	// game assumption: placeholder nose cone length for the ship mesh.
	constexpr double ShipNoseM = 12.0;
	// game assumption: manual throttle slew, full range in 2 s.
	constexpr double ThrottleSlewPerS = 0.5;
	// game assumption: never run more than this many physics steps per rendered frame.
	constexpr int32 MaxStepsPerFrame = 12;
}

AStarshipPawn::AStarshipPawn()
{
	PrimaryActorTick.bCanEverTick = true;
	ShipMeshPath = FSoftObjectPath(TEXT("/Game/Vehicles/SM_Starship.SM_Starship"));
	BoosterMeshPath = FSoftObjectPath(TEXT("/Game/Vehicles/SM_SuperHeavy.SM_SuperHeavy"));
	PlumeSystemPath = FSoftObjectPath(TEXT("/Game/FX/NS_RaptorPlume.NS_RaptorPlume"));

	Root = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	SetRootComponent(Root);

	static ConstructorHelpers::FObjectFinder<UStaticMesh> Cylinder(TEXT("/Engine/BasicShapes/Cylinder.Cylinder"));
	static ConstructorHelpers::FObjectFinder<UStaticMesh> Cone(TEXT("/Engine/BasicShapes/Cone.Cone"));

	BodyMesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Body"));
	BodyMesh->SetupAttachment(Root);
	BodyMesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	if (Cylinder.Succeeded()) { BodyMesh->SetStaticMesh(Cylinder.Object); }

	NoseMesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Nose"));
	NoseMesh->SetupAttachment(Root);
	NoseMesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	if (Cone.Succeeded()) { NoseMesh->SetStaticMesh(Cone.Object); }

	PlaceholderPlume = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("PlaceholderPlume"));
	PlaceholderPlume->SetupAttachment(Root);
	PlaceholderPlume->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	PlaceholderPlume->SetCastShadow(false);
	if (Cone.Succeeded()) { PlaceholderPlume->SetStaticMesh(Cone.Object); }
	PlaceholderPlume->SetRelativeRotation(FRotator(180.f, 0.f, 0.f));
	PlaceholderPlume->SetVisibility(false);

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
	ChaseCamera->SetFieldOfView(55.f);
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

	if (UNiagaraSystem* System = Cast<UNiagaraSystem>(PlumeSystemPath.TryLoad()))
	{
		Plume->SetAsset(System);
		Plume->Activate(true);
	}
	else
	{
		UE_LOG(LogStarship, Log, TEXT("No Niagara plume at %s; using the placeholder cone."), *PlumeSystemPath.ToString());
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
	const double D = Vehicle.Diameter;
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
		NoseMesh->SetVisibility(false);
	}
	else
	{
		const double NoseH = bShip ? StarshipPawnPrivate::ShipNoseM : 0.0;
		const double BodyH = H - NoseH;
		BodyMesh->SetRelativeScale3D(FVector(D, D, BodyH));
		BodyMesh->SetRelativeLocation(FVector(0, 0, BodyH * 50.0));
		NoseMesh->SetVisibility(bShip);
		NoseMesh->SetRelativeScale3D(FVector(D, D, FMath::Max(0.01, NoseH)));
		NoseMesh->SetRelativeLocation(FVector(0, 0, (BodyH + NoseH * 0.5) * 100.0));
	}
	CameraArm->TargetArmLength = static_cast<float>(H * 100.0 * 3.2);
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
	SetActorLocationAndRotation(FlightUnits::ToUnrealCm(K.Base), FlightUnits::ToUnrealQuat(St.Q));

	const FlightCore::FStepInfo& Step = Session->GetLastStep();
	const double Throttle = Step.Engines > 0 ? Step.Throttle : 0.0;
	const FlightCore::FBodyConstants& Body = FlightCore::GetBody(Scenario.BodyId);
	const double Ambient = Body.bAtmosphere ? FlightCore::AtmosphericDensity(Body, K.Base.Y) / FlightCore::GetBody(FlightCore::EBody::Earth).Rho0 : 0.0;
	if (Plume->GetAsset())
	{
		Plume->SetVariableFloat(TEXT("User.Throttle"), static_cast<float>(Throttle));
		Plume->SetVariableFloat(TEXT("User.Engines"), static_cast<float>(Step.Engines));
		Plume->SetVariableFloat(TEXT("User.AmbientDensity"), static_cast<float>(Ambient));
	}
	else
	{
		// Placeholder: a cone whose length follows thrust and widens in vacuum, like a real under-expanded plume.
		const bool bOn = Step.Engines > 0;
		PlaceholderPlume->SetVisibility(bOn);
		if (bOn)
		{
			const double Len = 10.0 + 40.0 * Throttle * FMath::Sqrt(static_cast<double>(Step.Engines));
			const double Width = Scenario.Vehicle.Diameter * (0.5 + 0.6 * (1.0 - FMath::Min(1.0, Ambient)));
			PlaceholderPlume->SetRelativeScale3D(FVector(Width, Width, Len));
			PlaceholderPlume->SetRelativeLocation(FVector(0, 0, -Len * 50.0));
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
