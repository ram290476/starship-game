// MissionCore: engine-independent mission planning and a time-warped mission timeline for the
// Starship sim (Starlink, rideshare, stations, NASA observatories, tankers, depot-to-HLS propellant
// transfer, crewed and cargo Moon landings, crewed Mars landing).
//
// Plain C++17 with no Unreal headers, like FlightCore, so the same code runs in the game and in the
// CI test harness (unreal/tests/flightcore/test_missioncore.cpp). Units are SI unless a name says km.
//
// What is simulated here is the mission *between* the flyable parts: orbital mechanics (vis-viva,
// Hohmann and patched-conic transfers), the rocket equation for every burn, propellant bookkeeping
// for tankers, the depot and the receiving ship, and payload deployment. The flyable parts (terminal
// landing on Earth, the Moon or Mars, and the booster catch) still run in FlightCore::FFlightSession;
// MakeTerminalScenario() hands over to it when the timeline reaches its last phase.
//
// Every constant has a source URL or is marked "game assumption". The mission catalogue here is
// mirrored by Content/Data/Missions.json, and tools/tests checks that the two agree.
#pragma once

#include "FlightCore/FlightCore.h"

#include <string>
#include <vector>

namespace FlightCore
{
	// ------------------------------------------------------------------ Bodies for orbital mechanics
	struct FOrbitalBody
	{
		EBody Id;
		const char* Name;
		double Mu;          // m^3/s^2
		double Radius;      // m (mean)
		double SemiMajorAU; // around the Sun, metres (Moon: around the Earth)
	};

	const FOrbitalBody& GetOrbitalBody(EBody Body);
	double SunMu(); // m^3/s^2

	// --------------------------------------------------------------------------- Orbital mechanics
	double CircularVelocity(double Mu, double RadiusM);
	double VisViva(double Mu, double RadiusM, double SemiMajorM);
	double EscapeVelocity(double Mu, double RadiusM);
	// Two-impulse Hohmann transfer between circular orbits of radius R1 and R2 around Mu.
	double HohmannDeltaV1(double Mu, double R1, double R2);
	double HohmannDeltaV2(double Mu, double R1, double R2);
	double HohmannTransferTime(double Mu, double R1, double R2);
	// Burn from a circular parking orbit (radius RPark) to a hyperbolic excess speed VInf (Oberth).
	double DepartureDeltaV(double Mu, double RPark, double VInf);

	// --------------------------------------------------------------------------- Rocket equation
	double ExhaustVelocity(double IspS);
	double RocketDeltaV(double IspS, double M0, double Mf);
	// Propellant needed to give a stack of FinalMass (dry + payload + reserve left after the burn) a DeltaV.
	double PropellantForDeltaV(double IspS, double FinalMass, double DeltaV);

	// --------------------------------------------------------------------------- Vehicle variants
	enum class EShipVariant { StarlinkPez, CargoDoor, Tanker, Depot, HlsCrew, HlsCargo, MarsCrew };
	const char* ShipVariantName(EShipVariant V);

	struct FShipVariantConstants
	{
		EShipVariant Id;
		const char* Name;
		double DryMass;            // kg, game assumption (see .cpp)
		double PropellantCapacity; // kg, main tanks (SpaceX Block 3: 1,600 t)
		double EarthReturnReserve; // kg kept for deorbit, entry and landing; 0 for ships that stay in space
		bool bReturnsToEarth;
	};
	const FShipVariantConstants& GetShipVariant(EShipVariant V);

	// Ascent model (ship part, from hot staging to a circular orbit). See the .cpp for sources.
	double StagingSpeed();
	double AscentIsp();
	double ShipAscentDeltaV(double OrbitAltitudeM);
	// Payload the ship variant can carry to a circular orbit of this altitude, keeping its Earth-return reserve.
	double MaxPayloadToOrbit(EShipVariant V, double OrbitAltitudeM);
	// Main-tank propellant left on arrival in orbit, with a given payload (before any reserve is held back).
	double PropellantInOrbit(EShipVariant V, double OrbitAltitudeM, double PayloadKg);

	// --------------------------------------------------------------------------- Missions
	enum class EMissionType
	{
		StarlinkDeploy,
		RideshareDeploy,
		StationDeploy,
		ObservatoryDeploy,
		TankerToDepot,
		DepotToHlsTransfer,
		LunarCrewLanding,
		LunarCargoLanding,
		MarsCrewLanding,
	};
	const char* MissionTypeName(EMissionType T);

	// flown = done on a real flight; planned = announced or contracted; conceptual = studied or invented here.
	enum class EMissionStatus { Flown, Planned, Conceptual };
	const char* MissionStatusName(EMissionStatus S);

