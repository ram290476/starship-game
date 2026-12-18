// The player vehicle: runs a FlightCore::FFlightSession at a fixed 120 Hz and mirrors it onto meshes,
// a Niagara + emissive Mach-diamond Raptor plume, dynamic engine light, ground dust kick-up and a chase camera.
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Pawn.h"
#include "Templates/UniquePtr.h"
#include "FlightCore/FlightCore.h"
#include "StarshipPawn.generated.h"

class UCameraComponent;
class UMaterialInstanceDynamic;
class UNiagaraComponent;
class UPointLightComponent;
class UProceduralMeshComponent;
class USpringArmComponent;
class UStaticMeshComponent;

UCLASS(Config = Game)
class STARSHIPLANDING_API AStarshipPawn : public APawn
{
	GENERATED_BODY()

public:
	AStarshipPawn();

	void StartFlight(const FlightCore::FScenario& InScenario);
	void RestartFlight();

	// Manual input, -1..1. Throttle is a rate (W/S), the rest are direct deflections.
	void SetManualAxes(float InThrottleRate, float InPitch, float InYaw, float InRoll);
	void AdjustEngines(int32 Delta);
	void ToggleAutopilot();
	bool IsAutopilot() const { return bAutopilot; }

	const FlightCore::FFlightSession* GetSession() const { return Session.Get(); }
	double GetCommandedThrottle() const { return Manual.Throttle; }
	int32 GetCommandedEngines() const { return Manual.Engines; }
	FVector GetVehicleCenter() const;
	float GetVehicleHeightCm() const;

	virtual void Tick(float DeltaSeconds) override;

	// Optional imported Sketchfab CC BY 4.0 meshes (see unreal/README.md, "3D models"). If they do not load,
	// VehicleMeshBuilder constructs a stainless-steel + heat-tile procedural mesh instead.
	UPROPERTY(Config, EditAnywhere, Category = "Starship") FSoftObjectPath ShipMeshPath;
	UPROPERTY(Config, EditAnywhere, Category = "Starship") FSoftObjectPath BoosterMeshPath;
	// Niagara system with float user parameters User.Throttle, User.Engines, User.AmbientDensity.
	UPROPERTY(Config, EditAnywhere, Category = "Starship") FSoftObjectPath PlumeSystemPath;

protected:
	UPROPERTY(VisibleAnywhere) TObjectPtr<USceneComponent> Root;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> BodyMesh;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UProceduralMeshComponent> ProcBody;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> PlumeOuter;
	UPROPERTY(VisibleAnywhere) TArray<TObjectPtr<UStaticMeshComponent>> MachDiamonds;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> GroundDust;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UPointLightComponent> PlumeLight;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UNiagaraComponent> Plume;
	UPROPERTY(VisibleAnywhere) TObjectPtr<USpringArmComponent> CameraArm;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UCameraComponent> ChaseCamera;

private:
	void BuildVisual(const FlightCore::FVehicleConstants& Vehicle);
	void ApplyState();

	UPROPERTY() TObjectPtr<UMaterialInstanceDynamic> PlumeMid;
	UPROPERTY() TObjectPtr<UMaterialInstanceDynamic> DiamondMid;
	UPROPERTY() TObjectPtr<UMaterialInstanceDynamic> DustMid;

	TUniquePtr<FlightCore::FFlightSession> Session;
	FlightCore::FScenario Scenario;
	FlightCore::FControl Manual;
	double Accumulator = 0.0;
	bool bAutopilot = true;
	bool bHasCustomMesh = false;
	float ThrottleRate = 0.f;
	float PitchInput = 0.f;
	float YawInput = 0.f;
	float RollInput = 0.f;
};
