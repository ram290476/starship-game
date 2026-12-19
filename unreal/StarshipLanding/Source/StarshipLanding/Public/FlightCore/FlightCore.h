// FlightCore: engine-independent flight physics for the Starship landing sim.
//
// Plain C++17 with no Unreal headers, so the same code compiles inside the UE module
// and in the CI test harness (unreal/tests/flightcore). Ported from the Three.js build
// (PR #2, src/physics and src/sim). Units are SI. Frame: +Y up, X east, Z south.
// The Unreal side converts to centimetres and Z-up (see StarshipPawn.cpp).
//
// Every constant has a source URL or is marked "game assumption".
#pragma once

#include <cstdint>
#include <string>
#include <vector>

namespace FlightCore
{
	constexpr double Pi = 3.14159265358979323846;

	// Conventional standard gravity, used only to turn Isp into mass flow.
	// https://physics.nist.gov/cgi-bin/cuu/Value?gn
	constexpr double G0 = 9.80665;

	// game assumption: fixed 120 Hz physics step.
	constexpr double FixedDt = 1.0 / 120.0;

	enum class EBody { Earth, Moon, Mars };
	enum class EVehicle { Ship, Booster };
	enum class EMissionMode { Descent, ShipFullFlight, BoosterFullFlight };

	struct FVec3 { double X = 0, Y = 0, Z = 0; };
	struct FQuat4 { double W = 1, X = 0, Y = 0, Z = 0; };

	struct FBodyConstants
	{
		EBody Id;
		const char* Name;
		double G;           // m/s^2
		double Rho0;        // kg/m^3 at the surface; 0 means no drag
		double ScaleHeight; // m
		bool bAtmosphere;
	};

	struct FEngineConstants
	{
		const char* Name;
		double ThrustSL;  // N, one engine
		double ThrustVac; // N, one engine
		double IspSL;     // s
		double IspVac;    // s
	};

	struct FVehicleConstants
	{
		EVehicle Id;
		const char* Name;
		double Height;             // m
		double Diameter;           // m
		double DryMass;            // kg (game assumption, see .cpp)
		double PropellantCapacity; // kg
		int EngineCount;
		int MaxLandingEngines;
		FEngineConstants Engine;
		double MinThrottle;
		double MaxGimbal;  // rad
		double RcsTorque;  // N*m
		double CdAxial;
		double CdBroadside;
	};

	struct FLandingTolerances
	{
		double MaxAbsVerticalSpeed;
		double MaxHorizontalSpeed;
		double MaxTiltDeg;
		double MaxPositionError;
		double Altitude;     // target base altitude, m
		double AltitudeBand; // allowed |altitude error|, m
	};

	const FBodyConstants& GetBody(EBody Body);
	const FVehicleConstants& GetVehicle(EVehicle Vehicle);
	const FEngineConstants& RaptorSeaLevel();
	const FEngineConstants& RaptorVacuum();
	FLandingTolerances PadTolerances();
	FLandingTolerances CatchTolerances();

	// game assumption: chopstick pin line height on a ~144 m tower, and pins 4 m below the nose.
	constexpr double ChopstickAltitudeM = 100.0;
	constexpr double PinBelowNoseM = 4.0;
	double CatchBaseAltitude(const FVehicleConstants& V);

	// Math
	double Clamp(double V, double Lo, double Hi);
	FVec3 Add(const FVec3& A, const FVec3& B);
	FVec3 Sub(const FVec3& A, const FVec3& B);
	FVec3 Scale(const FVec3& A, double S);
	double Dot(const FVec3& A, const FVec3& B);
	FVec3 Cross(const FVec3& A, const FVec3& B);
	double Length(const FVec3& A);
	FVec3 Normalize(const FVec3& A);
	FQuat4 MulQuat(const FQuat4& A, const FQuat4& B);
	FQuat4 NormalizeQuat(const FQuat4& Q);
	FQuat4 QuatAxisAngle(const FVec3& Axis, double Angle);
	FVec3 RotateVec(const FQuat4& Q, const FVec3& V);
	FVec3 InverseRotateVec(const FQuat4& Q, const FVec3& V);
	FQuat4 IntegrateQuat(const FQuat4& Q, const FVec3& W, double Dt);
	inline double Deg(double R) { return R * 180.0 / Pi; }
	inline double Rad(double D) { return D * Pi / 180.0; }

	// State: CG position, world velocity, body-to-world quaternion, body angular velocity.
	struct FState
	{
		FVec3 P;
		FVec3 V;
		FQuat4 Q;
		FVec3 W; // body frame, rad/s
		double Propellant = 0; // kg
	};

