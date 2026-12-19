#include "FlightCore/MissionCore.h"

#include <algorithm>
#include <cmath>
#include <cstdio>

namespace FlightCore
{
	// ------------------------------------------------------------------ Bodies
	// GM and mean radius from the NASA planetary fact sheets:
	//   Earth GM 0.39860e6 km^3/s^2, mean radius 6371.0 km, a = 149.598e6 km
	//     https://nssdc.gsfc.nasa.gov/planetary/factsheet/earthfact.html
	//   Moon  GM 0.00490e6 km^3/s^2 (4902.8), mean radius 1737.4 km, a = 0.3844e6 km (around the Earth)
	//     https://nssdc.gsfc.nasa.gov/planetary/factsheet/moonfact.html
	//   Mars  GM 0.042828e6 km^3/s^2, mean radius 3389.5 km, a = 227.956e6 km
	//     https://nssdc.gsfc.nasa.gov/planetary/factsheet/marsfact.html
	//   Sun   GM 132,712e6 km^3/s^2  https://nssdc.gsfc.nasa.gov/planetary/factsheet/sunfact.html
	static const FOrbitalBody GOrbitalBodies[3] = {
		{ EBody::Earth, "Earth", 3.986004418e14, 6371.0e3, 149.598e9 },
		{ EBody::Moon, "Moon", 4.9028e12, 1737.4e3, 384.4e6 },
		{ EBody::Mars, "Mars", 4.2828e13, 3389.5e3, 227.956e9 },
	};
	const FOrbitalBody& GetOrbitalBody(EBody Body) { return GOrbitalBodies[static_cast<int>(Body)]; }
	double SunMu() { return 1.32712e20; }

	// ------------------------------------------------------------------ Orbital mechanics
	double CircularVelocity(double Mu, double RadiusM) { return std::sqrt(Mu / RadiusM); }
	double VisViva(double Mu, double RadiusM, double SemiMajorM) { return std::sqrt(Mu * (2.0 / RadiusM - 1.0 / SemiMajorM)); }
	double EscapeVelocity(double Mu, double RadiusM) { return std::sqrt(2.0 * Mu / RadiusM); }

	double HohmannDeltaV1(double Mu, double R1, double R2)
	{
		return VisViva(Mu, R1, 0.5 * (R1 + R2)) - CircularVelocity(Mu, R1);
	}

	double HohmannDeltaV2(double Mu, double R1, double R2)
	{
		return CircularVelocity(Mu, R2) - VisViva(Mu, R2, 0.5 * (R1 + R2));
	}

	double HohmannTransferTime(double Mu, double R1, double R2)
	{
		const double A = 0.5 * (R1 + R2);
		return Pi * std::sqrt(A * A * A / Mu);
	}

	double DepartureDeltaV(double Mu, double RPark, double VInf)
	{
		return std::sqrt(VInf * VInf + 2.0 * Mu / RPark) - CircularVelocity(Mu, RPark);
	}

	// ------------------------------------------------------------------ Rocket equation
	double ExhaustVelocity(double IspS) { return IspS * G0; }
	double RocketDeltaV(double IspS, double M0, double Mf) { return ExhaustVelocity(IspS) * std::log(M0 / Mf); }
	double PropellantForDeltaV(double IspS, double FinalMass, double DeltaV)
	{
		return FinalMass * (std::exp(DeltaV / ExhaustVelocity(IspS)) - 1.0);
	}

	// ------------------------------------------------------------------ Ship variants
	// Propellant capacity 1,600 t (Block 3): https://www.spacex.com/vehicles/starship/
	// Dry masses are game assumptions, starting from FlightCore's 100 t ship (no official Block 3 figures):
	//   Depot +5 t (extra insulation, vacuum jacketing and batteries described for the depot ship,
	//     https://en.wikipedia.org/wiki/Starship_Propellant_Transfer_Demonstration);
	//   HLS crew +20 t (cabin, airlock, landing legs, upper-hull landing thrusters; no heat shield or flaps),
	//   HLS cargo +15 t, Mars crew +20 t (cabin and life support). game assumption.
	// Earth-return reserve 40 t: game assumption covering the deorbit burn, flip and landing burn of a
	// ~100 t ship with margin. Ships that stay in space keep none.
	static const FShipVariantConstants GVariants[] = {
		{ EShipVariant::StarlinkPez, "Starship (Starlink PEZ dispenser)", 100000.0, 1600000.0, 40000.0, true },
		{ EShipVariant::CargoDoor, "Starship (cargo door)", 100000.0, 1600000.0, 40000.0, true },
		{ EShipVariant::Tanker, "Starship tanker", 100000.0, 1600000.0, 40000.0, true },
		{ EShipVariant::Depot, "Starship propellant depot", 105000.0, 1600000.0, 0.0, false },
		{ EShipVariant::HlsCrew, "Starship HLS (crew)", 120000.0, 1600000.0, 0.0, false },
		{ EShipVariant::HlsCargo, "Starship HLS (cargo)", 115000.0, 1600000.0, 0.0, false },
		{ EShipVariant::MarsCrew, "Starship (Mars crew)", 120000.0, 1600000.0, 0.0, false },
	};

	const FShipVariantConstants& GetShipVariant(EShipVariant V) { return GVariants[static_cast<int>(V)]; }
	const char* ShipVariantName(EShipVariant V) { return GetShipVariant(V).Name; }

