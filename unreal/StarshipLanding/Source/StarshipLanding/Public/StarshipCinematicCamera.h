// Ground-based tracking camera for recording: holds a fixed spot near the pad, follows the vehicle,
// zooms to keep it framed and tracks focus. See unreal/README.md, "Recording video".
#pragma once

#include "CoreMinimal.h"
#include "CineCameraActor.h"
#include "StarshipCinematicCamera.generated.h"

class AStarshipPawn;

UCLASS()
class STARSHIPLANDING_API AStarshipCinematicCamera : public ACineCameraActor
{
	GENERATED_BODY()
public:
	explicit AStarshipCinematicCamera(const FObjectInitializer& ObjectInitializer);
	void SetTarget(AStarshipPawn* InTarget);
	virtual void Tick(float DeltaSeconds) override;
	// Fraction of the frame height the vehicle should fill.
	UPROPERTY(EditAnywhere, Category = "Starship") float FrameFill = 0.35f;
private:
	UPROPERTY() TObjectPtr<AStarshipPawn> Target;
};