	struct FControl
	{
		int Engines = 0;
		double Throttle = 0;
		double GimbalX = 0;
		double GimbalZ = 0;
		double RcsX = 0, RcsY = 0, RcsZ = 0;
		// When true, StepVehicle permits up to V.EngineCount (e.g. Ship 6-engine ascent: 3 SL + 3 RVac).
		bool bAllowFullCluster = false;
	};

	struct FKinematics
	{
		FVec3 Nose;
		FVec3 Base;
		FVec3 BaseVel;
		double TiltRad = 0;
	};

	FKinematics ComputeKinematics(const FState& S, double Length);
	double AtmosphericDensity(const FBodyConstants& Body, double AltitudeM);
	FVec3 AerodynamicDrag(const FBodyConstants& Body, double Altitude, const FVec3& Velocity, const FVec3& Nose,
		const FVehicleConstants& V);
	double MassFlowRate(double ThrustN, double IspS);
	void EnginePerformance(const FEngineConstants& E, const FBodyConstants& Body, double AltitudeM, double& OutThrust, double& OutIsp);
	FVec3 ThrustBodyDirection(double GimbalX, double GimbalZ);
	FVec3 GimbalMoment(double Height, double Thrust, double GimbalX, double GimbalZ);
	double PitchInertia(const FVehicleConstants& V, double Mass);
	double RollInertia(const FVehicleConstants& V, double Mass);

	struct FStepInfo { double Thrust = 0; int Engines = 0; double Throttle = 0; uint64_t EngineBitmask = 0; };
	FState StepVehicle(const FState& S, const FControl& C, const FBodyConstants& Body, const FVehicleConstants& V, double Dt, FStepInfo* OutInfo = nullptr);

	struct FLandingSample
	{
		double VerticalSpeed = 0;
		double HorizontalSpeed = 0;
		double TiltDeg = 0;
		double PositionError = 0;
		double BaseAltitude = 0;
		bool bCrashed = false;
	};

	struct FLandingScore
	{
		bool bSuccess = false;
		int Score = 0; // 0..1000
		bool bCrashed = false;
		std::vector<std::string> Reasons;
	};

	FLandingScore ScoreLanding(const FLandingSample& Sample, const FLandingTolerances& Tol);

	struct FGuidanceTarget
	{
		FBodyConstants Body;
		FVehicleConstants Vehicle;
		double TargetX = 0;
		double TargetZ = 0;
		double TargetBaseAlt = 0;
		bool bCatch = false;
		EMissionMode MissionMode = EMissionMode::Descent;
	};

	// Suicide-burn guidance plus a rate-command attitude loop (port of src/physics/autopilot.ts).
	class FAutopilot
	{
	public:
		explicit FAutopilot(const FGuidanceTarget& InTarget) : Target(InTarget) {}
		FControl Act(const FState& S, std::string& OutPhase);
	private:
		void PickThrottle(double DesiredThrust, double ThrustPerEngine, int& OutEngines, double& OutThrottle);
		FControl ActShipFullFlight(const FState& S, std::string& OutPhase);
		FControl ActBoosterFullFlight(const FState& S, std::string& OutPhase);
		FVec3 RcsCommand(const FState& S, const FVec3& Nose, const FVec3& DesiredUp, double Mass) const;
		enum class EShipFullFlightStage { Ascent, Coast, BellyFlop, Flip3, Burn2, Burn1 };
		enum class EBoosterFullFlightStage { Liftoff, Ascent, HotStaging, Boostback, Coast, LandingBurn13, LandingBurn5, LandingBurn3 };
		FGuidanceTarget Target;
		long long Tick = 0;
		int Flipping = -1; // -1 unset, 0 no, 1 yes
		EShipFullFlightStage FullFlightStage = EShipFullFlightStage::Ascent;
		EBoosterFullFlightStage BoosterStage = EBoosterFullFlightStage::Liftoff;
		long long StageTicks = 0;
		bool bFlipComplete = false;
	};

	// Scenario: where and how the terminal descent starts.
	struct FScenario
	{
		EVehicle VehicleId = EVehicle::Ship;
		EBody BodyId = EBody::Earth;
		FVehicleConstants Vehicle{};
		EMissionMode MissionMode = EMissionMode::Descent;
		bool bCatch = false;
		double TargetX = 0;
		double TargetZ = 0;
		double TargetBaseAlt = 0;
		FState Initial;
		FLandingTolerances Tolerances{};
	};