	// Ascent (ship part). game assumptions:
	//   * hot staging at about 1,500 m/s (order of the Flight 5 webcast readout, ~5,400 km/h);
	//   * 600 m/s of gravity and steering losses for the ship from staging to orbit, and no credit for
	//     Earth's rotation (launch azimuths vary: Starlink shells are inclined);
	//   * an effective ascent Isp of 365 s, a blend of the sea-level Raptors (350 s vacuum,
	//     https://en.wikipedia.org/wiki/SpaceX_Super_Heavy) and Raptor Vacuum (380 s,
	//     https://en.wikipedia.org/wiki/SpaceX_Starship).
	// With these, a reusable ship lifts about 125 t to a 275 km orbit, in line with SpaceX's "100+ t"
	// reusable figure (https://www.spacex.com/vehicles/starship/).
	double StagingSpeed() { return 1500.0; }
	double AscentIsp() { return 365.0; }
	static constexpr double UpperStageLosses = 600.0;
	// In-space burns run on Raptor Vacuum, 380 s: https://en.wikipedia.org/wiki/SpaceX_Starship
	static constexpr double InSpaceIsp = 380.0;
	// Lunar and Mars landing burns run on the sea-level Raptors: 350 s vacuum Isp (Super Heavy page above).
	static constexpr double LandingIsp = 350.0;

	// The ship inserts into a low orbit (game assumption: 200 km) and raises it to the target with a
	// Hohmann transfer, so higher orbits cost more even though their circular speed is lower.
	static constexpr double InsertionAltitudeM = 200.0e3;

	double ShipAscentDeltaV(double OrbitAltitudeM)
	{
		const FOrbitalBody& E = GetOrbitalBody(EBody::Earth);
		const double R0 = E.Radius + InsertionAltitudeM;
		double Dv = CircularVelocity(E.Mu, R0) - StagingSpeed() + UpperStageLosses;
		if (OrbitAltitudeM > InsertionAltitudeM)
		{
			const double R1 = E.Radius + OrbitAltitudeM;
			Dv += HohmannDeltaV1(E.Mu, R0, R1) + HohmannDeltaV2(E.Mu, R0, R1);
		}
		return Dv;
	}

	double PropellantInOrbit(EShipVariant V, double OrbitAltitudeM, double PayloadKg)
	{
		const FShipVariantConstants& C = GetShipVariant(V);
		const double K = std::exp(ShipAscentDeltaV(OrbitAltitudeM) / ExhaustVelocity(AscentIsp()));
		const double Mf = (C.DryMass + C.PropellantCapacity + PayloadKg) / K;
		return std::max(0.0, Mf - C.DryMass - PayloadKg);
	}

	double MaxPayloadToOrbit(EShipVariant V, double OrbitAltitudeM)
	{
		const FShipVariantConstants& C = GetShipVariant(V);
		const double K = std::exp(ShipAscentDeltaV(OrbitAltitudeM) / ExhaustVelocity(AscentIsp()));
		// (D + F + P) / (D + R + P) = K  =>  P = (D + F - K (D + R)) / (K - 1)
		return std::max(0.0, (C.DryMass + C.PropellantCapacity - K * (C.DryMass + C.EarthReturnReserve)) / (K - 1.0));
	}

	// ------------------------------------------------------------------ Names
	const char* MissionTypeName(EMissionType T)
	{
		switch (T)
		{
		case EMissionType::StarlinkDeploy: return "Starlink deployment";
		case EMissionType::RideshareDeploy: return "Rideshare deployment";
		case EMissionType::StationDeploy: return "Space station delivery";
		case EMissionType::ObservatoryDeploy: return "Observatory delivery";
		case EMissionType::TankerToDepot: return "Tanker to depot";
		case EMissionType::DepotToHlsTransfer: return "Depot to HLS propellant transfer";
		case EMissionType::LunarCrewLanding: return "Crewed Moon landing";
		case EMissionType::LunarCargoLanding: return "Cargo Moon landing";
		case EMissionType::MarsCrewLanding: return "Crewed Mars landing";
		}
		return "?";
	}

	const char* MissionStatusName(EMissionStatus S)
	{
		switch (S)
		{
		case EMissionStatus::Flown: return "flown";
		case EMissionStatus::Planned: return "planned";
		case EMissionStatus::Conceptual: return "conceptual";
		}
		return "?";
	}

	const char* MissionPhaseName(EMissionPhase P)
	{
		switch (P)
		{
		case EMissionPhase::Prelaunch: return "prelaunch";
		case EMissionPhase::Ascent: return "ascent";
		case EMissionPhase::BoosterReturn: return "booster_return";
		case EMissionPhase::OrbitInsertion: return "orbit_insertion";
		case EMissionPhase::PayloadDeploy: return "payload_deploy";
		case EMissionPhase::TankerFlights: return "tanker_flights";
		case EMissionPhase::Rendezvous: return "rendezvous";
		case EMissionPhase::PropellantTransfer: return "propellant_transfer";
		case EMissionPhase::TransferInjection: return "transfer_injection";
		case EMissionPhase::Cruise: return "cruise";
		case EMissionPhase::OrbitCapture: return "orbit_capture";
		case EMissionPhase::Descent: return "descent";
		case EMissionPhase::SurfaceStay: return "surface_stay";
		case EMissionPhase::LunarAscent: return "lunar_ascent";
		case EMissionPhase::DeorbitAndEntry: return "deorbit_entry";
		case EMissionPhase::TerminalLanding: return "terminal_landing";
		case EMissionPhase::Complete: return "complete";
		}
		return "?";
	}