	enum class EMissionPhase
	{
		Prelaunch,
		Ascent,
		BoosterReturn,
		OrbitInsertion,
		PayloadDeploy,
		TankerFlights,
		Rendezvous,
		PropellantTransfer,
		TransferInjection,
		Cruise,
		OrbitCapture,
		Descent,
		SurfaceStay,
		LunarAscent,
		DeorbitAndEntry,
		TerminalLanding,
		Complete,
	};
	const char* MissionPhaseName(EMissionPhase P);

	struct FMissionSpec
	{
		const char* Id;
		const char* Name;
		EMissionType Type;
		EShipVariant Variant;
		EMissionStatus Status;
		double PayloadMassKg;  // total payload in the bay at liftoff
		int PayloadUnits;      // satellites, modules or customers deployed one by one
		double DeployIntervalS;
		double OrbitAltitudeKm; // parking or deployment orbit
		int Crew;
		EBody Destination;      // where the ship ends its mission (Earth = returns or stays in Earth orbit)
		const char* Note;
	};

	const std::vector<FMissionSpec>& GetMissionCatalogue();
	const FMissionSpec* FindMission(const std::string& Id);

	struct FPhasePlan
	{
		EMissionPhase Phase;
		std::string Label;
		double DurationS = 0;
		double DeltaV = 0;       // m/s by the mission ship in this phase
		double PropellantKg = 0; // burned by the mission ship in this phase
		int Units = 0;           // payload units deployed, or tanker flights flown, in this phase
	};

	struct FPropellantLedger
	{
		double ShipInOrbitKg = 0;      // left in the mission ship's tanks on reaching orbit
		double DepotInOrbitKg = 0;     // left in the depot's tanks on reaching orbit (0 without a depot)
		double PerTankerDeliveredKg = 0;
		double NeededFromDepotKg = 0;  // to fill the receiving ship for its departure
		int TankerFlights = 0;
		double BoilOffKg = 0;
		double TransferLossKg = 0;
		double DeliveredToShipKg = 0;
		double ShipAfterTransferKg = 0;
	};

	struct FMissionPlan
	{
		const FMissionSpec* Spec = nullptr;
		std::vector<FPhasePlan> Phases;
		FPropellantLedger Propellant;
		double TotalDurationS = 0;
		double TotalShipDeltaV = 0;  // after orbit insertion
		double ShipDeltaVCapacity = 0;
		bool bFeasible = true;
		std::vector<std::string> Problems;
	};

	// Tanker logistics: how many tankers fill a depot that then fills the receiving ship to NeededKg.
	// game assumption values for transfer losses, boil-off and launch cadence are in the .cpp.
	FPropellantLedger PlanTankerCampaign(double NeededInShipKg, double ShipArrivalKg, bool bUseDepot);

	FMissionPlan BuildMissionPlan(const FMissionSpec& Spec);

	// --------------------------------------------------------------------------- Propellant transfer
	// Ship-to-ship transfer: settling thrust, then a pressure-fed flow from donor to receiver.
	struct FTransferState
	{
		double DonorKg = 0;
		double ReceiverKg = 0;
		double ReceiverCapacityKg = 0;
		double LostKg = 0;  // vented or boiled off during the transfer
		double TimeS = 0;
		bool bSettled = false;
		bool bComplete = false;
	};
	// One fixed step of a transfer. TargetKg is how much the receiver should end with.
	FTransferState StepTransfer(const FTransferState& S, double TargetKg, double Dt);
	double TransferFlowRate(); // kg/s, game assumption

	// --------------------------------------------------------------------------- Mission timeline
	// Plays a mission plan back at game speed: every phase gets a few real seconds on screen,
	// with the mission clock and propellant counters interpolated through it.
	class FMissionSession
	{
	public:
		explicit FMissionSession(const FMissionPlan& InPlan);
		// Real seconds; returns true while there is timeline left before the terminal (flyable) phase.
		bool Advance(double RealDt);
		void SkipToTerminal();
		bool IsAtTerminal() const;
		bool IsAborted() const { return !Plan.bFeasible; }
		const FMissionPlan& GetPlan() const { return Plan; }
		int GetPhaseIndex() const { return PhaseIndex; }
		const FPhasePlan* GetPhase() const;
		double GetPhaseProgress() const; // 0..1
		double GetMissionTime() const;   // mission seconds
		int GetUnitsDone() const;        // deployed payloads or tanker flights so far
		std::string StatusLine() const;
		static double RealSecondsPerPhase();
	private:
		FMissionPlan Plan;
		int PhaseIndex = 0;
		double PhaseReal = 0;
	};

	// Hands over to FlightCore: the flyable end of the mission. Ship missions that end on the Moon or
	// Mars land there; ships that come home land or are caught at the pad; ships that stay in space
	// (depot, HLS before its crew, observatory) hand over to the booster catch of their launch.
	FScenario MakeTerminalScenario(const FMissionSpec& Spec, EVehicle Requested, double PadX, double PadZ,
		bool bPadHasTower, bool bPadShipCatch);
	std::string FormatMissionClock(double Seconds);
}
