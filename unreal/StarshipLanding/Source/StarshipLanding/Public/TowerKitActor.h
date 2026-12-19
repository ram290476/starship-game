// High-fidelity modular Starbase tower and mount actor assembled from /Game/EnvKit/ StaticMeshes.
// Includes Pad 2 water deluge spray and bilateral flame-trench steam effects timed for static fire and launch.
// Falls back cleanly to ALaunchTowerProp / ALaunchPadProp in SpawnSiteProps when kit assets are absent.
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "TowerKitActor.generated.h"

class UHierarchicalInstancedStaticMeshComponent;
class UMaterialInstanceDynamic;
class UNiagaraComponent;
class UStaticMeshComponent;
class UStaticMesh;
class AStarshipPawn;

UENUM(BlueprintType)
enum class EPadOperationStage : uint8
{
	Idle,
	BoosterLift,
	StaticFire,
	ShipStacking,
	Launch,
	ShipCatch
};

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

	// Manually trigger or release Pad 2 water deluge & trench steam (e.g. booster static fire sequence).
	void SetDelugeOverride(bool bActive, float Intensity = 1.f);
	// Pose carriage, chopsticks, Ship QD arm, and deluge for launch-sequence steps 2-5 and 7 on Pad 1 / Pad 2.
	void SetPadOperationStage(EPadOperationStage Stage);
	// Force LOD level (0=auto, 1=LOD0, 2=LOD1, 3=LOD2) across static/moving tower & mount components.
	void SetForcedLodLevel(int32 ForcedLodModel);

	virtual void Tick(float DeltaSeconds) override;

	UPROPERTY(VisibleAnywhere) TObjectPtr<USceneComponent> Root;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UHierarchicalInstancedStaticMeshComponent> TrussSections;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> CrownAndMast;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> CarriageRails;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> ElevatorShaft;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> MountStructure;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> PadStructures;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> Carriage;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> ArmLeft;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> ArmRight;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> ShipQDArm;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> ElevatorCar;

	// Lightweight Mac-memory-safe deluge spray & bilateral flame-trench steam effects (Pad 2).
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> DelugeWaterSpray;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> DelugeSteamNorth;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> DelugeSteamSouth;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UNiagaraComponent> DelugeNiagara;
	UPROPERTY(Config, EditAnywhere, Category = "Starship|Deluge") FSoftObjectPath DelugeSystemPath;

private:
	void UpdateDelugeEffects(float DeltaSeconds, const AStarshipPawn* Pawn);

	UPROPERTY() TObjectPtr<UMaterialInstanceDynamic> DelugeWaterMid;
	UPROPERTY() TObjectPtr<UMaterialInstanceDynamic> DelugeSteamMid;

	FString TowerVariant;
	FString MountVariant;
	bool bShipCatch = false;
	bool bHasDeluge = false;
	bool bDelugeOverride = false;
	float DelugeOverrideIntensity = 0.f;
	float DelugeWaterAlpha = 0.f;
	float DelugeSteamAlpha = 0.f;
	float DelugeTailTimerS = 0.f;
	float TowerHeightM = 144.5f;
	float CarriageZCm = 10000.f;
	float ArmOpenAngleDeg = 16.f;
	float ArmCurrentAngleDeg = 16.f;
	float QdRetractAlpha = 1.f;
	FVector PadWorldPosCm = FVector::ZeroVector;
	TWeakObjectPtr<AStarshipPawn> CachedPawn;
	bool bLoggedCatchPose = false;
};