	// ------------------------------------------------------------------ Catalogue
	// Mirrored by Content/Data/Missions.json (with sources per mission); tools/tests checks they agree.
	//   Starlink V3: Flight 14 (Sep 28, 2026) put 26 Starlink V3 (~44,000 kg) into a ~275 km orbit,
	//     https://en.wikipedia.org/wiki/List_of_Starship_launches ; ~1,700 kg each is 44,000 / 26.
	//     Deployment interval 68 s (26 in about 30 min): game assumption, the same figure the MIT-licensed
	//     wjacobs20301/Starship-Simulator uses (src/sim/config/starshipV3.ts).
	//   Rideshare, stations, observatory, depot, HLS, Moon and Mars masses: game assumptions (none published).
	static const std::vector<FMissionSpec> GCatalogue = {
		{ "starlink_v3", "Starlink V3 deployment", EMissionType::StarlinkDeploy, EShipVariant::StarlinkPez, EMissionStatus::Flown,
			44200.0, 26, 68.0, 275.0, 0, EBody::Earth,
			"26 Starlink V3 through the PEZ door, as on Flight 14; ship returns for a pad landing or catch" },
		{ "rideshare", "Rideshare: customer satellites", EMissionType::RideshareDeploy, EShipVariant::CargoDoor, EMissionStatus::Planned,
			24000.0, 12, 120.0, 550.0, 0, EBody::Earth,
			"Twelve customer payloads released one by one into a 550 km orbit; payload mix is a game assumption" },
		{ "station_starlab", "Starlab station (Voyager and Airbus)", EMissionType::StationDeploy, EShipVariant::CargoDoor, EMissionStatus::Planned,
			70000.0, 1, 0.0, 400.0, 0, EBody::Earth,
			"Single-launch commercial station with European partner Airbus; station mass is a game assumption" },
		{ "station_vast_haven2", "Vast Haven-2 core module", EMissionType::StationDeploy, EShipVariant::CargoDoor, EMissionStatus::Planned,
			60000.0, 1, 0.0, 425.0, 0, EBody::Earth,
			"Haven-2 core module on Starship; module mass is a game assumption" },
		{ "observatory_l2", "NASA large observatory to Sun-Earth L2", EMissionType::ObservatoryDeploy, EShipVariant::CargoDoor, EMissionStatus::Conceptual,
			30000.0, 1, 0.0, 300.0, 0, EBody::Earth,
			"Conceptual Habitable-Worlds-class telescope; refuelled in orbit, then sent to L2; the ship is not recovered" },
		{ "tanker_to_depot", "Tanker flight to the depot", EMissionType::TankerToDepot, EShipVariant::Tanker, EMissionStatus::Planned,
			0.0, 1, 0.0, 300.0, 0, EBody::Earth,
			"One tanker docks with the depot, pushes its spare propellant across and comes home" },
		{ "hls_refuel", "Depot fills Starship HLS", EMissionType::DepotToHlsTransfer, EShipVariant::HlsCrew, EMissionStatus::Planned,
			10000.0, 0, 0.0, 300.0, 0, EBody::Earth,
			"Tankers fill the depot, then the depot transfers propellant to HLS for the Moon" },
		{ "moon_crew", "Crewed Moon landing (HLS)", EMissionType::LunarCrewLanding, EShipVariant::HlsCrew, EMissionStatus::Planned,
			10000.0, 0, 0.0, 300.0, 2, EBody::Moon,
			"Refuelled HLS flies to near-rectilinear halo orbit, meets the crew, lands near the south pole and returns to NRHO" },
		{ "moon_cargo", "Cargo Moon landing", EMissionType::LunarCargoLanding, EShipVariant::HlsCargo, EMissionStatus::Planned,
			50000.0, 1, 0.0, 300.0, 0, EBody::Moon,
			"Refuelled cargo Starship lands 50 t on the Moon and stays (one way); cargo mass is a game assumption" },
		{ "mars_crew", "Crewed Mars landing", EMissionType::MarsCrewLanding, EShipVariant::MarsCrew, EMissionStatus::Conceptual,
			100000.0, 0, 0.0, 300.0, 12, EBody::Mars,
			"Refuelled in Earth orbit, Hohmann transfer, aerobraking entry and a propulsive landing at Jezero; crew size is a game assumption" },
	};

	const std::vector<FMissionSpec>& GetMissionCatalogue() { return GCatalogue; }

	const FMissionSpec* FindMission(const std::string& Id)
	{
		for (const FMissionSpec& M : GCatalogue)
		{
			if (Id == M.Id) { return &M; }
		}
		return nullptr;
	}

	// ------------------------------------------------------------------ Tanker logistics
	// game assumptions (SpaceX and NASA publish no figures):
	//   * 1% of the propellant is lost (vented, chilldown, residuals) in each ship-to-ship transfer;
	//   * a depot (or a ship waiting in orbit) boils off 0.1% of its load per day;
	//   * one tanker reaches the depot every 6 days;
	//   * tankers and the depot fly to the depot orbit (300 km).
	// For scale, Wikipedia's launch list carries an estimate of 6 to 22 tankers for the uncrewed lunar
	// demo, and Ars Technica (via the Propellant Transfer Demonstration page) about ten:
	// https://en.wikipedia.org/wiki/List_of_Starship_launches ,
	// https://en.wikipedia.org/wiki/Starship_Propellant_Transfer_Demonstration
	static constexpr double TransferLoss = 0.01;
	static constexpr double BoilOffPerDay = 0.001;
	static constexpr double TankerCadenceDays = 6.0;
	static constexpr double DepotOrbitAltM = 300.0e3;
	static constexpr int MaxTankers = 60;

