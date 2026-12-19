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
	// Super 35 width cropped to 16:9 (24.89 x 14.00 mm, as cinema cameras record 16:9) for every preset, so the
	// filmback matches 16:9 renders: with a 4:3 back (18.67 mm high) a camera that constrains its aspect ratio
	// pillarboxes 16:9 frames, and one that does not shows the vehicle a third larger than FrameFill asks. The low surface shot stops down for deeper focus on the ground.
	Cine->Filmback.SensorWidth = 24.89f;
	Cine->Filmback.SensorHeight = 14.00f;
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
