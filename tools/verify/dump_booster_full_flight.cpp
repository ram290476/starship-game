// Headless FlightCore C++17 runner for issue #28 verification & preview trace export.
// Runs BoosterFullFlight on Starbase Pad A (0, 0) and an offset tower pad (120, -45),
// prints one JSON summary line per scenario, and optionally writes a sampled trace JSON
// (with exact pad/tower state, 33-engine bitmask, plume parity, and telemetry) for preview rendering.
#include "FlightCore/FlightCore.h"

#include <cmath>
#include <cstdio>
#include <fstream>
#include <string>
#include <vector>

namespace
{
	std::string JsonEscape(const std::string& S)
	{
		std::string Out;
		Out.reserve(S.size() + 4);
		for (char C : S)
		{
			if (C == '"' || C == '\\') { Out.push_back('\\'); }
			Out.push_back(C);
		}
		return Out;
	}

	struct FTraceFrame
	{
		double TimeS = 0.0;
		std::string Phase;
		double BaseAltM = 0.0;
		double X = 0.0;
		double Z = 0.0;
		double Vx = 0.0;
		double Vy = 0.0;
		double SpeedMs = 0.0;
		double TiltDeg = 0.0;
		double PitchSignedDeg = 0.0;
		double PropellantT = 0.0;
		double PropellantPct = 0.0;
		double Throttle = 0.0;
		int FiringEngines = 0;
		int ActivePlumes = 0;
		uint64_t EngineBitmask = 0ULL;
		double PlumeLenM = 0.0;
		double PlumeDiamM = 0.0;
		bool bClampReleased = false;
		double QdSwingAngleDeg = 0.0;
		bool bDelugeActive = false;
		double DelugeIntensity = 0.0;
		double ChopstickArmClosure = 0.0;
		bool bArmsClosed = false;
	};
}