	FPropellantLedger PlanTankerCampaign(double NeededInShipKg, double ShipArrivalKg, bool bUseDepot)
	{
		FPropellantLedger L;
		L.ShipInOrbitKg = ShipArrivalKg;
		const FShipVariantConstants& Tanker = GetShipVariant(EShipVariant::Tanker);
		L.PerTankerDeliveredKg = std::max(0.0, PropellantInOrbit(EShipVariant::Tanker, DepotOrbitAltM, 0.0) - Tanker.EarthReturnReserve);
		const double Deficit = std::max(0.0, NeededInShipKg - ShipArrivalKg);
		L.NeededFromDepotKg = Deficit;
		if (Deficit <= 0.0 || L.PerTankerDeliveredKg <= 0.0)
		{
			L.ShipAfterTransferKg = ShipArrivalKg;
			return L;
		}
		const double DaysDecay = 1.0 - BoilOffPerDay * TankerCadenceDays;
		const double Capacity = GetShipVariant(EShipVariant::Depot).PropellantCapacity;
		if (bUseDepot)
		{
			L.DepotInOrbitKg = PropellantInOrbit(EShipVariant::Depot, DepotOrbitAltM, 0.0);
			double Depot = L.DepotInOrbitKg;
			const double DepotTarget = Deficit / (1.0 - TransferLoss);
			while (Depot < DepotTarget && L.TankerFlights < MaxTankers)
			{
				const double Boil = Depot * (1.0 - DaysDecay);
				L.BoilOffKg += Boil;
				Depot -= Boil;
				const double In = L.PerTankerDeliveredKg * (1.0 - TransferLoss);
				L.TransferLossKg += L.PerTankerDeliveredKg - In;
				Depot = std::min(Capacity, Depot + In);
				++L.TankerFlights;
				if (Depot >= Capacity) { break; }
			}
			const double Out = std::min(Depot, DepotTarget);
			L.DeliveredToShipKg = Out * (1.0 - TransferLoss);
			L.TransferLossKg += Out - L.DeliveredToShipKg;
		}
		else
		{
			// Tankers dock with the mission ship itself, which waits in orbit.
			double Ship = ShipArrivalKg;
			const double ShipCap = Capacity;
			while (Ship < NeededInShipKg && L.TankerFlights < MaxTankers)
			{
				const double Boil = Ship * (1.0 - DaysDecay);
				L.BoilOffKg += Boil;
				Ship -= Boil;
				const double In = L.PerTankerDeliveredKg * (1.0 - TransferLoss);
				L.TransferLossKg += L.PerTankerDeliveredKg - In;
				Ship = std::min(ShipCap, Ship + In);
				++L.TankerFlights;
				if (Ship >= ShipCap) { break; }
			}
			L.DeliveredToShipKg = std::max(0.0, Ship - ShipArrivalKg);
		}
		L.ShipAfterTransferKg = ShipArrivalKg + L.DeliveredToShipKg;
		return L;
	}

	// ------------------------------------------------------------------ Transfer stepping
	// game assumption: 500 kg/s pressure-fed flow once the tanks are settled (about 50 min for 1,500 t);
	// 10 s of settling thrust first. The pressure-difference method is described on
	// https://en.wikipedia.org/wiki/Starship_Propellant_Transfer_Demonstration ; the rate is not published.
	static constexpr double FlowRate = 500.0;
	static constexpr double SettlingS = 10.0;
	double TransferFlowRate() { return FlowRate; }

	FTransferState StepTransfer(const FTransferState& S, double TargetKg, double Dt)
	{
		FTransferState N = S;
		N.TimeS += Dt;
		if (N.bComplete) { return N; }
		if (!N.bSettled)
		{
			N.bSettled = N.TimeS >= SettlingS;
			return N;
		}
		const double Goal = std::min(TargetKg, N.ReceiverCapacityKg);
		const double Want = std::max(0.0, Goal - N.ReceiverKg);
		const double Moved = std::min({ FlowRate * Dt, N.DonorKg, Want / (1.0 - TransferLoss) });
		const double Arrived = Moved * (1.0 - TransferLoss);
		N.DonorKg -= Moved;
		N.ReceiverKg += Arrived;
		N.LostKg += Moved - Arrived;
		N.bComplete = N.ReceiverKg >= Goal - 1e-6 || N.DonorKg <= 1e-6;
		return N;
	}

