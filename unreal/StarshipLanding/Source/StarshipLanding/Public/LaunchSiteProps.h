// Parametric pad and chopstick tower, placed from Sites.json. Swap for real meshes once modelled.
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "LaunchSiteProps.generated.h"

class UStaticMeshComponent;

UCLASS()
class STARSHIPLANDING_API ALaunchPadProp : public AActor
{
	GENERATED_BODY()
public:
	ALaunchPadProp();
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> Slab;
};

UCLASS()
class STARSHIPLANDING_API ALaunchTowerProp : public AActor
{
	GENERATED_BODY()
public:
	ALaunchTowerProp();
	// HeightM from the site data; the chopsticks sit at FlightCore::ChopstickAltitudeM and reach toward the pad.
	void Configure(float HeightM, const FVector& PadWorldCm);
	UPROPERTY(VisibleAnywhere) TObjectPtr<USceneComponent> Root;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> Mast;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> ArmLeft;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> ArmRight;
};
