// Parametric concrete launch pad / OLM, open-lattice Mechazilla chopstick tower, and cryo tank farm,
// placed from Sites.json. Swap for bespoke meshes once modelled.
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
	void Configure(bool bWithOlmRing);
	UPROPERTY(VisibleAnywhere) TObjectPtr<USceneComponent> Root;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> Slab;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> BlastCircle;
	UPROPERTY(VisibleAnywhere) TArray<TObjectPtr<UStaticMeshComponent>> OlmParts;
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
	UPROPERTY(VisibleAnywhere) TArray<TObjectPtr<UStaticMeshComponent>> StructuralParts;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> Carriage;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> ArmLeft;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> ArmRight;
};

UCLASS()
class STARSHIPLANDING_API ATankFarmProp : public AActor
{
	GENERATED_BODY()
public:
	ATankFarmProp();
	UPROPERTY(VisibleAnywhere) TObjectPtr<USceneComponent> Root;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> KitMesh;
	UPROPERTY(VisibleAnywhere) TArray<TObjectPtr<UStaticMeshComponent>> Tanks;
};