	// ------------------------------------------------------------------ Plan building
	namespace
	{
		// Durations: game assumptions unless noted.
		constexpr double CountdownS = 60.0;
		constexpr double AscentS = 510.0;        // SECO near T+8:30 on recent flight webcasts
		constexpr double BoosterCatchS = 420.0;  // booster caught about T+7 min (Flight 5)
		constexpr double CoastToCircularizeS = 2700.0;
		constexpr double RendezvousS = 6.0 * 3600.0;
		constexpr double InjectionBurnS = 600.0;
		constexpr double DeorbitEntryS = 3600.0;
		constexpr double TerminalS = 60.0;
		constexpr double DeorbitDeltaV = 100.0;  // m/s, LEO deorbit burn
		// Moon: near-rectilinear halo orbit (NRHO) is the Artemis staging orbit:
		// https://en.wikipedia.org/wiki/Near-rectilinear_halo_orbit
		// NRHO insertion 450 m/s, NRHO <-> low lunar orbit 730 m/s each way, landing gravity losses 250 m/s:
		// game assumptions in the range of published Artemis mission studies.
		constexpr double NrhoInsertDeltaV = 450.0;
		constexpr double NrhoToLloDeltaV = 730.0;
		constexpr double LunarGravityLoss = 250.0;
		constexpr double LloAltitudeM = 100.0e3;
		constexpr double CrewSurfaceStayS = 6.5 * 86400.0; // game assumption, Artemis III-style stay
		// Mars: entry and aerobraking take the arrival speed; the final propulsive landing costs 700 m/s.
		constexpr double MarsLandingDeltaV = 700.0;
		// Sun-Earth L2 injection from LEO: about 3.2 km/s (game assumption; JWST flew a direct transfer).
		constexpr double L2InjectionDeltaV = 3200.0;
		constexpr double L2CruiseS = 30.0 * 86400.0;

		struct FBurn { EMissionPhase Phase; std::string Label; double DeltaV; double Isp; double PayloadOnBoard; double DurationS; };

		FPhasePlan Phase(EMissionPhase P, const std::string& Label, double DurationS, int Units = 0)
		{
			FPhasePlan Out;
			Out.Phase = P;
			Out.Label = Label;
			Out.DurationS = DurationS;
			Out.Units = Units;
			return Out;
		}

		std::string Fmt(const char* Format, double A, double B = 0.0)
		{
			char Buf[160];
			std::snprintf(Buf, sizeof(Buf), Format, A, B);
			return Buf;
		}
	}