	// bPadHasTower / bPadShipCatch come from the site data (Content/Data/Sites.json).
	// Earth catches: Super Heavy at any tower; the ship only where a source says the tower can catch it
	// (Starbase Pad B / OLP-2: https://en.wikipedia.org/wiki/SpaceX_Starbase).
	FScenario MakeScenario(EVehicle Vehicle, EBody Body, double PadX, double PadZ, bool bPadHasTower, bool bPadShipCatch);
	// Full-flight Ship mission (#27): pad launch (6 engines: 3 SL + 3 RVac) -> coast/apogee (0) ->
	// entry belly-flop near 60 deg (0) -> flip & landing burn (3 -> 2 -> 1 SL) -> pad landing or catch (0).
	FScenario MakeShipFullFlightScenario(EBody Body, double PadX, double PadZ, bool bPadHasTower, bool bPadShipCatch);
	// Full-flight Super Heavy Booster mission (#28): 33-engine liftoff with clamp release, QD swing-away & deluge steam ->
	// ascent -> hot-staging (3 engines) -> boostback (13 engines) -> coast/entry (0) -> landing burn (13 -> 5 -> 3) ->
	// tower-arm chopsticks catch (0), aligned within <= 2 s of SpaceX Flight 5 webcast timings.
	FScenario MakeBoosterFullFlightScenario(EBody Body, double PadX, double PadZ, bool bPadHasTower);

	// Launch pad & tower mechanical/deluge state (#28), tracked cleanly in FlightCore and consumed by ATowerKitActor.
	struct FLaunchPadState
	{
		bool bClampReleased = true;       // false during pre-liftoff clamp hold, flips true at liftoff (T+00:02)
		double ClampReleaseTimeS = -1.0;  // mission time when hold-down clamps released
		double QdSwingAngleDeg = 75.0;    // 0 deg = connected at mount, 75 deg = fully swung away
		bool bQdSwungAway = true;         // true once QD arm clears the vehicle (>= 45 deg)
		double QdSwingTimeS = -1.0;       // mission time when QD swing-away started
		bool bDelugeActive = false;       // true when water deluge & flame-trench steam are active
		double DelugeIntensity = 0.0;     // 0..1 deluge/steam intensity
		double DelugeStartTimeS = -1.0;   // mission time when deluge activated
		double ChopstickArmClosure = 0.0; // 0 = open (16 deg), 1 = closed on booster pins (3.5 deg)
		bool bArmsClosed = false;         // true once chopsticks close onto the booster at catch
		double CatchTimeS = -1.0;         // mission time when EOutcome::Catch occurred
	};

	enum class EOutcome { Flying, Touchdown, HardImpact, Catch, MissedChopsticks, TimedOut };
	const char* OutcomeName(EOutcome O);

	// Live flight session: used by the pawn every tick and by the headless test runner.
	class FFlightSession
	{
	public:
		explicit FFlightSession(const FScenario& InScenario);
		// Advance one fixed step. If bAutopilot is false, ManualControl is used.
		EOutcome Step(bool bAutopilot, const FControl& ManualControl);
		const FState& GetState() const { return State; }
		const FScenario& GetScenario() const { return Scenario; }
		const FLandingScore& GetScore() const { return Score; }
		const std::string& GetPhase() const { return Phase; }
		const FStepInfo& GetLastStep() const { return LastStep; }
		double GetTime() const { return Time; }
		EOutcome GetOutcome() const { return Outcome; }
		const FLaunchPadState& GetPadState() const { return PadState; }
		FLandingSample Sample(bool bCrashed) const;
	private:
		FScenario Scenario;
		FAutopilot Pilot;
		FState State;
		FLandingScore Score;
		FStepInfo LastStep;
		std::string Phase = "init";
		double Time = 0;
		double Hold = 0;
		bool bArmedForLanding = true;
		EOutcome Outcome = EOutcome::Flying;
		FLaunchPadState PadState{};
	};

	struct FRunResult { EOutcome Outcome; FLandingScore Score; double Time; };
	FRunResult RunAutopilot(const FScenario& Scenario, double MaxTime = 180.0);

	// ----------------------------------------- Telemetry & Per-Engine Bitmask
	// Shared between the telemetry overlay (#25) and per-engine plumes (#26).
	// game assumption: bit-to-engine ring/index mapping and symmetric ring firing order:
	//   Super Heavy (Booster, 33 engines):
	//     bits  0..2  (3):  Center ring (gimbaled), radius 0.19 R, angles 90, 210, 330 deg
	//     bits  3..12 (10): Middle ring (gimbaled), radius 0.48 R, angles 18 + 36*k deg (k = 0..9)
	//     bits 13..32 (20): Outer ring  (fixed),    radius 0.81 R, angles  9 + 18*k deg (k = 0..19)
	//   Starship (Ship, 6 engines):
	//     bits 0..2 (3): Sea-level center (gimbaled), radius 0.24 R, angles 90, 210, 330 deg
	//     bits 3..5 (3): Vacuum outer     (fixed),    radius 0.62 R, angles 30, 150, 270 deg
	enum class EEngineRing : uint8_t
	{
		Center = 0,
		Middle = 1,
		Outer = 2,
		SeaLevelCenter = 3,
		VacuumOuter = 4
	};

