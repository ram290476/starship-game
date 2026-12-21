// The player vehicle: runs a FlightCore::FFlightSession at a fixed 120 Hz and mirrors it onto meshes,
// per-engine Raptor plumes on nozzle sockets (Super Heavy 33, Ship 6: 3 SL + 3 RVac) via Niagara + emissive
// Mach-diamond fallback for Mac memory, dynamic engine light, ground dust kick-up and a chase camera.
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Pawn.h"
#include "Templates/UniquePtr.h"
#include "FlightCore/FlightCore.h"
#include "FlightCore/MissionCore.h"
#include "StarshipPawn.generated.h"

class ALevelSequenceActor;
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
	// Mission mode: plays the mission timeline first (time-warped; SkipMission jumps to the end), then flies
	// TerminalScenario, the flyable end of the mission. The vehicle stays hidden until then.
	void StartMission(const FlightCore::FMissionPlan& Plan, const FlightCore::FScenario& TerminalScenario);
	void SkipMission();
	// Steps the flight ahead by Seconds of simulation time at once (fixed 120 Hz, current autopilot setting),
	// so a render shot can start mid-flight. Does nothing while the mission timeline is still playing.
	void FastForward(double Seconds);
	// Render shots (?Sync=seq): from now on the flight follows the clock of the render Level Sequence
	// (LS_Render_*) that Movie Render Queue plays, starting from the current flight time. Until that sequence
	// exists the flight holds still, so loading, shader compiling and warm-up frames never move it.
	void SyncToRenderSequence();
	// Slow motion for synced render shots: the flight advances TimeScale seconds per second of the sequence
	// (0.5 = half speed). 1 by default.
	void SetSyncTimeScale(double InTimeScale) { SyncTimeScale = FMath::Clamp(InTimeScale, 0.05, 4.0); }
	bool IsMissionTimelineActive() const { return MissionSession && !MissionSession->IsAtTerminal(); }
	const FlightCore::FMissionSession* GetMissionSession() const { return MissionSession.Get(); }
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
	// Niagara system driven by FlightCore::FPlumeFrame (User.Throttle, User.Engines, User.EngineBitmaskLow/High,
	// User.AmbientDensity, User.AmbientPressureRatio, User.ShockDiamondContrast, User.CoreColor, User.OuterColor).
	UPROPERTY(Config, EditAnywhere, Category = "Starship") FSoftObjectPath PlumeSystemPath;

protected:
	UPROPERTY(VisibleAnywhere) TObjectPtr<USceneComponent> Root;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> BodyMesh;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UProceduralMeshComponent> ProcBody;
	// Emissive mesh fallback pool: one cone per Raptor nozzle socket (up to 33 Booster / 6 Ship) for low Mac VRAM.
	UPROPERTY(VisibleAnywhere) TArray<TObjectPtr<UStaticMeshComponent>> EnginePlumeMeshes;
	// Sea-level Mach shock diamonds along active center/core plumes (fade out with altitude).
	UPROPERTY(VisibleAnywhere) TArray<TObjectPtr<UStaticMeshComponent>> MachDiamonds;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> GroundDust;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UPointLightComponent> PlumeLight;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UNiagaraComponent> Plume;
	UPROPERTY(VisibleAnywhere) TObjectPtr<USpringArmComponent> CameraArm;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UCameraComponent> ChaseCamera;

private:
	void BuildVisual(const FlightCore::FVehicleConstants& Vehicle);
	void ApplyState();

	UPROPERTY() TObjectPtr<UMaterialInstanceDynamic> PlumeSlMid;
	UPROPERTY() TObjectPtr<UMaterialInstanceDynamic> PlumeRvacMid;
	UPROPERTY() TObjectPtr<UMaterialInstanceDynamic> DiamondMid;
	UPROPERTY() TObjectPtr<UMaterialInstanceDynamic> DustMid;

	TUniquePtr<FlightCore::FFlightSession> Session;
	TUniquePtr<FlightCore::FMissionSession> MissionSession;
	FlightCore::FMissionPlan MissionPlan;
	FlightCore::FScenario Scenario;
	FlightCore::FControl Manual;
	double Accumulator = 0.0;
	bool bSyncToSequence = false;
	double SequenceStartS = 0.0;
	double SyncTimeScale = 1.0;
	TWeakObjectPtr<ALevelSequenceActor> SyncSequence;
	bool bAutopilot = true;
	bool bHasCustomMesh = false;
	float ThrottleRate = 0.f;
	float PitchInput = 0.f;
	float YawInput = 0.f;
	float RollInput = 0.f;
};