	FMissionPlan BuildMissionPlan(const FMissionSpec& Spec)
	{
		FMissionPlan Plan;
		Plan.Spec = &Spec;
		const FShipVariantConstants& V = GetShipVariant(Spec.Variant);
		const FOrbitalBody& Earth = GetOrbitalBody(EBody::Earth);
		const double AltM = Spec.OrbitAltitudeKm * 1000.0;
		const double RPark = Earth.Radius + AltM;

		// Launch: shared by every mission.
		Plan.Phases.push_back(Phase(EMissionPhase::Prelaunch, "Propellant load and countdown", CountdownS));
		FPhasePlan Ascent = Phase(EMissionPhase::Ascent, Fmt("Liftoff, hot staging, ship to %.0f km", Spec.OrbitAltitudeKm), AscentS);
		Ascent.DeltaV = ShipAscentDeltaV(AltM);
		Ascent.PropellantKg = V.PropellantCapacity - PropellantInOrbit(Spec.Variant, AltM, Spec.PayloadMassKg);
		Plan.Phases.push_back(Ascent);
		// The booster flies back in parallel with the ship's ascent: shown, but adds no mission time.
		FPhasePlan Booster = Phase(EMissionPhase::BoosterReturn, "Super Heavy boostback and tower catch (in parallel)", 0.0);
		(void)BoosterCatchS;
		Plan.Phases.push_back(Booster);
		Plan.Phases.push_back(Phase(EMissionPhase::OrbitInsertion, "Coast and circularise", CoastToCircularizeS));

		if (Spec.PayloadMassKg > MaxPayloadToOrbit(Spec.Variant, AltM) + 1.0 && V.bReturnsToEarth)
		{
			Plan.bFeasible = false;
			Plan.Problems.push_back(Fmt("payload %.0f t is over the %.0f t this ship can lift and still come home",
				Spec.PayloadMassKg / 1000.0, MaxPayloadToOrbit(Spec.Variant, AltM) / 1000.0));
		}
		const double ShipInOrbit = PropellantInOrbit(Spec.Variant, AltM, Spec.PayloadMassKg);
		Plan.Propellant.ShipInOrbitKg = ShipInOrbit;

		// In-space burns after orbit insertion, with the payload on board at each.
		std::vector<FBurn> Burns;
		double FinalPayload = Spec.PayloadMassKg;
		bool bRefuel = false;
		bool bDepot = false;
		std::vector<FPhasePlan> Middle;   // phases between orbit and the burns (deploys, transfers)
		switch (Spec.Type)
		{
		case EMissionType::StarlinkDeploy:
		case EMissionType::RideshareDeploy:
		case EMissionType::StationDeploy:
		{
			const int Units = std::max(1, Spec.PayloadUnits);
			const double DeployS = Spec.DeployIntervalS > 0.0 ? Spec.DeployIntervalS * Units : 1800.0;
			Middle.push_back(Phase(EMissionPhase::PayloadDeploy,
				Spec.Type == EMissionType::StationDeploy ? std::string("Open the bay and release the station")
				                                         : Fmt("Deploy %.0f payloads, one every %.0f s", Units, Spec.DeployIntervalS),
				DeployS, Units));
			FinalPayload = 0.0;
			Burns.push_back({ EMissionPhase::DeorbitAndEntry, "Deorbit burn, entry and belly-flop", DeorbitDeltaV, InSpaceIsp, 0.0, DeorbitEntryS });
			break;
		}
		case EMissionType::ObservatoryDeploy:
			bRefuel = true;
			Burns.push_back({ EMissionPhase::TransferInjection, "Sun-Earth L2 injection burn", L2InjectionDeltaV, InSpaceIsp, Spec.PayloadMassKg, InjectionBurnS });
			Burns.push_back({ EMissionPhase::Cruise, "Release the observatory; it cruises to L2 on its own", 0.0, InSpaceIsp, 0.0, L2CruiseS });
			FinalPayload = 0.0;
			break;
		case EMissionType::TankerToDepot:
		{
			Middle.push_back(Phase(EMissionPhase::Rendezvous, "Rendezvous and dock with the depot", RendezvousS));
			const double Spare = std::max(0.0, ShipInOrbit - V.EarthReturnReserve);
			FPhasePlan Xfer = Phase(EMissionPhase::PropellantTransfer, Fmt("Transfer %.0f t to the depot", Spare / 1000.0), SettlingS + Spare / FlowRate);
			Xfer.PropellantKg = Spare;
			Middle.push_back(Xfer);
			Plan.Propellant.PerTankerDeliveredKg = Spare * (1.0 - TransferLoss);
			Plan.Propellant.TransferLossKg = Spare * TransferLoss;
			Plan.Propellant.TankerFlights = 1;
			Burns.push_back({ EMissionPhase::DeorbitAndEntry, "Undock, deorbit, entry and belly-flop", DeorbitDeltaV, InSpaceIsp, 0.0, DeorbitEntryS });
			FinalPayload = 0.0;
			break;
		}
		case EMissionType::DepotToHlsTransfer:
		case EMissionType::LunarCrewLanding:
		case EMissionType::LunarCargoLanding:
		{
			bRefuel = true;
			bDepot = true;
			const FOrbitalBody& Moon = GetOrbitalBody(EBody::Moon);
			const double Tli = HohmannDeltaV1(Earth.Mu, RPark, Moon.SemiMajorAU);
			const double Descent = NrhoToLloDeltaV + CircularVelocity(Moon.Mu, Moon.Radius + LloAltitudeM) + LunarGravityLoss;
			const double AscentToNrho = CircularVelocity(Moon.Mu, Moon.Radius + LloAltitudeM) + LunarGravityLoss + NrhoToLloDeltaV;
			const bool bCargo = Spec.Type == EMissionType::LunarCargoLanding;
			if (Spec.Type == EMissionType::DepotToHlsTransfer)
			{
				// Fill HLS for the whole crewed Moon mission, then stop: it waits in orbit for its crew.
				FMissionSpec Crew = *FindMission("moon_crew");
				const FMissionPlan Full = BuildMissionPlan(Crew);
				Plan.Propellant = Full.Propellant;
				Plan.Phases.push_back(Phase(EMissionPhase::TankerFlights,
					Fmt("%.0f tanker flights fill the depot (one every %.0f days)", Full.Propellant.TankerFlights, TankerCadenceDays),
					Full.Propellant.TankerFlights * TankerCadenceDays * 86400.0, Full.Propellant.TankerFlights));
				Plan.Phases.back().PropellantKg = Full.Propellant.TankerFlights * Full.Propellant.PerTankerDeliveredKg;
				Plan.Phases.push_back(Phase(EMissionPhase::Rendezvous, "HLS docks with the depot", RendezvousS));
				FPhasePlan Xfer = Phase(EMissionPhase::PropellantTransfer, Fmt("Depot transfers %.0f t to HLS", Full.Propellant.DeliveredToShipKg / 1000.0),
					SettlingS + Full.Propellant.DeliveredToShipKg / ((1.0 - TransferLoss) * FlowRate));
				Xfer.PropellantKg = Full.Propellant.DeliveredToShipKg;
				Plan.Phases.push_back(Xfer);
				Plan.Phases.push_back(Phase(EMissionPhase::TerminalLanding, "HLS ready for the Moon; fly the depot launch's booster catch", TerminalS));
				Plan.Phases.push_back(Phase(EMissionPhase::Complete, "HLS fuelled in Earth orbit", 0.0));
				Plan.bFeasible = Full.bFeasible;
				Plan.Problems = Full.Problems;
				for (const FPhasePlan& P : Plan.Phases) { Plan.TotalDurationS += P.DurationS; }
				Plan.ShipDeltaVCapacity = Full.ShipDeltaVCapacity;
				Plan.TotalShipDeltaV = Full.TotalShipDeltaV;
				return Plan;
			}
			Burns.push_back({ EMissionPhase::TransferInjection, "Trans-lunar injection", Tli, InSpaceIsp, Spec.PayloadMassKg, InjectionBurnS });
			Burns.push_back({ EMissionPhase::Cruise, "Coast to the Moon", 0.0, InSpaceIsp, Spec.PayloadMassKg, HohmannTransferTime(Earth.Mu, RPark, Moon.SemiMajorAU) });
			Burns.push_back({ EMissionPhase::OrbitCapture, bCargo ? "Capture into lunar orbit" : "Capture into NRHO and meet Orion",
				NrhoInsertDeltaV, InSpaceIsp, Spec.PayloadMassKg, bCargo ? 3600.0 : 2.0 * 86400.0 });
			Burns.push_back({ EMissionPhase::Descent, "Descent from NRHO to low lunar orbit and powered descent", Descent - 0.0, LandingIsp, Spec.PayloadMassKg, 3.0 * 3600.0 });
			Burns.push_back({ EMissionPhase::TerminalLanding, "Final approach and touchdown (you fly)", 0.0, LandingIsp, Spec.PayloadMassKg, TerminalS });
			if (bCargo)
			{
				FinalPayload = 0.0; // unloaded on the surface; the ship stays
			}
			else
			{
				Burns.push_back({ EMissionPhase::SurfaceStay, "Surface stay", 0.0, LandingIsp, Spec.PayloadMassKg, CrewSurfaceStayS });
				Burns.push_back({ EMissionPhase::LunarAscent, "Ascent and return to NRHO; crew transfer to Orion", AscentToNrho, LandingIsp, Spec.PayloadMassKg, 3.0 * 3600.0 });
			}
			break;
		}
		case EMissionType::MarsCrewLanding:
		{
			bRefuel = true;
			const FOrbitalBody& Mars = GetOrbitalBody(EBody::Mars);
			const double VInf = HohmannDeltaV1(SunMu(), Earth.SemiMajorAU, Mars.SemiMajorAU);
			const double Tmi = DepartureDeltaV(Earth.Mu, RPark, VInf);
			Burns.push_back({ EMissionPhase::TransferInjection, "Trans-Mars injection", Tmi, InSpaceIsp, Spec.PayloadMassKg, InjectionBurnS });
			Burns.push_back({ EMissionPhase::Cruise, "Hohmann cruise to Mars", 0.0, InSpaceIsp, Spec.PayloadMassKg, HohmannTransferTime(SunMu(), Earth.SemiMajorAU, Mars.SemiMajorAU) });
			Burns.push_back({ EMissionPhase::OrbitCapture, "Mars entry: heat shield takes the arrival speed", 0.0, InSpaceIsp, Spec.PayloadMassKg, 600.0 });
			Burns.push_back({ EMissionPhase::Descent, "Belly-flop and landing burn", MarsLandingDeltaV, LandingIsp, Spec.PayloadMassKg, 300.0 });
			Burns.push_back({ EMissionPhase::TerminalLanding, "Final approach and touchdown at Jezero (you fly)", 0.0, LandingIsp, Spec.PayloadMassKg, TerminalS });
			break;
		}
		}

		// Propellant needed after orbit insertion: work backwards from the end of the mission.
		const double EndMass = V.DryMass + FinalPayload + V.EarthReturnReserve;
		std::vector<double> BurnProp(Burns.size(), 0.0);
		double PropAfter = 0.0; // propellant still needed by later burns (beyond the reserve)
		for (size_t I = Burns.size(); I-- > 0;)
		{
			const FBurn& B = Burns[I];
			const double MassAfter = V.DryMass + V.EarthReturnReserve + B.PayloadOnBoard + PropAfter;
			BurnProp[I] = B.DeltaV > 0.0 ? PropellantForDeltaV(B.Isp, MassAfter, B.DeltaV) : 0.0;
			PropAfter += BurnProp[I];
			Plan.TotalShipDeltaV += B.DeltaV;
		}
		(void)EndMass;
		const double NeededInShip = PropAfter + V.EarthReturnReserve;
		Plan.ShipDeltaVCapacity = RocketDeltaV(InSpaceIsp, V.DryMass + Spec.PayloadMassKg + V.PropellantCapacity, V.DryMass + Spec.PayloadMassKg);

		if (NeededInShip > V.PropellantCapacity + 1.0)
		{
			Plan.bFeasible = false;
			Plan.Problems.push_back(Fmt("needs %.0f t of propellant after reaching orbit; the tanks hold %.0f t",
				NeededInShip / 1000.0, V.PropellantCapacity / 1000.0));
		}

		for (const FPhasePlan& P : Middle) { Plan.Phases.push_back(P); }
		if (bRefuel && NeededInShip > ShipInOrbit)
		{
			const FPropellantLedger L = PlanTankerCampaign(std::min(NeededInShip, V.PropellantCapacity), ShipInOrbit, bDepot);
			Plan.Propellant = L;
			Plan.Phases.push_back(Phase(EMissionPhase::TankerFlights,
				bDepot ? Fmt("%.0f tanker flights fill the depot (one every %.0f days)", L.TankerFlights, TankerCadenceDays)
				       : Fmt("%.0f tanker flights top up the ship (one every %.0f days)", L.TankerFlights, TankerCadenceDays),
				L.TankerFlights * TankerCadenceDays * 86400.0, L.TankerFlights));
			Plan.Phases.back().PropellantKg = L.TankerFlights * L.PerTankerDeliveredKg;
			if (bDepot)
			{
				Plan.Phases.push_back(Phase(EMissionPhase::Rendezvous, "Dock with the depot", RendezvousS));
				FPhasePlan Xfer = Phase(EMissionPhase::PropellantTransfer, Fmt("Depot transfers %.0f t", L.DeliveredToShipKg / 1000.0),
					SettlingS + L.DeliveredToShipKg / ((1.0 - TransferLoss) * FlowRate));
				Xfer.PropellantKg = L.DeliveredToShipKg;
				Plan.Phases.push_back(Xfer);
			}
			if (L.TankerFlights >= MaxTankers || L.ShipAfterTransferKg + 1.0 < std::min(NeededInShip, V.PropellantCapacity))
			{
				Plan.bFeasible = false;
				Plan.Problems.push_back("the tanker campaign cannot fill the ship");
			}
		}

		for (size_t I = 0; I < Burns.size(); ++I)
		{
			FPhasePlan P = Phase(Burns[I].Phase, Burns[I].Label, Burns[I].DurationS);
			P.DeltaV = Burns[I].DeltaV;
			P.PropellantKg = BurnProp[I];
			Plan.Phases.push_back(P);
		}
		const bool bHasTerminal = std::any_of(Plan.Phases.begin(), Plan.Phases.end(),
			[](const FPhasePlan& P) { return P.Phase == EMissionPhase::TerminalLanding; });
		if (!bHasTerminal)
		{
			Plan.Phases.push_back(Phase(EMissionPhase::TerminalLanding,
				V.bReturnsToEarth ? "Ship landing or tower catch at the pad (you fly)" : "Ship stays in space; fly the booster catch",
				TerminalS));
		}
		Plan.Phases.push_back(Phase(EMissionPhase::Complete, "Mission complete", 0.0));
		for (const FPhasePlan& P : Plan.Phases) { Plan.TotalDurationS += P.DurationS; }
		return Plan;
	}