	struct FEngineSlot
	{
		int Index = 0;
		EEngineRing Ring = EEngineRing::Center;
		double XNorm = 0.0;
		double YNorm = 0.0;
		double RadiusNorm = 0.1;
		bool bGimbaled = false;
	};

	const std::vector<FEngineSlot>& GetEngineLayout(EVehicle Vehicle);
	int PopCount64(uint64_t Mask);
	uint64_t ComputeEngineBitmask(EVehicle Vehicle, int FiringEngines, double Throttle);
	double EngineBrightness(uint64_t EngineBitmask, int EngineIndex, double Throttle);

	struct FTelemetrySnapshot
	{
		EVehicle VehicleId = EVehicle::Ship;
		EOutcome Outcome = EOutcome::Flying;
		bool bAutopilot = true;

		double MissionTimeS = 0.0;
		double SpeedMs = 0.0;
		double AltitudeM = 0.0;
		double VerticalSpeedMs = 0.0;
		double HorizontalSpeedMs = 0.0;
		double PropellantKg = 0.0;
		double PropellantTonnes = 0.0;
		double PropellantPct = 0.0;
		double Throttle = 0.0;
		double ThrottlePct = 0.0;
		int FiringEngines = 0;
		int TotalEngines = 0;
		uint64_t EngineBitmask = 0;
		std::string Phase;

		std::string MissionTimeText;
		std::string SpeedText;
		std::string AltitudeText;
		std::string VerticalSpeedText;
		std::string HorizontalSpeedText;
		std::string PropellantText;
		std::string ThrottleText;
		std::string PhaseText;
		std::string EngineCountText;
	};

	FTelemetrySnapshot BuildTelemetrySnapshot(const FFlightSession& Session, bool bAutopilot = true);

	// ----------------------------------------- Per-Engine Raptor Plumes (#26)
	// Pure C++17 plume geometry, ambient-pressure expansion, shock diamonds, and blue-violet methalox colour model.
	// Driven directly by the shared EngineBitmask (#25) and Throttle so lit plumes == lit telemetry icons every frame.
	struct FPlumeColor
	{
		double R = 0.0;
		double G = 0.0;
		double B = 0.0;
	};

	struct FEnginePlumeState
	{
		int EngineIndex = 0;
		EEngineRing Ring = EEngineRing::Center;
		bool bVacuumNozzle = false;
		bool bActive = false;

		// Nozzle exit socket position in meters in the vehicle base plane (X, Z) from vehicle centerline.
		double SocketX = 0.0;
		double SocketZ = 0.0;
		double NozzleExitDiameterM = 1.3;

		double PlumeLengthM = 0.0;
		double PlumeDiameterM = 0.0;
		double LengthToDiameter = 0.0;
		double ExpansionRatio = 1.0;
		double AmbientPressureRatio = 1.0;

		int ShockDiamondCount = 0;
		double ShockDiamondSpacingM = 0.0;
		double ShockDiamondContrast = 0.0;

		FPlumeColor CoreColor;
		FPlumeColor OuterColor;
		double Intensity = 0.0;
	};

	struct FPlumeFrame
	{
		EVehicle VehicleId = EVehicle::Ship;
		uint64_t EngineBitmask = 0ULL;
		double Throttle = 0.0;
		double AltitudeM = 0.0;
		double AmbientPressureRatio = 1.0;

		int TotalEngines = 0;
		int ActivePlumes = 0;
		int SeaLevelActive = 0;
		int VacuumActive = 0;

		double ClusterLengthM = 0.0;
		double ClusterDiameterM = 0.0;
		double ClusterLengthToDiameter = 0.0;

		std::vector<FEnginePlumeState> Engines;
	};

	double AmbientPressureRatio(const FBodyConstants& Body, double AltitudeM);
	FPlumeFrame BuildPlumeFrame(EVehicle Vehicle, EBody BodyId, uint64_t EngineBitmask, double Throttle, double AltitudeM);
	FPlumeFrame BuildPlumeFrameFromSession(const FFlightSession& Session);
}
