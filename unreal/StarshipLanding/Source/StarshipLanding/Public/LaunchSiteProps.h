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

UCLASS()
class STARSHIPLANDING_API AProductionSiteProp : public AActor
{
	GENERATED_BODY()
public:
	AProductionSiteProp();

	// Sequence step 1 staging & rollout anchors (in world cm) for #42 rollout transport and #43 aerial camera start.
	UFUNCTION(BlueprintCallable, Category = "Starbase|Production") FVector GetBoosterStagingWorldCm() const;
	UFUNCTION(BlueprintCallable, Category = "Starbase|Production") FVector GetShipStagingWorldCm() const;
	UFUNCTION(BlueprintCallable, Category = "Starbase|Production") FVector GetHighway4ExitWorldCm() const;
	UFUNCTION(BlueprintCallable, Category = "Starbase|Production") FVector GetAerialCameraStartWorldCm() const;

	// StageIndex: 0 = Staged at production site, 1 = Booster rollout initiated toward TX 4, 2 = Ship rollout initiated toward TX 4.
	UFUNCTION(BlueprintCallable, Category = "Starbase|Production") void SetRolloutStage(int32 StageIndex);

	UPROPERTY(VisibleAnywhere) TObjectPtr<USceneComponent> Root;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> KitMesh;
	UPROPERTY(VisibleAnywhere) TArray<TObjectPtr<UStaticMeshComponent>> FallbackParts;
	UPROPERTY(BlueprintReadOnly, Category = "Starbase|Production") int32 RolloutStage = 0;
};

// A Gigabay (vehicle integration building) for sites other than Starbase, Texas (whose Gigabay is part of
// AProductionSiteProp). Uses the EnvKit SM_Gigabay mesh when imported, else a weathered steel box with the
// two tall end doors, sized by HeightM from Sites.json.
UCLASS()
class STARSHIPLANDING_API AGigabayProp : public AActor
{
	GENERATED_BODY()
public:
	AGigabayProp();
	void Configure(float HeightM);
	UPROPERTY(VisibleAnywhere) TObjectPtr<USceneComponent> Root;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> KitMesh;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> Shell;
	UPROPERTY(VisibleAnywhere) TArray<TObjectPtr<UStaticMeshComponent>> Doors;
};
