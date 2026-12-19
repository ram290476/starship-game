#include "StarshipCinematicCamera.h"
#include "StarshipPawn.h"
#include "CineCameraComponent.h"

AStarshipCinematicCamera::AStarshipCinematicCamera(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
	PrimaryActorTick.bCanEverTick = true;
}

void AStarshipCinematicCamera::SetTarget(AStarshipPawn* InTarget)
{
	Target = InTarget;
	UCineCameraComponent* Cine = GetCineCameraComponent();
	Cine->FocusSettings.FocusMethod = ECameraFocusMethod::Tracking;
	Cine->FocusSettings.TrackingFocusSettings.ActorToTrack = InTarget;
	Cine->CurrentAperture = Shot == EStarshipShot::LowSurface ? 5.6f : 4.0f;
	SmoothedFocal = 0.f;
}

void AStarshipCinematicCamera::SetShot(EStarshipShot InShot)
{
	Shot = InShot;
	UCineCameraComponent* Cine = GetCineCameraComponent();
	// Super 35 filmback for every preset; the low surface shot stops down for deeper focus on the ground.
	Cine->Filmback.SensorWidth = 24.89f;
	Cine->Filmback.SensorHeight = 18.67f;
	Cine->CurrentAperture = Shot == EStarshipShot::LowSurface ? 5.6f : 4.0f;
}

void AStarshipCinematicCamera::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (!Target) { return; }
	const FVector Aim = Target->GetVehicleCenter();
	const FVector From = GetActorLocation();
	SetActorRotation(FRotationMatrix::MakeFromX(Aim - From).Rotator());
	UCineCameraComponent* Cine = GetCineCameraComponent();
	const double Dist = FVector::Dist(Aim, From);
	const double Visible = Target->GetVehicleHeightCm() / FMath::Max(0.05f, FrameFill);
	const double Focal = Cine->Filmback.SensorHeight * Dist / FMath::Max(1.0, Visible);
	const float MaxFocal = Shot == EStarshipShot::LowSurface ? 200.f : 800.f;
	const float Wanted = static_cast<float>(FMath::Clamp(Focal, 24.0, static_cast<double>(MaxFocal)));
	// Ease the zoom instead of snapping it: an operator's zoom lags the subject slightly.
	SmoothedFocal = SmoothedFocal <= 0.f ? Wanted
		: FMath::FInterpTo(SmoothedFocal, Wanted, DeltaSeconds, 1.f / FMath::Max(0.05f, ZoomLagS));
	Cine->CurrentFocalLength = SmoothedFocal;
}
