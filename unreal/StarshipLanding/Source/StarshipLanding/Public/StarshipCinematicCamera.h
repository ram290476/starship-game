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
private:
	UPROPERTY() TObjectPtr<AStarshipPawn> Target;
	EStarshipShot Shot = EStarshipShot::GroundTelephoto;
	float SmoothedFocal = 0.f;
};
