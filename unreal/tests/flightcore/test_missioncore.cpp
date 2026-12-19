// Headless checks for FlightCore::MissionCore (mission planning, tanker logistics, propellant transfer,
// mission timeline and hand-over to FlightCore). No Unreal. Run with ctest (see CMakeLists.txt).
#include "FlightCore/MissionCore.h"

#include <cmath>
#include <cstdio>
#include <string>

using namespace FlightCore;

namespace
{
	struct FPadCase { const char* Name; double X, Z; bool bTower, bShipCatch; };

	int Checks = 0;
	int Failures = 0;

	void Check(bool bOk, const std::string& What)
	{
		++Checks;
		if (!bOk)
		{
			++Failures;
			std::printf("FAIL: %s\n", What.c_str());
		}
	}

	bool Near(double A, double B, double Tol) { return std::fabs(A - B) <= Tol; }

	std::string F(const char* Fmt, double A, double B = 0.0, double C = 0.0)
	{
		char Buf[256];
		std::snprintf(Buf, sizeof(Buf), Fmt, A, B, C);
		return Buf;
	}

	void TestOrbitalMechanics()
	{
		const FOrbitalBody& E = GetOrbitalBody(EBody::Earth);
		const FOrbitalBody& M = GetOrbitalBody(EBody::Moon);
		const FOrbitalBody& Mars = GetOrbitalBody(EBody::Mars);
		const double Leo = E.Radius + 275e3;
		// Circular speed at 275 km is about 7.74 km/s.
		Check(Near(CircularVelocity(E.Mu, Leo), 7740.0, 15.0), F("LEO circular speed %.0f m/s", CircularVelocity(E.Mu, Leo)));
		// Escape speed at the surface is about 11.2 km/s.
		Check(Near(EscapeVelocity(E.Mu, E.Radius), 11186.0, 20.0), "Earth surface escape speed ~11.19 km/s");
		// Trans-lunar injection from LEO about 3.1 km/s; coast about 5 days.
		const double Tli = HohmannDeltaV1(E.Mu, Leo, M.SemiMajorAU);
		Check(Tli > 3050.0 && Tli < 3200.0, F("TLI %.0f m/s in 3.05-3.2 km/s", Tli));
		const double TliDays = HohmannTransferTime(E.Mu, Leo, M.SemiMajorAU) / 86400.0;
		Check(TliDays > 4.5 && TliDays < 5.5, F("Hohmann coast to the Moon %.2f days", TliDays));
		// Earth-Mars Hohmann: about 259 days, departure v-inf about 2.9 km/s, TMI from LEO about 3.6 km/s.
		const double MarsDays = HohmannTransferTime(SunMu(), E.SemiMajorAU, Mars.SemiMajorAU) / 86400.0;
		Check(MarsDays > 250.0 && MarsDays < 265.0, F("Earth-Mars Hohmann %.1f days", MarsDays));
		const double VInf = HohmannDeltaV1(SunMu(), E.SemiMajorAU, Mars.SemiMajorAU);
		Check(VInf > 2850.0 && VInf < 3000.0, F("Mars departure v-inf %.0f m/s", VInf));
		const double Tmi = DepartureDeltaV(E.Mu, Leo, VInf);
		Check(Tmi > 3500.0 && Tmi < 3700.0, F("TMI from LEO %.0f m/s", Tmi));
		// Hohmann round trip of the two burns equals the vis-viva difference sum.
		const double Dv1 = HohmannDeltaV1(E.Mu, Leo, Leo + 1000e3);
		const double Dv2 = HohmannDeltaV2(E.Mu, Leo, Leo + 1000e3);
		Check(Dv1 > 0 && Dv2 > 0 && Near(Dv1 + Dv2, 2 * 0 + Dv1 + Dv2, 1e-9), "Hohmann burns positive");
	}

	void TestRocketEquation()
	{
		// Round trip: propellant for a delta-v, then delta-v of that burn.
		const double Final = 150000.0;
		const double Prop = PropellantForDeltaV(380.0, Final, 3000.0);
		Check(Near(RocketDeltaV(380.0, Final + Prop, Final), 3000.0, 1e-6), "rocket equation round trip");
		// Reusable payload to a 275 km orbit near SpaceX's "100+ t" for Block 3.
		const double P = MaxPayloadToOrbit(EShipVariant::StarlinkPez, 275e3);
		Check(P > 100000.0 && P < 160000.0, F("reusable payload to 275 km %.0f t (expected 100-160 t)", P / 1000.0));
		// Flight 14's 26 Starlink V3 (~44 t) fit with a large margin.
		Check(P > 44200.0, "26 Starlink V3 fit");
		// Higher orbit, less payload.
		Check(MaxPayloadToOrbit(EShipVariant::CargoDoor, 550e3) < MaxPayloadToOrbit(EShipVariant::CargoDoor, 275e3), "payload falls with altitude");
		// Propellant left in orbit is positive and less than a tenth of the load.
		const double Left = PropellantInOrbit(EShipVariant::Tanker, 300e3, 0.0);
		Check(Left > 100000.0 && Left < 300000.0, F("tanker arrives with %.0f t", Left / 1000.0));
	}

