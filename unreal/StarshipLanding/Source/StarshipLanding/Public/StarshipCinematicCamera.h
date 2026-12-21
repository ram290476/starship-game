// Ground-based tracking camera for recording: holds a fixed spot near the pad, follows the vehicle,
// zooms to keep it framed and tracks focus. See unreal/README.md, "Recording video".
#pragma once

#include "CoreMinimal.h"
#include "CineCameraActor.h"
#include "StarshipCinematicCamera.generated.h"

class AStarshipPawn;

// Shot presets (see AStarshipGameMode::PlaceCinematicCamera).
UENUM()
enum class EStarshipShot : uint8
{
	GroundTelephoto, // launch-broadcast ground camera
	TowerLevel,      // level with the chopsticks for catches
	LowSurface,      // low lander/rover view on the Moon and Mars
};

UCLASS()
class STARSHIPLANDING_API AStarshipCinematicCamera : public ACineCameraActor
{
	GENERATED_BODY()
public:
	explicit AStarshipCinematicCamera(const FObjectInitializer& ObjectInitializer);
	void SetTarget(AStarshipPawn* InTarget);
	void SetShot(EStarshipShot InShot);
	virtual void Tick(float DeltaSeconds) override;
	// Fraction of the frame height the vehicle should fill.
	UPROPERTY(EditAnywhere, Category = "Starship") float FrameFill = 0.35f;
	// Seconds for the zoom to catch up with the framing target, so the lens breathes like a camera operator's.
	UPROPERTY(EditAnywhere, Category = "Starship") float ZoomLagS = 0.6f;
	// Render shot options (RenderScenarios.json; matched to Ram's launch references, see docs/wiki/Render-Scenarios.md).
	// Where in the vehicle the camera points: 0 = centre, -1 = engines (base), +1 = nose.
	UPROPERTY(EditAnywhere, Category = "Starship") float AimAlong = 0.f;
	// A fixed lens in mm instead of the automatic framing (close-ups and wide shots near the vehicle).
	UPROPERTY(EditAnywhere, Category = "Starship") float FixedFocalMm = 0.f;
	// The camera drifts at this speed (cm/s), like a slow dolly or crane move.
	UPROPERTY(EditAnywhere, Category = "Starship") FVector DollyCmPerS = FVector::ZeroVector;
	// Handheld-style shake from the engines' noise: 0 = locked off, 1 = strong when the plume is close.
	UPROPERTY(EditAnywhere, Category = "Starship") float ShakeAmount = 0.f;
	// Aperture; 0 keeps the shot preset's.
	UPROPERTY(EditAnywhere, Category = "Starship") float FStop = 0.f;
private:
	UPROPERTY() TObjectPtr<AStarshipPawn> Target;
	EStarshipShot Shot = EStarshipShot::GroundTelephoto;
	float SmoothedFocal = 0.f;
	FVector StartLocation = FVector::ZeroVector;
	bool bStarted = false;
	double ShotTimeS = 0.0;
};
