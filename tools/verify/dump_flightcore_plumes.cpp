// Dumps deterministic FlightCore per-engine Raptor plume telemetry & regime probes (JSON lines)
// for Issue #26 verification. Pure C++17, zero Unreal headers.
#include "FlightCore/FlightCore.h"

#include <cstdio>
#include <string>
#include <vector>

using namespace FlightCore;

static void EmitProbe(const char* Tag, EVehicle Vehicle, int Engines, double Throttle, double AltM)
{
	const uint64_t Mask = ComputeEngineBitmask(Vehicle, Engines, Throttle);
	const FPlumeFrame F = BuildPlumeFrame(Vehicle, EBody::Earth, Mask, Throttle, AltM);
	const FEnginePlumeState& Sl = F.Engines[0];
	const FEnginePlumeState* Rvac = (Vehicle == EVehicle::Ship && F.Engines.size() >= 6) ? &F.Engines[3] : nullptr;

	std::printf("{\"kind\":\"probe\",\"tag\":\"%s\",\"vehicle\":\"%s\",\"total_engines\":%d,"
		"\"active_plumes\":%d,\"sl_active\":%d,\"rvac_active\":%d,\"bitmask\":%llu,"
		"\"throttle\":%.4f,\"alt_m\":%.1f,\"pressure_ratio\":%.6f,"
		"\"cluster_len_m\":%.4f,\"cluster_diam_m\":%.4f,\"cluster_ld\":%.4f,"
		"\"sl_nozzle_d_m\":%.3f,\"sl_len_m\":%.4f,\"sl_diam_m\":%.4f,\"sl_ld\":%.4f,"
		"\"sl_exp\":%.4f,\"sl_diamonds\":%d,\"sl_diamond_contrast\":%.4f,"
		"\"sl_outer_rgb\":[%.4f,%.4f,%.4f],\"sl_core_rgb\":[%.4f,%.4f,%.4f]",
		Tag, Vehicle == EVehicle::Booster ? "booster" : "ship",
		F.TotalEngines, F.ActivePlumes, F.SeaLevelActive, F.VacuumActive,
		static_cast<unsigned long long>(F.EngineBitmask),
		F.Throttle, F.AltitudeM, F.AmbientPressureRatio,
		F.ClusterLengthM, F.ClusterDiameterM, F.ClusterLengthToDiameter,
		Sl.NozzleExitDiameterM, Sl.PlumeLengthM, Sl.PlumeDiameterM, Sl.LengthToDiameter,
		Sl.ExpansionRatio, Sl.ShockDiamondCount, Sl.ShockDiamondContrast,
		Sl.OuterColor.R, Sl.OuterColor.G, Sl.OuterColor.B,
		Sl.CoreColor.R, Sl.CoreColor.G, Sl.CoreColor.B);
	if (Rvac)
	{
		std::printf(",\"rvac_nozzle_d_m\":%.3f,\"rvac_len_m\":%.4f,\"rvac_diam_m\":%.4f,\"rvac_ld\":%.4f,"
			"\"rvac_exp\":%.4f,\"rvac_diamonds\":%d,\"rvac_diamond_contrast\":%.4f,"
			"\"rvac_outer_rgb\":[%.4f,%.4f,%.4f]",
			Rvac->NozzleExitDiameterM, Rvac->PlumeLengthM, Rvac->PlumeDiameterM, Rvac->LengthToDiameter,
			Rvac->ExpansionRatio, Rvac->ShockDiamondCount, Rvac->ShockDiamondContrast,
			Rvac->OuterColor.R, Rvac->OuterColor.G, Rvac->OuterColor.B);
	}
	std::printf("}\n");
}

static void RunScenarioSummary(const char* Name, const FScenario& Sc)
{
	FFlightSession Session(Sc);
	const FControl None;
	int Frames = 0;
	int Mismatches = 0;
	int FiringFrames = 0;
	while (Session.GetTime() < 180.0)
	{
		const EOutcome Out = Session.Step(true, None);
		const FTelemetrySnapshot Snap = BuildTelemetrySnapshot(Session, true);
		const FPlumeFrame Plumes = BuildPlumeFrameFromSession(Session);
		++Frames;
		if (Snap.FiringEngines > 0) { ++FiringFrames; }
		if (Plumes.ActivePlumes != Snap.FiringEngines || Plumes.EngineBitmask != Snap.EngineBitmask)
		{
			++Mismatches;
		}
		const std::vector<FEngineSlot>& Layout = GetEngineLayout(Snap.VehicleId);
		if (Plumes.Engines.size() != Layout.size())
		{
			++Mismatches;
		}
		else
		{
			for (size_t I = 0; I < Layout.size(); ++I)
			{
				const bool bIconLit = EngineBrightness(Snap.EngineBitmask, Layout[I].Index, Snap.Throttle) > 0.0;
				if (Plumes.Engines[I].bActive != bIconLit) { ++Mismatches; }
			}
		}
		if (Out != EOutcome::Flying) { break; }
	}
	std::printf("{\"kind\":\"run\",\"name\":\"%s\",\"vehicle\":\"%s\",\"frames\":%d,\"firing_frames\":%d,\"mismatches\":%d,\"outcome\":\"%s\"}\n",
		Name, Sc.VehicleId == EVehicle::Booster ? "booster" : "ship",
		Frames, FiringFrames, Mismatches, OutcomeName(Session.GetOutcome()));
}

int main()
{
	EmitProbe("booster_sl_100", EVehicle::Booster, 33, 1.0, 0.0);
	EmitProbe("booster_sl_80", EVehicle::Booster, 33, 0.8, 0.0);
	EmitProbe("booster_sl_60", EVehicle::Booster, 33, 0.6, 0.0);
	EmitProbe("booster_sl_40", EVehicle::Booster, 33, 0.4, 0.0);
	EmitProbe("booster_alt_15km", EVehicle::Booster, 33, 1.0, 15000.0);
	EmitProbe("booster_alt_35km", EVehicle::Booster, 33, 1.0, 35000.0);
	EmitProbe("booster_vac_100km", EVehicle::Booster, 13, 1.0, 100000.0);
	EmitProbe("ship_sl_6", EVehicle::Ship, 6, 1.0, 0.0);
	EmitProbe("ship_alt_35km_6", EVehicle::Ship, 6, 1.0, 35000.0);
	EmitProbe("ship_vac_100km_6", EVehicle::Ship, 6, 1.0, 100000.0);
	EmitProbe("ship_sl_3_landing", EVehicle::Ship, 3, 0.7, 100.0);

	RunScenarioSummary("booster_earth_catch", MakeScenario(EVehicle::Booster, EBody::Earth, 0, 0, true, false));
	RunScenarioSummary("ship_earth_pad", MakeScenario(EVehicle::Ship, EBody::Earth, 0, 0, false, false));
	return 0;
}