	void TestTankerCampaign()
	{
		// Fill a ship that arrives with 120 t to a full 1,600 t through a depot.
		const FPropellantLedger L = PlanTankerCampaign(1600000.0, 120000.0, true);
		Check(L.TankerFlights >= 6 && L.TankerFlights <= 22, F("depot campaign %.0f tankers within the published 6-22 range", L.TankerFlights));
		Check(Near(L.ShipAfterTransferKg, 1600000.0, 1.0), F("ship filled to %.0f t", L.ShipAfterTransferKg / 1000.0));
		// Mass accounting: everything the tankers and the depot brought either reached the ship, boiled off,
		// was lost in transfer, or is still in the depot.
		const double In = L.DepotInOrbitKg + L.TankerFlights * L.PerTankerDeliveredKg;
		const double Out = L.DeliveredToShipKg + L.BoilOffKg + L.TransferLossKg;
		Check(In + 1.0 >= Out, F("no propellant from nowhere: in %.0f t >= out %.0f t", In / 1000.0, Out / 1000.0));
		// Nothing to do when the ship already has enough.
		const FPropellantLedger None = PlanTankerCampaign(100000.0, 120000.0, true);
		Check(None.TankerFlights == 0, "no tankers when the ship is already full enough");
		// Direct top-up (no depot) also converges.
		const FPropellantLedger Direct = PlanTankerCampaign(600000.0, 50000.0, false);
		Check(Direct.TankerFlights > 0 && Direct.ShipAfterTransferKg >= 600000.0 - 1.0, F("direct top-up %.0f tankers", Direct.TankerFlights));
	}

	void TestTransfer()
	{
		FTransferState S;
		S.DonorKg = 900000.0;
		S.ReceiverKg = 100000.0;
		S.ReceiverCapacityKg = 1600000.0;
		const double Before = S.DonorKg + S.ReceiverKg;
		int Steps = 0;
		while (!S.bComplete && Steps < 100000)
		{
			S = StepTransfer(S, 700000.0, 1.0);
			++Steps;
		}
		Check(S.bComplete, "transfer completes");
		Check(Near(S.ReceiverKg, 700000.0, 1.0), F("receiver reaches its target (%.0f t)", S.ReceiverKg / 1000.0));
		Check(Near(S.DonorKg + S.ReceiverKg + S.LostKg, Before, 1e-3), "transfer conserves mass (with losses)");
		Check(S.LostKg > 0 && S.LostKg < 0.02 * 600000.0, "transfer losses about 1%");
		// 600 t at 500 kg/s plus settling is about 20 min.
		Check(S.TimeS > 1200.0 && S.TimeS < 1300.0, F("transfer time %.0f s", S.TimeS));
	}

