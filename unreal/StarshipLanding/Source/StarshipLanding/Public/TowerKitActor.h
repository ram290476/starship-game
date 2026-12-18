// High-fidelity modular Starbase tower and mount actor assembled from /Game/EnvKit/ StaticMeshes.
// Falls back cleanly to ALaunchTowerProp / ALaunchPadProp in SpawnSiteProps when kit assets are absent.
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "TowerKitActor.generated.h"

class UHierarchicalInstancedStaticMeshComponent;
class UStaticMeshComponent;
class UStaticMesh;
class AStarshipPawn;

UCLASS()
class STARSHIPLANDING_API ATowerKitActor : public AActor
{
	GENERATED_BODY()
public:
	ATowerKitActor();

	// Returns true only when every required tower StaticMesh for TowerVariant exists in /Game/EnvKit/.
	static bool HasTowerKit(const FString& TowerVariant);
	// Returns true when the mount StaticMesh for MountVariant exists in /Game/EnvKit/.
	static bool HasMountKit(const FString& MountVariant);

	void Configure(const FString& InTowerVariant, const FString& InMountVariant, float HeightM, const FVector& PadWorldCm, bool bInShipCatch);

	virtual void Tick(float DeltaSeconds) override;

	UPROPERTY(VisibleAnywhere) TObjectPtr<USceneComponent> Root;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UHierarchicalInstancedStaticMeshComponent> TrussSections;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> CrownAndMast;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> CarriageRails;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> ElevatorShaft;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> MountStructure;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> Carriage;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> ArmLeft;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> ArmRight;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> ShipQDArm;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> ElevatorCar;

private:
	FString TowerVariant;
	FString MountVariant;
	bool bShipCatch = false;
	float TowerHeightM = 144.5f;
	float CarriageZCm = 10000.f;
	float ArmOpenAngleDeg = 16.f;
	float ArmCurrentAngleDeg = 16.f;
	float QdRetractAlpha = 1.f;
	FVector PadWorldPosCm = FVector::ZeroVector;
	TWeakObjectPtr<AStarshipPawn> CachedPawn;
	bool bLoggedCatchPose = false;
};
