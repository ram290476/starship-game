// Starbase rollout transport actor (#42): drives separate Booster and Ship SPMT rollout trips
// along the real OSM TX 4 / Boca Chica Blvd corridor from the Production Site (#41) to Pad A (#39)
// or Pad B (#40) chopstick lift zones, handing off directly to ATowerKitActor for #43 sequence Step 1.
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "RolloutTransportActor.generated.h"

class AProductionSiteProp;
class ATowerKitActor;
class UStaticMeshComponent;

UENUM(BlueprintType)
enum class ERolloutVehicleKind : uint8
{
	Booster,
	Ship
};

UENUM(BlueprintType)
enum class ERolloutTargetPad : uint8
{
	PadA,
	PadB
};

UCLASS()
class STARSHIPLANDING_API ARolloutTransportActor : public AActor
{
	GENERATED_BODY()

public:
	ARolloutTransportActor();

	// Links this rollout corridor to the production site and target pad tower for synchronized #43 sequence handoff.
	UFUNCTION(BlueprintCallable, Category = "Starbase|Rollout")
	void Configure(AProductionSiteProp* InProductionSite, ATowerKitActor* InTargetTower, ERolloutTargetPad InTargetPad);

	// Arc-length parameterized evaluation along the OSM TX 4 rollout polyline (NormalizedProgress in [0, 1]).
	UFUNCTION(BlueprintCallable, Category = "Starbase|Rollout")
	FTransform EvaluateRolloutTransform(ERolloutVehicleKind Vehicle, float NormalizedProgress) const;

	// Moves the Booster or Ship SPMT along the OSM corridor, syncing AProductionSiteProp::SetRolloutStage()
	// and signaling ATowerKitActor::SetPadOperationStage() upon arrival at the chopstick lift zone.
	UFUNCTION(BlueprintCallable, Category = "Starbase|Rollout")
	void SetRolloutProgress(ERolloutVehicleKind Vehicle, float NormalizedProgress);

	// World cm position of the Booster or Ship aft-skirt cradle top on its SPMT (570 cm Booster / 530 cm Ship).
	UFUNCTION(BlueprintCallable, Category = "Starbase|Rollout")
	FVector GetVehicleWorldCm(ERolloutVehicleKind Vehicle) const;

	// World cm position of the target pad's chopstick lift pickup zone (within 29 m chopstick reach).
	UFUNCTION(BlueprintCallable, Category = "Starbase|Rollout")
	FVector GetPadLiftZoneWorldCm(ERolloutTargetPad InTargetPad) const;

	// Total OSM polyline length in metres for the selected vehicle and target pad.
	UFUNCTION(BlueprintCallable, Category = "Starbase|Rollout")
	float GetCorridorLengthM(ERolloutVehicleKind Vehicle, ERolloutTargetPad InTargetPad) const;

	// Observed real-world rollout duration (~57 min at ~1.1 m/s) vs game-assumption cinematic duration (19 s at 180x).
	UFUNCTION(BlueprintCallable, Category = "Starbase|Rollout")
	float GetRealRolloutDurationS(ERolloutVehicleKind Vehicle) const;

	UFUNCTION(BlueprintCallable, Category = "Starbase|Rollout")
	float GetCinematicRolloutDurationS() const { return CinematicRolloutDurationS; }

	UPROPERTY(VisibleAnywhere) TObjectPtr<USceneComponent> Root;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> CorridorMesh;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> BoosterSpmtMesh;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> ShipSpmtMesh;

	UPROPERTY(BlueprintReadOnly, Category = "Starbase|Rollout") ERolloutTargetPad TargetPad = ERolloutTargetPad::PadB;
	UPROPERTY(BlueprintReadOnly, Category = "Starbase|Rollout") float BoosterProgress = 0.0f;
	UPROPERTY(BlueprintReadOnly, Category = "Starbase|Rollout") float ShipProgress = 0.0f;

	// Observed real-world walking-pace rollout speed (~2.5 mph / 1.1 m/s).
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Starbase|Rollout") float RealRolloutSpeedMps = 1.1f;
	// Game assumption: compressed per-trip rollout duration for #43 continuous aerial camera path (~180x).
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Starbase|Rollout") float CinematicRolloutDurationS = 19.0f;

private:
	void BuildRouteWaypoints(ERolloutVehicleKind Vehicle, ERolloutTargetPad InTargetPad, TArray<FVector>& OutPointsCm) const;

	TWeakObjectPtr<AProductionSiteProp> ProductionSite;
	TWeakObjectPtr<ATowerKitActor> TargetTower;
};