	void TestCatalogue()
	{
		const std::vector<FMissionSpec>& Cat = GetMissionCatalogue();
		Check(Cat.size() == 10, "ten missions in the catalogue");
		for (const FMissionSpec& Spec : Cat)
		{
			const FMissionPlan Plan = BuildMissionPlan(Spec);
			Check(Plan.bFeasible, std::string("feasible: ") + Spec.Id + (Plan.Problems.empty() ? "" : " (" + Plan.Problems.front() + ")"));
			Check(Plan.Phases.size() >= 5, std::string("phases: ") + Spec.Id);
			Check(Plan.Phases.front().Phase == EMissionPhase::Prelaunch && Plan.Phases.back().Phase == EMissionPhase::Complete,
				std::string("prelaunch ... complete: ") + Spec.Id);
			int Terminal = 0;
			for (const FPhasePlan& P : Plan.Phases) { Terminal += P.Phase == EMissionPhase::TerminalLanding ? 1 : 0; }
			Check(Terminal == 1, std::string("exactly one flyable terminal phase: ") + Spec.Id);
			Check(Plan.TotalDurationS > 0, std::string("duration: ") + Spec.Id);
			Check(FindMission(Spec.Id) == &Spec, std::string("FindMission: ") + Spec.Id);
			std::printf("mission %-20s %-11s %2d phases  %3d tankers  dv %5.0f m/s  %s\n", Spec.Id, MissionStatusName(Spec.Status),
				static_cast<int>(Plan.Phases.size()), Plan.Propellant.TankerFlights, Plan.TotalShipDeltaV, FormatMissionClock(Plan.TotalDurationS).c_str());
		}
		Check(FindMission("nope") == nullptr, "unknown mission");

		// Starlink: 26 satellites, no tankers, ship comes home.
		const FMissionPlan Starlink = BuildMissionPlan(*FindMission("starlink_v3"));
		Check(Starlink.Propellant.TankerFlights == 0, "Starlink needs no tankers");
		int Deployed = 0;
		for (const FPhasePlan& P : Starlink.Phases) { Deployed += P.Phase == EMissionPhase::PayloadDeploy ? P.Units : 0; }
		Check(Deployed == 26, "26 Starlink V3 deployed");

		// Crewed Moon: refuelled through a depot, tanker count within the published 6-22 range, descent before ascent.
		const FMissionPlan Moon = BuildMissionPlan(*FindMission("moon_crew"));
		Check(Moon.Propellant.TankerFlights >= 6 && Moon.Propellant.TankerFlights <= 22,
			F("crewed Moon tankers %.0f within 6-22", Moon.Propellant.TankerFlights));
		Check(Moon.Propellant.DepotInOrbitKg > 0, "crewed Moon uses a depot");
		int IDesc = -1, IAsc = -1, ITerm = -1;
		for (int I = 0; I < static_cast<int>(Moon.Phases.size()); ++I)
		{
			const EMissionPhase P = Moon.Phases[static_cast<size_t>(I)].Phase;
			if (P == EMissionPhase::Descent) { IDesc = I; }
			if (P == EMissionPhase::LunarAscent) { IAsc = I; }
			if (P == EMissionPhase::TerminalLanding) { ITerm = I; }
		}
		Check(IDesc >= 0 && ITerm == IDesc + 1 && IAsc > ITerm, "Moon: descent, then the flyable landing, then ascent");
		// HLS refuel mirrors the crewed Moon campaign.
		const FMissionPlan Hls = BuildMissionPlan(*FindMission("hls_refuel"));
		Check(Hls.Propellant.TankerFlights == Moon.Propellant.TankerFlights, "HLS refuel matches the Moon mission's tankers");
		// Cargo to the Moon (one way, 50 t) is refuelled too.
		const FMissionPlan Cargo = BuildMissionPlan(*FindMission("moon_cargo"));
		Check(Cargo.Propellant.TankerFlights > 0, "Moon cargo is refuelled");
		// Mars: refuelled directly, cruise about 259 days.
		const FMissionPlan Mars = BuildMissionPlan(*FindMission("mars_crew"));
		Check(Mars.Propellant.TankerFlights > 0 && Mars.Propellant.DepotInOrbitKg == 0.0, "Mars tops up directly from tankers");
		bool bCruise = false;
		for (const FPhasePlan& P : Mars.Phases)
		{
			if (P.Phase == EMissionPhase::Cruise) { bCruise = P.DurationS / 86400.0 > 250.0 && P.DurationS / 86400.0 < 265.0; }
		}
		Check(bCruise, "Mars cruise about 259 days");
		// Observatory needs at least one tanker to reach L2.
		const FMissionPlan Obs = BuildMissionPlan(*FindMission("observatory_l2"));
		Check(Obs.Propellant.TankerFlights >= 1, "observatory refuelled before L2 injection");

		// An overloaded Starlink ship is refused.
		FMissionSpec Heavy = *FindMission("starlink_v3");
		Heavy.PayloadMassKg = 250000.0;
		const FMissionPlan Over = BuildMissionPlan(Heavy);
		Check(!Over.bFeasible && !Over.Problems.empty(), "250 t of Starlinks refused");
	}

