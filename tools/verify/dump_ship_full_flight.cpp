// Standalone C++17 FlightCore dumper for Issue #27 (Ship full-flight launch, belly-flop, flip & landing).
// Emits JSON summaries to stdout and optionally writes 30 Hz trajectory JSONL (--trace <path>).
#include "FlightCore/FlightCore.h"

#include <cmath>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

using namespace FlightCore;

struct FPhaseEvent
{
	double TimeS = 0.0;
	std::string Phase;
	int Engines = 0;
	int SlActive = 0;
	int VacActive = 0;
	double ThrottlePct = 0.0;
	double BaseAltM = 0.0;
	double VyMs = 0.0;
	double TiltDeg = 0.0;
	double PropT = 0.0;
};

static void RunOne(const char* RunId, const char* Label, double PadX, double PadZ, bool bTower, bool bShipCatch, FILE* TraceFp)
{
	const FScenario Sc = MakeShipFullFlightScenario(EBody::Earth, PadX, PadZ, bTower, bShipCatch);
	FFlightSession Sess(Sc);
	FControl None;

	std::vector<int> EngineSeq;
	std::vector<std::string> PhaseOrder;
	std::vector<FPhaseEvent> Events;
	std::string LastPhase;
	int LastEngines = -1;

	double PeakAltM = 0.0;
	double PeakAltTimeS = 0.0;
	double BellyMinTilt = 999.0, BellyMaxTilt = 0.0, BellyTiltSum = 0.0, BellyAoASum = 0.0;
	int BellyFrames = 0;
	int AscentSixEngineFrames = 0;
	int Mismatches = 0;
	int Frames = 0;

	while (Sess.GetTime() < 180.0)
	{
		const EOutcome Out = Sess.Step(true, None);
		const FTelemetrySnapshot Snap = BuildTelemetrySnapshot(Sess, true);
		const FPlumeFrame Plumes = BuildPlumeFrameFromSession(Sess);
		const FKinematics K = ComputeKinematics(Sess.GetState(), Sc.Vehicle.Height);
		++Frames;

		if (K.Base.Y > PeakAltM)
		{
			PeakAltM = K.Base.Y;
			PeakAltTimeS = Sess.GetTime();
		}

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
				const bool bLit = EngineBrightness(Snap.EngineBitmask, Layout[I].Index, Snap.Throttle) > 0.0;
				if (Plumes.Engines[I].bActive != bLit) { ++Mismatches; }
			}
		}

		const double TiltDeg = Deg(K.TiltRad);
		const double Spd = Length(Sess.GetState().V);
		double AoADeg = TiltDeg;
		if (Spd > 1e-3)
		{
			const FVec3 RelWind = Scale(Sess.GetState().V, -1.0 / Spd);
			AoADeg = Deg(std::acos(Clamp(Dot(K.Nose, RelWind), -1.0, 1.0)));
		}

		if (Snap.Phase == "ascent" && Snap.FiringEngines == 6 && Plumes.SeaLevelActive == 3 && Plumes.VacuumActive == 3)
		{
			++AscentSixEngineFrames;
		}
		if (Snap.Phase == "belly_flop")
		{
			if (TiltDeg < BellyMinTilt) { BellyMinTilt = TiltDeg; }
			if (TiltDeg > BellyMaxTilt) { BellyMaxTilt = TiltDeg; }
			BellyTiltSum += TiltDeg;
			BellyAoASum += AoADeg;
			++BellyFrames;
		}

		if (EngineSeq.empty() || EngineSeq.back() != Snap.FiringEngines)
		{
			EngineSeq.push_back(Snap.FiringEngines);
		}
		if (Out == EOutcome::Flying && (PhaseOrder.empty() || PhaseOrder.back() != Snap.Phase))
		{
			PhaseOrder.push_back(Snap.Phase);
		}

		if (Snap.Phase != LastPhase || Snap.FiringEngines != LastEngines)
		{
			Events.push_back({
				Sess.GetTime(), Snap.Phase, Snap.FiringEngines,
				Plumes.SeaLevelActive, Plumes.VacuumActive, Snap.ThrottlePct,
				K.Base.Y, K.BaseVel.Y, TiltDeg, Snap.PropellantTonnes
			});
			LastPhase = Snap.Phase;
			LastEngines = Snap.FiringEngines;
		}

		if (TraceFp && (Frames % 4 == 1 || Out != EOutcome::Flying))
		{
			std::fprintf(TraceFp,
				"{\"run\":\"%s\",\"t\":%.4f,\"phase\":\"%s\",\"outcome\":\"%s\","
				"\"x\":%.3f,\"y\":%.3f,\"z\":%.3f,\"vx\":%.3f,\"vy\":%.3f,\"vz\":%.3f,"
				"\"tilt_deg\":%.3f,\"aoa_deg\":%.3f,\"nose_x\":%.5f,\"nose_y\":%.5f,"
				"\"engines\":%d,\"sl\":%d,\"vac\":%d,\"bitmask\":%llu,\"throttle\":%.4f,"
				"\"prop_t\":%.3f,\"prop_pct\":%.2f,\"plume_len\":%.3f,\"plume_diam\":%.3f,"
				"\"shock_cnt\":%d,\"shock_con\":%.3f,\"mismatches\":%d}\n",
				RunId, Sess.GetTime(), Snap.Phase.c_str(), OutcomeName(Out),
				K.Base.X - Sc.TargetX, K.Base.Y, K.Base.Z - Sc.TargetZ,
				K.BaseVel.X, K.BaseVel.Y, K.BaseVel.Z,
				TiltDeg, AoADeg, K.Nose.X, K.Nose.Y,
				Snap.FiringEngines, Plumes.SeaLevelActive, Plumes.VacuumActive,
				static_cast<unsigned long long>(Snap.EngineBitmask), Snap.Throttle,
				Snap.PropellantTonnes, Snap.PropellantPct,
				Plumes.ClusterLengthM, Plumes.ClusterDiameterM,
				Plumes.Engines.empty() ? 0 : Plumes.Engines[0].ShockDiamondCount,
				Plumes.Engines.empty() ? 0.0 : Plumes.Engines[0].ShockDiamondContrast,
				Mismatches);
		}

		if (Out != EOutcome::Flying) { break; }
	}

	const FLandingSample S = Sess.Sample(false);
	const double MeanBellyTilt = BellyFrames > 0 ? BellyTiltSum / BellyFrames : 0.0;
	const double MeanBellyAoA = BellyFrames > 0 ? BellyAoASum / BellyFrames : 0.0;

	std::printf("{\"run\":\"%s\",\"label\":\"%s\",\"b_catch\":%s,\"target_base_alt_m\":%.2f,"
		"\"outcome\":\"%s\",\"success\":%s,\"score\":%d,\"duration_s\":%.3f,"
		"\"peak_alt_m\":%.2f,\"peak_alt_time_s\":%.3f,"
		"\"belly_frames\":%d,\"belly_mean_tilt_deg\":%.3f,\"belly_min_tilt_deg\":%.3f,\"belly_max_tilt_deg\":%.3f,\"belly_mean_aoa_deg\":%.3f,"
		"\"ascent_six_engine_frames\":%d,\"total_frames\":%d,\"mismatches\":%d,"
		"\"final_vy_ms\":%.4f,\"final_vh_ms\":%.4f,\"final_tilt_deg\":%.4f,\"final_pos_err_m\":%.4f,\"final_base_alt_m\":%.3f,\"prop_left_t\":%.3f,"
		"\"engine_seq\":[",
		RunId, Label, Sc.bCatch ? "true" : "false", Sc.TargetBaseAlt,
		OutcomeName(Sess.GetOutcome()), Sess.GetScore().bSuccess ? "true" : "false", Sess.GetScore().Score, Sess.GetTime(),
		PeakAltM, PeakAltTimeS,
		BellyFrames, MeanBellyTilt, BellyMinTilt, BellyMaxTilt, MeanBellyAoA,
		AscentSixEngineFrames, Frames, Mismatches,
		S.VerticalSpeed, S.HorizontalSpeed, S.TiltDeg, S.PositionError, S.BaseAltitude, Sess.GetState().Propellant / 1000.0);

	for (size_t I = 0; I < EngineSeq.size(); ++I)
	{
		std::printf("%s%d", I ? "," : "", EngineSeq[I]);
	}
	std::printf("],\"phase_order\":[");
	for (size_t I = 0; I < PhaseOrder.size(); ++I)
	{
		std::printf("%s\"%s\"", I ? "," : "", PhaseOrder[I].c_str());
	}
	std::printf("],\"events\":[");
	for (size_t I = 0; I < Events.size(); ++I)
	{
		const FPhaseEvent& E = Events[I];
		std::printf("%s{\"t\":%.3f,\"phase\":\"%s\",\"engines\":%d,\"sl\":%d,\"vac\":%d,\"thr_pct\":%.1f,\"alt_m\":%.2f,\"vy_ms\":%.2f,\"tilt_deg\":%.2f,\"prop_t\":%.2f}",
			I ? "," : "", E.TimeS, E.Phase.c_str(), E.Engines, E.SlActive, E.VacActive, E.ThrottlePct, E.BaseAltM, E.VyMs, E.TiltDeg, E.PropT);
	}
	std::printf("]}\n");
}

int main(int Argc, char** Argv)
{
	const char* TracePath = nullptr;
	for (int I = 1; I + 1 < Argc; ++I)
	{
		if (std::strcmp(Argv[I], "--trace") == 0) { TracePath = Argv[I + 1]; }
	}
	FILE* TraceFp = TracePath ? std::fopen(TracePath, "w") : nullptr;
	RunOne("pad_landing", "Ship Full Flight - Pad Landing (Starbase Pad A)", 0.0, 0.0, true, false, TraceFp);
	RunOne("tower_catch", "Ship Full Flight - Tower Catch (Starbase Pad B)", -364.0, -73.6, true, true, TraceFp);
	if (TraceFp) { std::fclose(TraceFp); }
	return 0;
}
