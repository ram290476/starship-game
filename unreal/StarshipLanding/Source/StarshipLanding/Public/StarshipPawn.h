// The player vehicle: runs a FlightCore::FFlightSession at a fixed 120 Hz and mirrors it onto meshes,
// a Niagara plume and a chase camera.
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Pawn.h"
#include "Templates/UniquePtr.h"
#include "FlightCore/FlightCore.h"
#include "StarshipPawn.generated.h"

class UCameraComponent;
class UNiagaraComponent;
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

	// Optional imported meshes (see unreal/README.md, "3D models"). If they do not load, a parametric
	// placeholder built from engine basic shapes is used instead.
	UPROPERTY(Config, EditAnywhere, Category = "Starship") FSoftObjectPath ShipMeshPath;
	UPROPERTY(Config, EditAnywhere, Category = "Starship") FSoftObjectPath BoosterMeshPath;
	// Niagara system with float user parameters Throttle, Engines, AmbientDensity (see README, "Niagara plume").
	UPROPERTY(Config, EditAnywhere, Category = "Starship") FSoftObjectPath PlumeSystemPath;

protected:
	UPROPERTY(VisibleAnywhere) TObjectPtr<USceneComponent> Root;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> BodyMesh;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> NoseMesh;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> PlaceholderPlume;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UNiagaraComponent> Plume;
	UPROPERTY(VisibleAnywhere) TObjectPtr<USpringArmComponent> CameraArm;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UCameraComponent> ChaseCamera;

private:
	void BuildVisual(const FlightCore::FVehicleConstants& Vehicle);
	void ApplyState();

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
