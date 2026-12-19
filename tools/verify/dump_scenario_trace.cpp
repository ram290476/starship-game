// Standalone C++17 FlightCore dumper for the render scenarios (Content/Data/RenderScenarios.json).
// Flies one scenario on autopilot, exactly as AStarshipPawn does in the game, and writes a 30 Hz JSONL
// trace (one object per line) that tools/verify/render_scenario_previews.py turns into previz frames.
//
// Usage:
//   dump_scenario_trace --flight full|terminal|descent --vehicle ship|booster --body earth|moon|mars
//                       [--mission <id>] [--tower 0|1] [--shipcatch 0|1] [--max <s>] [--hz <n>]
// Coordinates: FlightCore metres, pad at the origin (x east, y up, z south); "base" is the engine end and
// "nose" the nose tip.
#include "FlightCore/FlightCore.h"
#include "FlightCore/MissionCore.h"

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>

using namespace FlightCore;

namespace
{
	const char* Arg(int Argc, char** Argv, const char* Name, const char* Default)
	{
		for (int I = 1; I + 1 < Argc; ++I)
		{
			if (std::strcmp(Argv[I], Name) == 0) { return Argv[I + 1]; }
		}
		return Default;
	}

	EBody ParseBody(const std::string& S)
	{
		if (S == "moon") { return EBody::Moon; }
		if (S == "mars") { return EBody::Mars; }
		return EBody::Earth;
	}
}

int main(int Argc, char** Argv)
{
	const std::string Flight = Arg(Argc, Argv, "--flight", "descent");
	const std::string VehicleS = Arg(Argc, Argv, "--vehicle", "booster");
	const std::string BodyS = Arg(Argc, Argv, "--body", "earth");
	const std::string Mission = Arg(Argc, Argv, "--mission", "");
	const bool bTower = std::atoi(Arg(Argc, Argv, "--tower", "1")) != 0;
	const bool bShipCatch = std::atoi(Arg(Argc, Argv, "--shipcatch", "0")) != 0;
	const double MaxS = std::atof(Arg(Argc, Argv, "--max", "600"));
	const int Hz = std::atoi(Arg(Argc, Argv, "--hz", "30"));
	const EVehicle Vehicle = VehicleS == "ship" ? EVehicle::Ship : EVehicle::Booster;
	const EBody Body = ParseBody(BodyS);

	FScenario Sc;
	if (Flight == "full")
	{
		Sc = Vehicle == EVehicle::Ship ? MakeShipFullFlightScenario(Body, 0.0, 0.0, bTower, bShipCatch)
			: MakeBoosterFullFlightScenario(Body, 0.0, 0.0, bTower);
	}
	else if (Flight == "terminal")
	{
		const FMissionSpec* Spec = FindMission(Mission);
		if (!Spec)
		{
			std::fprintf(stderr, "unknown mission %s\n", Mission.c_str());
			return 2;
		}
		Sc = MakeTerminalScenario(*Spec, Vehicle, 0.0, 0.0, bTower, bShipCatch);
	}
	else
	{
		Sc = MakeScenario(Vehicle, Body, 0.0, 0.0, bTower, bShipCatch);
	}

	FFlightSession Sess(Sc);
	const FControl None;
	const int Every = Hz > 0 ? static_cast<int>(std::lround(1.0 / (FixedDt * Hz))) : 4;
	long long Step = 0;
	auto Emit = [&]()
	{
		const FState& S = Sess.GetState();
		const FKinematics K = ComputeKinematics(S, Sc.Vehicle.Height);
		const FStepInfo& L = Sess.GetLastStep();
		// ComputeKinematics gives the nose as a unit axis; the trace carries the nose tip's position.
		const FVec3 Tip = Add(K.Base, Scale(K.Nose, Sc.Vehicle.Height));
		const FLaunchPadState& Pad = Sess.GetPadState();
		std::printf("{\"t\":%.4f,\"vehicle\":\"%s\",\"body\":\"%s\",\"phase\":\"%s\",\"outcome\":\"%s\","
			"\"base\":[%.3f,%.3f,%.3f],\"nose\":[%.3f,%.3f,%.3f],\"vel\":[%.3f,%.3f,%.3f],\"tilt_deg\":%.3f,"
			"\"engines\":%d,\"throttle\":%.4f,\"bitmask\":%llu,\"prop_kg\":%.1f,\"height_m\":%.2f,\"diameter_m\":%.2f,"
			"\"catch\":%s,\"target_base_alt\":%.2f,\"deluge\":%.3f,\"chopsticks\":%.3f,\"clamp_released\":%s}\n",
			Sess.GetTime(), Vehicle == EVehicle::Ship ? "ship" : "booster", BodyS.c_str(), Sess.GetPhase().c_str(),
			OutcomeName(Sess.GetOutcome()),
			K.Base.X, K.Base.Y, K.Base.Z, Tip.X, Tip.Y, Tip.Z, S.V.X, S.V.Y, S.V.Z, Deg(K.TiltRad),
			L.Engines, L.Throttle, static_cast<unsigned long long>(L.EngineBitmask), S.Propellant,
			Sc.Vehicle.Height, Sc.Vehicle.Diameter, Sc.bCatch ? "true" : "false", Sc.TargetBaseAlt,
			Pad.DelugeIntensity, Pad.ChopstickArmClosure, Pad.bClampReleased ? "true" : "false");
	};
	Emit();
	while (Sess.GetOutcome() == EOutcome::Flying && Sess.GetTime() < MaxS)
	{
		Sess.Step(true, None);
		if (++Step % Every == 0) { Emit(); }
	}
	// A few seconds after the end, so a shot can hold on the caught or landed vehicle.
	for (int I = 0; I < 3 * Hz; ++I)
	{
		for (int J = 0; J < Every; ++J) { Sess.Step(true, None); }
		Emit();
	}
	return 0;
}
