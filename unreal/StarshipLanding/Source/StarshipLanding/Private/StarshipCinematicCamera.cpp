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
	Cine->CurrentAperture = FStop > 0.f ? FStop : (Shot == EStarshipShot::LowSurface ? 5.6f : 4.0f);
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
	Cine->CurrentAperture = FStop > 0.f ? FStop : (Shot == EStarshipShot::LowSurface ? 5.6f : 4.0f);
}

void AStarshipCinematicCamera::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (!Target) { return; }
	if (!bStarted) { StartLocation = GetActorLocation(); bStarted = true; }
	ShotTimeS += DeltaSeconds;
	// Slow dolly or crane drift from where the shot starts.
	if (!DollyCmPerS.IsNearlyZero()) { SetActorLocation(StartLocation + DollyCmPerS * ShotTimeS); }
	const FVector Up = Target->GetActorUpVector();
	const FVector Aim = Target->GetVehicleCenter() + Up * (0.5 * Target->GetVehicleHeightCm() * FMath::Clamp(AimAlong, -1.f, 1.f));
	const FVector From = GetActorLocation();
	FRotator Look = FRotationMatrix::MakeFromX(Aim - From).Rotator();
	if (ShakeAmount > 0.f)
	{
		// Engine noise shakes a nearby camera: strongest within ~150 m of the plume (the base is its origin), gone by
		// ~800 m. Smooth noise, under a degree. Set only on shots while the engines run.
		const FVector Base = Target->GetVehicleCenter() - Up * (0.5 * Target->GetVehicleHeightCm());
		const double Near = 1.0 - FMath::Clamp((FVector::Dist(Base, From) / 100.0 - 150.0) / 650.0, 0.0, 1.0);
		const double Amp = ShakeAmount * Near * 0.9;
		const double T = ShotTimeS;
		Look.Pitch += static_cast<float>(Amp * FMath::PerlinNoise1D(static_cast<float>(T * 7.3)));
		Look.Yaw += static_cast<float>(Amp * FMath::PerlinNoise1D(static_cast<float>(T * 6.1 + 17.0)));
		Look.Roll += static_cast<float>(0.4 * Amp * FMath::PerlinNoise1D(static_cast<float>(T * 4.7 + 41.0)));
	}
	SetActorRotation(Look);
	UCineCameraComponent* Cine = GetCineCameraComponent();
	if (FixedFocalMm > 0.f)
	{
		Cine->CurrentFocalLength = FixedFocalMm;
		return;
	}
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