	// ------------------------------------------------------------------ Session
	static constexpr double RealPerPhase = 3.0; // game assumption: seconds on screen per phase

	FMissionSession::FMissionSession(const FMissionPlan& InPlan) : Plan(InPlan) {}

	double FMissionSession::RealSecondsPerPhase() { return RealPerPhase; }

	bool FMissionSession::IsAtTerminal() const
	{
		const FPhasePlan* P = GetPhase();
		return P && (P->Phase == EMissionPhase::TerminalLanding || P->Phase == EMissionPhase::Complete);
	}

	const FPhasePlan* FMissionSession::GetPhase() const
	{
		if (PhaseIndex < 0 || PhaseIndex >= static_cast<int>(Plan.Phases.size())) { return nullptr; }
		return &Plan.Phases[static_cast<size_t>(PhaseIndex)];
	}

	bool FMissionSession::Advance(double RealDt)
	{
		if (!Plan.bFeasible || IsAtTerminal()) { return false; }
		PhaseReal += RealDt;
		while (PhaseReal >= RealPerPhase && !IsAtTerminal())
		{
			PhaseReal -= RealPerPhase;
			++PhaseIndex;
		}
		if (IsAtTerminal()) { PhaseReal = 0.0; }
		return !IsAtTerminal();
	}