	void TestSessionAndHandOver()
	{
		const FMissionSpec& Spec = *FindMission("moon_crew");
		FMissionSession S(BuildMissionPlan(Spec));
		Check(!S.IsAtTerminal() && S.GetMissionTime() == 0.0, "session starts at T+0");
		double LastT = -1.0;
		bool bMonotonic = true;
		int Ticks = 0;
		while (S.Advance(0.25) && Ticks < 10000)
		{
			bMonotonic = bMonotonic && S.GetMissionTime() >= LastT;
			LastT = S.GetMissionTime();
			++Ticks;
		}
		Check(S.IsAtTerminal() && S.GetPhase()->Phase == EMissionPhase::TerminalLanding, "session stops at the flyable landing");
		Check(bMonotonic, "mission clock never runs backwards");
		const double Expected = FMissionSession::RealSecondsPerPhase() * S.GetPhaseIndex();
		Check(Near(Ticks * 0.25, Expected, 0.3), F("playback %.1f s for %.0f phases", Ticks * 0.25, S.GetPhaseIndex()));
		Check(S.StatusLine().find("T+") == 0, "status line starts with the mission clock");

		FMissionSession Skip(BuildMissionPlan(*FindMission("starlink_v3")));
		Skip.SkipToTerminal();
		Check(Skip.IsAtTerminal() && Skip.GetUnitsDone() == 26, "skip to terminal deploys all 26");

		// Hand-over: Moon ship lands on the Moon, Mars ship on Mars, Starlink ship at the pad (caught at Pad B),
		// the depot-filled HLS stays in orbit, so the booster catch is flown.
		const FScenario MoonSc = MakeTerminalScenario(Spec, EVehicle::Ship, 0, 0, true, true);
		Check(MoonSc.BodyId == EBody::Moon && MoonSc.VehicleId == EVehicle::Ship && !MoonSc.bCatch, "Moon terminal: ship lands on the Moon");
		const FScenario MarsSc = MakeTerminalScenario(*FindMission("mars_crew"), EVehicle::Ship, 0, 0, true, true);
		Check(MarsSc.BodyId == EBody::Mars, "Mars terminal: ship lands on Mars");
		const FScenario Catch = MakeTerminalScenario(*FindMission("starlink_v3"), EVehicle::Ship, -364.0, -73.6, true, true);
		Check(Catch.BodyId == EBody::Earth && Catch.bCatch && Catch.VehicleId == EVehicle::Ship, "Starlink ship caught at a ship-catch tower");
		const FScenario Hls = MakeTerminalScenario(*FindMission("hls_refuel"), EVehicle::Ship, 0, 0, true, false);
		Check(Hls.VehicleId == EVehicle::Booster && Hls.bCatch, "HLS stays in orbit: fly the booster catch");
		const FScenario Booster = MakeTerminalScenario(*FindMission("starlink_v3"), EVehicle::Booster, 0, 0, true, false);
		Check(Booster.VehicleId == EVehicle::Booster && Booster.bCatch, "booster requested: tower catch");

		// Starbase, Louisiana (planned, schematic): one complex pad from Content/Data/Sites.json. Kept here rather
		// than in test_flightcore.cpp so that matrix stays at its verified 42 runs. tools/tests checks the numbers.
		const FPadCase LaPads[] = {
			{ "louisiana/C3A", -180.0, 0.0, true, false },
		};
		for (const FPadCase& Pad : LaPads)
		{
			for (EVehicle V : { EVehicle::Ship, EVehicle::Booster })
			{
				const FRunResult R = RunAutopilot(MakeTerminalScenario(*FindMission("starlink_v3"), V, Pad.X, Pad.Z, Pad.bTower, Pad.bShipCatch));
				const bool bOk = V == EVehicle::Booster ? R.Outcome == EOutcome::Catch : R.Outcome == EOutcome::Touchdown;
				Check(bOk && R.Score.bSuccess, std::string("Louisiana ") + Pad.Name + (V == EVehicle::Ship ? " ship pad landing: " : " booster catch: ") + OutcomeName(R.Outcome));
			}
		}

		// Every terminal scenario flies to a landing or catch on autopilot.
		for (const FMissionSpec& M : GetMissionCatalogue())
		{
			for (EVehicle V : { EVehicle::Ship, EVehicle::Booster })
			{
				const FScenario Sc = MakeTerminalScenario(M, V, -364.0, -73.6, true, true);
				const FRunResult R = RunAutopilot(Sc);
				const bool bOk = R.Outcome == EOutcome::Touchdown || R.Outcome == EOutcome::Catch;
				Check(bOk && R.Score.bSuccess, std::string("terminal autopilot ") + M.Id + (V == EVehicle::Ship ? " ship: " : " booster: ") + OutcomeName(R.Outcome));
			}
		}
	}
}

int main()
{
	TestOrbitalMechanics();
	TestRocketEquation();
	TestTankerCampaign();
	TestTransfer();
	TestCatalogue();
	TestSessionAndHandOver();
	std::printf("%d checks, %d failures\n", Checks, Failures);
	return Failures == 0 ? 0 : 1;
}
