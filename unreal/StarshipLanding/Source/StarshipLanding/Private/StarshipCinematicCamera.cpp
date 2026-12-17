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
	Cine->CurrentAperture = 5.6f;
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
	Cine->CurrentFocalLength = static_cast<float>(FMath::Clamp(Focal, 12.0, 1200.0));
}