	void FMissionSession::SkipToTerminal()
	{
		if (!Plan.bFeasible) { return; }
		while (!IsAtTerminal() && PhaseIndex + 1 < static_cast<int>(Plan.Phases.size())) { ++PhaseIndex; }
		PhaseReal = 0.0;
	}

	double FMissionSession::GetPhaseProgress() const { return Clamp(PhaseReal / RealPerPhase, 0.0, 1.0); }

	double FMissionSession::GetMissionTime() const
	{
		double T = 0.0;
		for (int I = 0; I < PhaseIndex && I < static_cast<int>(Plan.Phases.size()); ++I) { T += Plan.Phases[static_cast<size_t>(I)].DurationS; }
		if (const FPhasePlan* P = GetPhase()) { T += P->DurationS * GetPhaseProgress(); }
		return T;
	}

	int FMissionSession::GetUnitsDone() const
	{
		double U = 0.0;
		for (int I = 0; I < PhaseIndex && I < static_cast<int>(Plan.Phases.size()); ++I) { U += Plan.Phases[static_cast<size_t>(I)].Units; }
		if (const FPhasePlan* P = GetPhase()) { U += std::floor(P->Units * GetPhaseProgress()); }
		return static_cast<int>(U);
	}

	std::string FormatMissionClock(double Seconds)
	{
		const long long S = static_cast<long long>(std::max(0.0, Seconds));
		const long long Days = S / 86400;
		char Buf[48];
		if (Days > 0)
		{
			std::snprintf(Buf, sizeof(Buf), "T+%lldd %02lld:%02lld:%02lld", Days, (S % 86400) / 3600, (S % 3600) / 60, S % 60);
		}
		else
		{
			std::snprintf(Buf, sizeof(Buf), "T+%02lld:%02lld:%02lld", S / 3600, (S % 3600) / 60, S % 60);
		}
		return Buf;
	}

	std::string FMissionSession::StatusLine() const
	{
		if (!Plan.bFeasible)
		{
			return std::string("MISSION NOT POSSIBLE: ") + (Plan.Problems.empty() ? std::string("?") : Plan.Problems.front());
		}
		const FPhasePlan* P = GetPhase();
		std::string Line = FormatMissionClock(GetMissionTime()) + "  " + (P ? P->Label : std::string("-"));
		if (P && P->DeltaV > 0.0)
		{
			char Buf[64];
			std::snprintf(Buf, sizeof(Buf), "  (dv %.0f m/s, %.0f t)", P->DeltaV, P->PropellantKg / 1000.0);
			Line += Buf;
		}
		return Line;
	}

	// ------------------------------------------------------------------ Hand-over to FlightCore
	FScenario MakeTerminalScenario(const FMissionSpec& Spec, EVehicle Requested, double PadX, double PadZ,
		bool bPadHasTower, bool bPadShipCatch)
	{
		const bool bShipStaysInSpace = !GetShipVariant(Spec.Variant).bReturnsToEarth && Spec.Destination == EBody::Earth;
		if (Requested == EVehicle::Booster || bShipStaysInSpace)
		{
			return MakeScenario(EVehicle::Booster, EBody::Earth, PadX, PadZ, bPadHasTower, bPadShipCatch);
		}
		if (Spec.Destination != EBody::Earth)
		{
			return MakeScenario(EVehicle::Ship, Spec.Destination, 0.0, 0.0, false, false);
		}
		return MakeScenario(EVehicle::Ship, EBody::Earth, PadX, PadZ, bPadHasTower, bPadShipCatch);
	}
}