int main(int Argc, char** Argv)
{
	using namespace FlightCore;
	std::string TracePath;
	for (int I = 1; I + 1 < Argc; ++I)
	{
		if (std::string(Argv[I]) == "--trace")
		{
			TracePath = Argv[I + 1];
		}
	}

	struct FCase { const char* Id; double PadX; double PadZ; };
	const FCase Cases[] = {
		{ "starbase_pad_a", 0.0, 0.0 },
		{ "offset_tower_pad", 120.0, -45.0 },
	};

	std::vector<FTraceFrame> TraceFrames;

	for (int Ci = 0; Ci < 2; ++Ci)
	{
		const FCase& C = Cases[Ci];
		const FScenario Sc = MakeBoosterFullFlightScenario(EBody::Earth, C.PadX, C.PadZ, true);
		FFlightSession Session(Sc);
		const FControl None{};

		std::vector<int> EngineSeq;
		std::vector<std::string> PhaseOrder;
		double PeakAltM = 0.0;
		double MaxDownrangeM = 0.0;
		double MecoAltM = 0.0;
		double MecoTimeS = -1.0;
		double BoostbackStartS = -1.0;
		double BoostbackEndS = -1.0;
		double LandingStartS = -1.0;
		double LandingBurn5S = -1.0;
		double LandingBurn3S = -1.0;
		double MinAscentThrottle = 2.0;
		double MinAscentThrottleTimeS = -1.0;
		bool bSawDelugeAtLiftoff = false;
		bool bSawDelugeAtCatch = false;
		int Mismatches = 0;
		int Frames = 0;

		const bool bRecordTrace = (Ci == 0 && !TracePath.empty());
		int TraceStride = 4; // 30 fps from 120 Hz

		while (Session.GetTime() < 460.0)
		{
			const EOutcome Out = Session.Step(true, None);
			++Frames;
			const FState& St = Session.GetState();
			const FKinematics K = ComputeKinematics(St, Sc.Vehicle.Height);
			const FTelemetrySnapshot Snap = BuildTelemetrySnapshot(Session, true);
			const FPlumeFrame Plumes = BuildPlumeFrameFromSession(Session);
			const FLaunchPadState& Pad = Session.GetPadState();

			if (K.Base.Y > PeakAltM) { PeakAltM = K.Base.Y; }
			const double Downrange = std::fabs(K.Base.X - C.PadX);
			if (Downrange > MaxDownrangeM) { MaxDownrangeM = Downrange; }
			if (Session.GetTime() <= 5.0 && Pad.bDelugeActive) { bSawDelugeAtLiftoff = true; }
			if (Session.GetTime() >= 400.0 && Pad.bDelugeActive) { bSawDelugeAtCatch = true; }

			if (EngineSeq.empty() || EngineSeq.back() != Snap.FiringEngines)
			{
				EngineSeq.push_back(Snap.FiringEngines);
			}
			if (PhaseOrder.empty() || PhaseOrder.back() != Snap.Phase)
			{
				PhaseOrder.push_back(Snap.Phase);
				if (Snap.Phase == "hot_staging" && MecoTimeS < 0.0) { MecoTimeS = Session.GetTime(); MecoAltM = K.Base.Y; }
				if (Snap.Phase == "boostback" && BoostbackStartS < 0.0) { BoostbackStartS = Session.GetTime(); }
				if (Snap.Phase == "coast" && BoostbackEndS < 0.0) { BoostbackEndS = Session.GetTime(); }
				if (Snap.Phase == "landing_burn_13" && LandingStartS < 0.0) { LandingStartS = Session.GetTime(); }
				if (Snap.Phase == "landing_burn_5" && LandingBurn5S < 0.0) { LandingBurn5S = Session.GetTime(); }
				if (Snap.Phase == "landing_burn_3" && LandingBurn3S < 0.0) { LandingBurn3S = Session.GetTime(); }
			}
			if (Snap.Phase == "ascent" && Session.GetTime() >= 40.0 && Session.GetTime() <= 85.0 && Snap.Throttle < MinAscentThrottle)
			{
				MinAscentThrottle = Snap.Throttle;
				MinAscentThrottleTimeS = Session.GetTime();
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

			if (bRecordTrace && ((Frames % TraceStride == 0) || Frames == 1 || Out != EOutcome::Flying))
			{
				FTraceFrame Tf;
				Tf.TimeS = Session.GetTime();
				Tf.Phase = Snap.Phase;
				Tf.BaseAltM = K.Base.Y;
				Tf.X = K.Base.X - C.PadX;
				Tf.Z = K.Base.Z - C.PadZ;
				Tf.Vx = St.V.X;
				Tf.Vy = St.V.Y;
				Tf.SpeedMs = Snap.SpeedMs;
				Tf.TiltDeg = Deg(K.TiltRad);
				Tf.PitchSignedDeg = Deg(std::atan2(K.Nose.X, K.Nose.Y));
				Tf.PropellantT = Snap.PropellantTonnes;
				Tf.PropellantPct = Snap.PropellantPct;
				Tf.Throttle = Snap.Throttle;
				Tf.FiringEngines = Snap.FiringEngines;
				Tf.ActivePlumes = Plumes.ActivePlumes;
				Tf.EngineBitmask = Snap.EngineBitmask;
				Tf.PlumeLenM = Plumes.ClusterLengthM;
				Tf.PlumeDiamM = Plumes.ClusterDiameterM;
				Tf.bClampReleased = Pad.bClampReleased;
				Tf.QdSwingAngleDeg = Pad.QdSwingAngleDeg;
				Tf.bDelugeActive = Pad.bDelugeActive;
				Tf.DelugeIntensity = Pad.DelugeIntensity;
				Tf.ChopstickArmClosure = Pad.ChopstickArmClosure;
				Tf.bArmsClosed = Pad.bArmsClosed;
				TraceFrames.push_back(Tf);
			}

			if (Out != EOutcome::Flying) { break; }
		}

		const FLandingSample Smp = Session.Sample(false);
		const FLaunchPadState& Pad = Session.GetPadState();
		std::printf("{\"id\":\"%s\",\"outcome\":\"%s\",\"success\":%s,\"score\":%d,\"frames\":%d,\"mismatches\":%d,"
			"\"time_s\":%.3f,\"peak_alt_m\":%.2f,\"meco_alt_m\":%.2f,\"max_downrange_m\":%.2f,"
			"\"liftoff_s\":%.3f,\"max_q_s\":%.3f,\"meco_s\":%.3f,\"boostback_start_s\":%.3f,"
			"\"boostback_end_s\":%.3f,\"landing_start_s\":%.3f,\"landing_5_s\":%.3f,\"landing_3_s\":%.3f,\"catch_s\":%.3f,"
			"\"clamp_released\":%s,\"qd_swung_away\":%s,\"qd_angle_deg\":%.2f,"
			"\"deluge_liftoff\":%s,\"deluge_catch\":%s,\"arms_closed\":%s,\"arm_closure\":%.3f,"
			"\"final_alt_m\":%.3f,\"target_alt_m\":%.3f,\"pos_err_m\":%.3f,\"vy_ms\":%.3f,\"vh_ms\":%.3f,\"tilt_deg\":%.3f,"
			"\"prop_rem_t\":%.2f,\"engine_seq\":[",
			C.Id, OutcomeName(Session.GetOutcome()), Session.GetScore().bSuccess ? "true" : "false",
			Session.GetScore().Score, Frames, Mismatches,
			Session.GetTime(), PeakAltM, MecoAltM, MaxDownrangeM,
			Pad.ClampReleaseTimeS, MinAscentThrottleTimeS, MecoTimeS, BoostbackStartS,
			BoostbackEndS, LandingStartS, LandingBurn5S, LandingBurn3S, Pad.CatchTimeS,
			Pad.bClampReleased ? "true" : "false", Pad.bQdSwungAway ? "true" : "false", Pad.QdSwingAngleDeg,
			bSawDelugeAtLiftoff ? "true" : "false", bSawDelugeAtCatch ? "true" : "false",
			Pad.bArmsClosed ? "true" : "false", Pad.ChopstickArmClosure,
			Smp.BaseAltitude, Sc.TargetBaseAlt, Smp.PositionError, Smp.VerticalSpeed, Smp.HorizontalSpeed, Smp.TiltDeg,
			Session.GetState().Propellant / 1000.0);
		for (size_t I = 0; I < EngineSeq.size(); ++I)
		{
			std::printf("%s%d", I ? "," : "", EngineSeq[I]);
		}
		std::printf("],\"phase_order\":[");
		for (size_t I = 0; I < PhaseOrder.size(); ++I)
		{
			std::printf("%s\"%s\"", I ? "," : "", JsonEscape(PhaseOrder[I]).c_str());
		}
		std::printf("]}\n");
	}

	if (!TracePath.empty())
	{
		std::ofstream Out(TracePath);
		Out << "[\n";
		for (size_t I = 0; I < TraceFrames.size(); ++I)
		{
			const FTraceFrame& F = TraceFrames[I];
			char Buf[1024];
			std::snprintf(Buf, sizeof(Buf),
				"  {\"t\":%.3f,\"phase\":\"%s\",\"alt\":%.2f,\"x\":%.2f,\"z\":%.2f,\"vx\":%.2f,\"vy\":%.2f,\"spd\":%.2f,"
				"\"tilt\":%.2f,\"pitch\":%.2f,\"prop_t\":%.2f,\"prop_pct\":%.2f,\"thr\":%.3f,"
				"\"eng\":%d,\"plumes\":%d,\"mask\":%llu,\"plen\":%.2f,\"pdiam\":%.2f,"
				"\"clamp\":%s,\"qd\":%.1f,\"deluge\":%s,\"dint\":%.2f,\"arm\":%.3f,\"closed\":%s}%s\n",
				F.TimeS, JsonEscape(F.Phase).c_str(), F.BaseAltM, F.X, F.Z, F.Vx, F.Vy, F.SpeedMs,
				F.TiltDeg, F.PitchSignedDeg, F.PropellantT, F.PropellantPct, F.Throttle,
				F.FiringEngines, F.ActivePlumes, static_cast<unsigned long long>(F.EngineBitmask),
				F.PlumeLenM, F.PlumeDiamM,
				F.bClampReleased ? "true" : "false", F.QdSwingAngleDeg,
				F.bDelugeActive ? "true" : "false", F.DelugeIntensity,
				F.ChopstickArmClosure, F.bArmsClosed ? "true" : "false",
				(I + 1 < TraceFrames.size()) ? "," : "");
			Out << Buf;
		}
		Out << "]\n";
	}
	return 0;
}
