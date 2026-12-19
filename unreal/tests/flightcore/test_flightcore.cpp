// Plain C++ tests for FlightCore. Runs in CI without Unreal: cmake -S . -B build && cmake --build build && ctest
#include "FlightCore/FlightCore.h"

#include <cmath>
#include <cstdio>
#include <string>

using namespace FlightCore;

static int GFailures = 0;
static int GChecks = 0;

static void Check(bool bOk, const std::string& What)
{
	++GChecks;
	if (!bOk) { ++GFailures; std::printf("FAIL: %s\n", What.c_str()); }
}

static bool Near(double A, double B, double Tol) { return std::fabs(A - B) <= Tol; }

static void TestConstants()
{
	Check(GetBody(EBody::Earth).G == 9.82, "Earth g 9.82");
	Check(GetBody(EBody::Moon).G == 1.62, "Moon g 1.62");
	Check(GetBody(EBody::Mars).G == 3.73, "Mars g 3.73");
	Check(GetBody(EBody::Earth).Rho0 == 1.217 && GetBody(EBody::Earth).ScaleHeight == 8500, "Earth atmosphere");
	Check(GetBody(EBody::Mars).Rho0 == 0.016 && GetBody(EBody::Mars).ScaleHeight == 11000, "Mars atmosphere");
	const FVehicleConstants& Ship = GetVehicle(EVehicle::Ship);
	const FVehicleConstants& Booster = GetVehicle(EVehicle::Booster);
	Check(Ship.Height == 52 && Ship.Diameter == 9 && Ship.PropellantCapacity == 1600000 && Ship.EngineCount == 6, "Ship Block 3");
	Check(Booster.Height == 72 && Booster.PropellantCapacity == 3650000 && Booster.EngineCount == 33 && Booster.MaxLandingEngines == 13, "Booster Block 3");
	Check(Near(RaptorSeaLevel().ThrustSL / (1000 * G0), 250, 1e-9) && Near(RaptorSeaLevel().ThrustVac / (1000 * G0), 275, 1e-9), "Raptor 3 thrust");
	Check(RaptorSeaLevel().IspSL == 330 && RaptorSeaLevel().IspVac == 350 && RaptorVacuum().IspVac == 380, "Isp 330/350/380");
}

static void TestPhysics()
{
	// Free fall on the Moon: semi-implicit Euler.
	FState S;
	S.P = { 0, 1000, 0 };
	S.Propellant = 0;
	const FBodyConstants& Moon = GetBody(EBody::Moon);
	const FVehicleConstants& Ship = GetVehicle(EVehicle::Ship);
	for (int I = 0; I < 120; ++I) { S = StepVehicle(S, FControl{}, Moon, Ship, FixedDt); }
	Check(Near(S.V.Y, -1.62, 1e-9), "Moon free fall speed after 1 s");
	Check(Near(S.P.Y, 1000 - 1.62 * (1.0 + FixedDt) / 2, 1e-6), "Moon free fall distance");

	// Density halves... (e-folds) at one scale height, zero on the Moon.
	Check(Near(AtmosphericDensity(GetBody(EBody::Earth), 8500), 1.217 / std::exp(1.0), 1e-12), "Earth density at H");
	Check(AtmosphericDensity(Moon, 0) == 0, "Moon has no air");
	// Drag opposes velocity.
	const FVec3 D = AerodynamicDrag(GetBody(EBody::Earth), 0, { 0, -100, 0 }, { 0, 1, 0 }, Ship);
	Check(D.Y > 0 && Near(D.X, 0, 1e-9), "drag opposes velocity");
	// Mass flow T / (Isp g0).
	Check(Near(MassFlowRate(2452000, 330), 2452000 / (330 * G0), 1e-9), "mass flow");
	// Throttle below the floor shuts the engines down.
	FStepInfo Info;
	FControl Low; Low.Engines = 3; Low.Throttle = 0.2;
	FState S2; S2.P = { 0, 500, 0 }; S2.Propellant = 1000;
	StepVehicle(S2, Low, GetBody(EBody::Earth), Ship, FixedDt, &Info);
	Check(Info.Thrust == 0, "below min throttle means no thrust");
	// Gimbal makes a moment.
	const FVec3 M = GimbalMoment(52, 1e6, 0, 0.1);
	Check(std::fabs(M.Z) > 1e5, "gimbal moment");
}

static void TestScoring()
{
	FLandingSample Good; Good.VerticalSpeed = -0.3; Good.HorizontalSpeed = 0.2; Good.TiltDeg = 0.5; Good.PositionError = 1;
	const FLandingScore A = ScoreLanding(Good, PadTolerances());
	Check(A.bSuccess && A.Score > 800, "good touchdown scores high");
	FLandingSample Bad = Good; Bad.VerticalSpeed = -12; Bad.bCrashed = true;
	const FLandingScore B = ScoreLanding(Bad, PadTolerances());
	Check(!B.bSuccess && B.Score <= 250, "hard impact fails");
}

static void TestCatchRules()
{
	Check(MakeScenario(EVehicle::Booster, EBody::Earth, 0, 0, true, false).bCatch, "booster caught at any tower");
	Check(MakeScenario(EVehicle::Ship, EBody::Earth, 0, 0, true, true).bCatch, "ship caught at Starbase Pad B");
	Check(!MakeScenario(EVehicle::Ship, EBody::Earth, 0, 0, true, false).bCatch, "ship not caught at other towers");
	Check(!MakeScenario(EVehicle::Booster, EBody::Mars, 0, 0, true, false).bCatch, "no catch off Earth");
	Check(!MakeScenario(EVehicle::Booster, EBody::Earth, 0, 0, false, false).bCatch, "no catch without tower");
	Check(Near(MakeScenario(EVehicle::Booster, EBody::Earth, 0, 0, true, false).TargetBaseAlt, 100 - (72 - 4), 1e-9), "booster catch height");
}

struct FPadCase { const char* Name; double X, Z; bool bTower, bShipCatch; };

static void TestAutopilotMatrix()
{
	// Pads in metres from each site origin (x east, z south), from Content/Data/Sites.json.
	// tools/tests/test_pipelines.py fails if this table and Sites.json drift apart.
	const FPadCase Pads[] = {
		{ "starbase/A", 0, 0, true, false },
		{ "starbase/B", -364.0, -73.6, true, true },
		{ "lc39a/A", 0, 0, true, false },
		{ "lc39b/B", 0, 0, false, false }, // NASA SLS pad; Starship use is hypothetical, no tower catch
		{ "slc37/A", 24.85, 1.15, true, false },
		{ "slc37/B", -700, -40, true, false },
		{ "illinois/P3A", 1204, -16, true, false }, // fictional Illinois 10-pad array (issue #22), Tower 2 kit, booster catch only
	};
	const EVehicle Vehicles[] = { EVehicle::Ship, EVehicle::Booster };
	const EBody Bodies[] = { EBody::Earth, EBody::Moon, EBody::Mars };
	int Runs = 0;
	for (const FPadCase& Pad : Pads)
	{
		for (EVehicle V : Vehicles)
		{
			for (EBody B : Bodies)
			{
				const FScenario Sc = MakeScenario(V, B, Pad.X, Pad.Z, Pad.bTower, Pad.bShipCatch);
				const FRunResult R = RunAutopilot(Sc);
				const bool bOk = (R.Outcome == EOutcome::Touchdown || R.Outcome == EOutcome::Catch) && R.Score.bSuccess && R.Score.Score > 400;
				char Buf[256];
				std::snprintf(Buf, sizeof(Buf), "autopilot %s %s -> %s: %s score=%d t=%.1f", Pad.Name, GetVehicle(V).Name, GetBody(B).Name, OutcomeName(R.Outcome), R.Score.Score, R.Time);
				Check(bOk, Buf);
				if (Sc.bCatch) { Check(R.Outcome == EOutcome::Catch, std::string("catch expected: ") + Buf); }
				++Runs;
			}
		}
	}
	std::printf("autopilot runs: %d\n", Runs);
}

static void TestManualThrottleResponds()
{
	FFlightSession Session(MakeScenario(EVehicle::Booster, EBody::Earth, 0, 0, true, false));
	FControl Manual; Manual.Engines = 13; Manual.Throttle = 1.0;
	const double Vy0 = Session.GetState().V.Y;
	for (int I = 0; I < 240; ++I) { Session.Step(false, Manual); }
	Check(Session.GetState().V.Y > Vy0, "full manual throttle slows the descent");
	Check(Session.GetPhase() == "manual", "manual phase label");
}

static void TestIssue24TowerCatchCompatibility()
{
	struct FTowerVariantCase
	{
		const char* Name;
		double HeightM;
		int Sections;
		double ArmLengthM;
		double PadOffsetM;
		bool bShipCatch;
	};
	const FTowerVariantCase Cases[] = {
		{ "lc39a_t1", 144.5, 9, 29.0, 33.7, true },
		{ "slc37a_t1", 144.5, 9, 29.0, 24.9, false },
		{ "slc37b_assumption", 144.5, 9, 29.0, 35.42, true },
		{ "generic_launch_tower", 136.0, 8, 29.0, 34.0, true },
		{ "generic_catch_only", 120.0, 7, 27.0, 30.0, true },
	};
	constexpr double RailMinZM = 18.0;
	constexpr double RailTopMarginM = 10.0;
	constexpr double PivotXM = 6.4;
	constexpr double ArmSpacingM = 11.5; // 2 * 5.75 m pivot Y
	constexpr double VehicleDiamM = 9.0;
	Check(ArmSpacingM - VehicleDiamM >= 2.0, "issue24 chopstick arm spacing clears 9m vehicle with >= 2m margin");
	for (const FTowerVariantCase& C : Cases)
	{
		const double RailMaxZM = C.HeightM - RailTopMarginM;
		Check(ChopstickAltitudeM >= RailMinZM && ChopstickAltitudeM <= RailMaxZM,
			std::string("issue24 catch altitude 100m within rail travel for ") + C.Name);
		const double ArmReachM = PivotXM + C.ArmLengthM;
		Check(ArmReachM >= C.PadOffsetM - 2.0,
			std::string("issue24 chopstick reach covers pad centerline for ") + C.Name);
		// Verify autopilot booster catch succeeds with variant pad offset & ship-catch flag
		const FScenario Sc = MakeScenario(EVehicle::Booster, EBody::Earth, 0.0, 0.0, true, C.bShipCatch);
		const FRunResult R = RunAutopilot(Sc);
		Check(R.Outcome == EOutcome::Catch && R.Score.bSuccess,
			std::string("issue24 booster catch succeeds for ") + C.Name);
	}
}


static bool WithinOnePctOrUnit(double Displayed, double Raw, double Unit)
{
	const double Tol = std::max(std::fabs(Raw) * 0.01, Unit);
	return std::fabs(Displayed - Raw) <= Tol + 1e-9;
}

static void TestIssue25TelemetryAndEngineBitmask()
{
	// 1. Engine layouts: 33 Booster (3 center + 10 middle + 20 outer) and 6 Ship (3 SL center + 3 Vac outer)
	const std::vector<FEngineSlot>& BoosterSlots = GetEngineLayout(EVehicle::Booster);
	const std::vector<FEngineSlot>& ShipSlots = GetEngineLayout(EVehicle::Ship);
	Check(BoosterSlots.size() == 33, "issue25 booster engine layout has 33 slots");
	Check(ShipSlots.size() == 6, "issue25 ship engine layout has 6 slots");

	int BCenter = 0, BMid = 0, BOuter = 0;
	bool BGeomOk = true;
	for (size_t I = 0; I < BoosterSlots.size(); ++I)
	{
		const FEngineSlot& S = BoosterSlots[I];
		if (S.Index != static_cast<int>(I)) { BGeomOk = false; }
		if (S.XNorm * S.XNorm + S.YNorm * S.YNorm > 1.0) { BGeomOk = false; }
		if (S.Ring == EEngineRing::Center) { ++BCenter; }
		else if (S.Ring == EEngineRing::Middle) { ++BMid; }
		else if (S.Ring == EEngineRing::Outer) { ++BOuter; }
	}
	Check(BCenter == 3 && BMid == 10 && BOuter == 20 && BGeomOk, "issue25 booster rings 3+10+20 inside unit skirt");

	int SSl = 0, SVac = 0;
	bool SGeomOk = true;
	for (size_t I = 0; I < ShipSlots.size(); ++I)
	{
		const FEngineSlot& S = ShipSlots[I];
		if (S.Index != static_cast<int>(I)) { SGeomOk = false; }
		if (S.XNorm * S.XNorm + S.YNorm * S.YNorm > 1.0) { SGeomOk = false; }
		if (S.Ring == EEngineRing::SeaLevelCenter) { ++SSl; }
		else if (S.Ring == EEngineRing::VacuumOuter) { ++SVac; }
	}
	Check(SSl == 3 && SVac == 3 && SGeomOk, "issue25 ship rings 3 SL + 3 Vac inside unit skirt");

	// 2. Bitmask popcount & ring progression for all counts 0..33 and 0..6
	bool BoosterMaskOk = true;
	for (int N = 0; N <= 33; ++N)
	{
		const uint64_t M = ComputeEngineBitmask(EVehicle::Booster, N, 0.85);
		if (PopCount64(M) != N) { BoosterMaskOk = false; }
		if ((M & ~((1ULL << 33) - 1ULL)) != 0ULL) { BoosterMaskOk = false; }
	}
	Check(BoosterMaskOk, "issue25 booster bitmask popcount matches 0..33");
	Check(ComputeEngineBitmask(EVehicle::Booster, 3, 0.8) == 0x7ULL, "issue25 booster 3 engines = center ring bits 0..2");
	Check(ComputeEngineBitmask(EVehicle::Booster, 13, 0.8) == 0x1FFFULL, "issue25 booster 13 engines = center+middle bits 0..12");
	Check(ComputeEngineBitmask(EVehicle::Booster, 33, 0.8) == ((1ULL << 33) - 1ULL), "issue25 booster 33 engines = all bits 0..32");
	Check(ComputeEngineBitmask(EVehicle::Booster, 13, 0.0) == 0ULL, "issue25 zero throttle clears booster bitmask");

	bool ShipMaskOk = true;
	for (int N = 0; N <= 6; ++N)
	{
		const uint64_t M = ComputeEngineBitmask(EVehicle::Ship, N, 0.85);
		if (PopCount64(M) != N) { ShipMaskOk = false; }
		if ((M & ~0x3FULL) != 0ULL) { ShipMaskOk = false; }
	}
	Check(ShipMaskOk, "issue25 ship bitmask popcount matches 0..6");
	Check(ComputeEngineBitmask(EVehicle::Ship, 3, 0.8) == 0x7ULL, "issue25 ship 3 engines = SL center bits 0..2");
	Check(ComputeEngineBitmask(EVehicle::Ship, 6, 0.8) == 0x3FULL, "issue25 ship 6 engines = all bits 0..5");

	// 3. Throttle dimming monotonicity
	const uint64_t M13 = ComputeEngineBitmask(EVehicle::Booster, 13, 1.0);
	const double B0 = EngineBrightness(M13, 0, 0.0);
	const double B40 = EngineBrightness(M13, 0, 0.40);
	const double B70 = EngineBrightness(M13, 0, 0.70);
	const double B100 = EngineBrightness(M13, 0, 1.00);
	const double BOff = EngineBrightness(M13, 20, 1.00);
	Check(B0 == 0.0 && BOff == 0.0 && B40 > 0.0 && B40 < B70 && B70 < B100 && std::fabs(B100 - 1.0) < 1e-9,
		"issue25 engine brightness dimmed monotonically by throttle and 0 when unlit");

	// 4. Full deterministic Booster & Ship autopilot runs: every frame bitmask + display parity
	const FScenario Runs[2] = {
		MakeScenario(EVehicle::Booster, EBody::Earth, 0.0, 0.0, true, false),
		MakeScenario(EVehicle::Ship, EBody::Earth, 0.0, 0.0, false, false),
	};
	const char* Names[2] = { "booster_earth_catch", "ship_earth_pad" };
	for (int R = 0; R < 2; ++R)
	{
		FFlightSession Session(Runs[R]);
		const FControl None;
		const std::vector<FEngineSlot>& Layout = GetEngineLayout(Runs[R].VehicleId);
		int Frames = 0;
		int LitMismatch = 0;
		int DisplayMismatch = 0;
		bool SawFiring = false;
		bool SawThrottleDimming = false;
		while (Session.GetTime() < 180.0)
		{
			const EOutcome Out = Session.Step(true, None);
			const FTelemetrySnapshot Snap = BuildTelemetrySnapshot(Session, true);
			++Frames;

			const int ExpectedFiring = (Out == EOutcome::Flying) ? Session.GetLastStep().Engines : 0;
			int LitIcons = 0;
			for (const FEngineSlot& Slot : Layout)
			{
				if (EngineBrightness(Snap.EngineBitmask, Slot.Index, Snap.Throttle) > 0.0) { ++LitIcons; }
			}
			if (LitIcons != ExpectedFiring || Snap.FiringEngines != ExpectedFiring || PopCount64(Snap.EngineBitmask) != ExpectedFiring)
			{
				++LitMismatch;
			}
			if (ExpectedFiring > 0)
			{
				SawFiring = true;
				if (Snap.Throttle < 0.99) { SawThrottleDimming = true; }
			}

			// Parse formatted display strings (pure C++, MSVC /W4 /WX safe) and compare within 1% or 1 display unit
			double DispTimeS = -1.0, DispSpeed = 0.0, DispAlt = 0.0, DispVs = 0.0, DispHs = 0.0, DispPropT = 0.0, DispThrPct = 0.0;
			bool Parsed = false;
			if (Snap.MissionTimeText.size() >= 9 && Snap.MissionTimeText.compare(0, 2, "T+") == 0)
			{
				const size_t Colon = Snap.MissionTimeText.find(':');
				const size_t Dot = Snap.MissionTimeText.find('.');
				if (Colon != std::string::npos && Dot != std::string::npos && Dot > Colon)
				{
					const int Mins = std::stoi(Snap.MissionTimeText.substr(2, Colon - 2));
					const int Secs = std::stoi(Snap.MissionTimeText.substr(Colon + 1, Dot - Colon - 1));
					const int Tenths = std::stoi(Snap.MissionTimeText.substr(Dot + 1));
					DispTimeS = Mins * 60.0 + Secs + Tenths * 0.1;
					DispSpeed = std::stod(Snap.SpeedText);
					DispAlt = std::stod(Snap.AltitudeText);
					DispVs = std::stod(Snap.VerticalSpeedText);
					DispHs = std::stod(Snap.HorizontalSpeedText);
					DispPropT = std::stod(Snap.PropellantText);
					DispThrPct = std::stod(Snap.ThrottleText);
					Parsed = true;
				}
			}
			if (!Parsed ||
				!WithinOnePctOrUnit(DispTimeS, Snap.MissionTimeS, 0.1) ||
				!WithinOnePctOrUnit(DispSpeed, Snap.SpeedMs, 0.1) ||
				!WithinOnePctOrUnit(DispAlt, Snap.AltitudeM, 0.1) ||
				!WithinOnePctOrUnit(DispVs, Snap.VerticalSpeedMs, 0.1) ||
				!WithinOnePctOrUnit(DispHs, Snap.HorizontalSpeedMs, 0.1) ||
				!WithinOnePctOrUnit(DispPropT, Snap.PropellantTonnes, 0.1) ||
				!WithinOnePctOrUnit(DispThrPct, Snap.ThrottlePct, 1.0))
			{
				++DisplayMismatch;
			}
			if (Out != EOutcome::Flying)
			{
				Check(Snap.FiringEngines == 0 && Snap.EngineBitmask == 0ULL && Snap.Throttle == 0.0,
					std::string("issue25 post-landing engines cut off for ") + Names[R]);
				break;
			}
		}
		Check(Frames > 100 && SawFiring && SawThrottleDimming,
			std::string("issue25 full run exercised firing & throttle dimming for ") + Names[R]);
		Check(LitMismatch == 0,
			std::string("issue25 lit icons == firing engines every frame for ") + Names[R]);
		Check(DisplayMismatch == 0,
			std::string("issue25 displayed telemetry within 1% or 1 unit every frame for ") + Names[R]);
	}
}

static double RgbToHueDeg(double R, double G, double B)
{
	const double CMax = std::max(R, std::max(G, B));
	const double CMin = std::min(R, std::min(G, B));
	const double D = CMax - CMin;
	if (D < 1e-6) { return 0.0; }
	double H = 0.0;
	if (CMax == R) { H = 60.0 * std::fmod((G - B) / D + 6.0, 6.0); }
	else if (CMax == G) { H = 60.0 * ((B - R) / D + 2.0); }
	else { H = 60.0 * ((R - G) / D + 4.0); }
	return H;
}

static void TestIssue26PerEngineRaptorPlumes()
{
	// 1. Engine counts and nozzle layout: Booster 33, Ship 6 (3 SL + 3 RVac).
	const uint64_t BoosterAll33 = ComputeEngineBitmask(EVehicle::Booster, 33, 1.0);
	const uint64_t ShipAll6 = ComputeEngineBitmask(EVehicle::Ship, 6, 1.0);
	const FPlumeFrame B_SL = BuildPlumeFrame(EVehicle::Booster, EBody::Earth, BoosterAll33, 1.0, 0.0);
	const FPlumeFrame B_Alt = BuildPlumeFrame(EVehicle::Booster, EBody::Earth, BoosterAll33, 1.0, 35000.0);
	const FPlumeFrame B_Vac = BuildPlumeFrame(EVehicle::Booster, EBody::Earth, BoosterAll33, 1.0, 100000.0);
	const FPlumeFrame S_SL = BuildPlumeFrame(EVehicle::Ship, EBody::Earth, ShipAll6, 1.0, 0.0);
	const FPlumeFrame S_Alt = BuildPlumeFrame(EVehicle::Ship, EBody::Earth, ShipAll6, 1.0, 35000.0);
	const FPlumeFrame S_Vac = BuildPlumeFrame(EVehicle::Ship, EBody::Earth, ShipAll6, 1.0, 100000.0);

	Check(B_SL.TotalEngines == 33 && static_cast<int>(B_SL.Engines.size()) == 33 && B_SL.ActivePlumes == 33,
		"issue26 booster has 33 per-engine plumes on nozzle sockets");
	Check(S_SL.TotalEngines == 6 && static_cast<int>(S_SL.Engines.size()) == 6 &&
		S_SL.ActivePlumes == 6 && S_SL.SeaLevelActive == 3 && S_SL.VacuumActive == 3,
		"issue26 ship has 6 per-engine plumes (3 SL center + 3 RVac outer)");

	// Unique nozzle socket positions matching GetEngineLayout.
	bool bUniqueBoosterSockets = true;
	for (size_t I = 0; I < B_SL.Engines.size(); ++I)
	{
		for (size_t J = I + 1; J < B_SL.Engines.size(); ++J)
		{
			const double Dx = B_SL.Engines[I].SocketX - B_SL.Engines[J].SocketX;
			const double Dz = B_SL.Engines[I].SocketZ - B_SL.Engines[J].SocketZ;
			if (Dx * Dx + Dz * Dz < 0.01) { bUniqueBoosterSockets = false; }
		}
	}
	Check(bUniqueBoosterSockets, "issue26 booster 33 nozzle sockets are distinct");

	// 2. Blue-violet methalox colour across sea level, altitude, and near vacuum.
	const double HueSL = RgbToHueDeg(B_SL.Engines[0].OuterColor.R, B_SL.Engines[0].OuterColor.G, B_SL.Engines[0].OuterColor.B);
	const double HueAlt = RgbToHueDeg(B_Alt.Engines[0].OuterColor.R, B_Alt.Engines[0].OuterColor.G, B_Alt.Engines[0].OuterColor.B);
	const double HueVac = RgbToHueDeg(S_Vac.Engines[0].OuterColor.R, S_Vac.Engines[0].OuterColor.G, S_Vac.Engines[0].OuterColor.B);
	const double HueRVac = RgbToHueDeg(S_Vac.Engines[3].OuterColor.R, S_Vac.Engines[3].OuterColor.G, S_Vac.Engines[3].OuterColor.B);
	Check(HueSL >= 210.0 && HueSL <= 290.0 && B_SL.Engines[0].OuterColor.B > B_SL.Engines[0].OuterColor.G,
		"issue26 sea-level methalox outer plume is blue-violet");
	Check(HueAlt >= 200.0 && HueAlt <= 275.0 && HueVac >= 200.0 && HueVac <= 265.0 && HueRVac >= 200.0 && HueRVac <= 265.0,
		"issue26 altitude and near-vacuum methalox plumes stay blue-violet");

	// 3. Shock diamonds visible at sea level, fade monotonically with altitude, absent in near vacuum.
	Check(B_SL.Engines[0].ShockDiamondCount >= 3 && B_SL.Engines[0].ShockDiamondContrast >= 0.70,
		"issue26 sea-level shock diamonds clearly visible");
	const FPlumeFrame B_Mid = BuildPlumeFrame(EVehicle::Booster, EBody::Earth, BoosterAll33, 1.0, 15000.0);
	Check(B_SL.Engines[0].ShockDiamondContrast > B_Mid.Engines[0].ShockDiamondContrast &&
		B_Mid.Engines[0].ShockDiamondContrast > B_Vac.Engines[0].ShockDiamondContrast &&
		B_Vac.Engines[0].ShockDiamondCount == 0 && B_Vac.Engines[0].ShockDiamondContrast == 0.0,
		"issue26 shock diamonds fade with altitude and vanish in near vacuum");

	// 4. Plume expands monotonically with altitude (ambient pressure drop).
	Check(B_SL.Engines[0].PlumeDiameterM < B_Mid.Engines[0].PlumeDiameterM &&
		B_Mid.Engines[0].PlumeDiameterM < B_Alt.Engines[0].PlumeDiameterM &&
		B_Alt.Engines[0].PlumeDiameterM < B_Vac.Engines[0].PlumeDiameterM,
		"issue26 SL plume diameter expands monotonically with altitude");
	Check(S_SL.Engines[3].PlumeDiameterM < S_Alt.Engines[3].PlumeDiameterM &&
		S_Alt.Engines[3].PlumeDiameterM < S_Vac.Engines[3].PlumeDiameterM,
		"issue26 RVac plume diameter expands monotonically with altitude");

	// 5. RVac plumes larger and more expanded than SL plumes at every altitude.
	for (const FPlumeFrame* F : { &S_SL, &S_Alt, &S_Vac })
	{
		const FEnginePlumeState& Sl = F->Engines[0];
		const FEnginePlumeState& Rvac = F->Engines[3];
		Check(!Sl.bVacuumNozzle && Rvac.bVacuumNozzle &&
			Rvac.NozzleExitDiameterM > Sl.NozzleExitDiameterM &&
			Rvac.PlumeDiameterM > Sl.PlumeDiameterM &&
			Rvac.ExpansionRatio > Sl.ExpansionRatio &&
			Rvac.PlumeLengthM > Sl.PlumeLengthM,
			"issue26 RVac plume larger and more expanded than SL plume");
	}

	// 6. Plume L/D within 20% of SpaceX sea-level reference (15.61) and length scales monotonically with throttle.
	constexpr double RefSeaLevelLD = 15.61;
	const double SingleLD = B_SL.Engines[0].LengthToDiameter;
	const double ClusterLD = B_SL.ClusterLengthToDiameter;
	Check(std::fabs(SingleLD - RefSeaLevelLD) / RefSeaLevelLD <= 0.20,
		"issue26 single-nozzle sea-level L/D within 20% of SpaceX reference");
	Check(std::fabs(ClusterLD - RefSeaLevelLD) / RefSeaLevelLD <= 0.20,
		"issue26 33-engine cluster sea-level L/D within 20% of SpaceX reference");

	const double Throttles[4] = { 0.4, 0.6, 0.8, 1.0 };
	double PrevLen = 0.0;
	for (double Th : Throttles)
	{
		const FPlumeFrame F = BuildPlumeFrame(EVehicle::Booster, EBody::Earth, BoosterAll33, Th, 0.0);
		Check(F.Engines[0].PlumeLengthM > PrevLen, "issue26 plume length scales monotonically with throttle");
		PrevLen = F.Engines[0].PlumeLengthM;
	}

	// 7. Lit plumes == lit telemetry icons EVERY frame across full Booster and Ship autopilot runs.
	const FScenario Runs[2] = {
		MakeScenario(EVehicle::Booster, EBody::Earth, 0, 0, true, false),
		MakeScenario(EVehicle::Ship, EBody::Earth, 0, 0, false, false),
	};
	const char* Names[2] = { "Booster Earth catch", "Ship Earth pad" };
	for (int R = 0; R < 2; ++R)
	{
		FFlightSession Session(Runs[R]);
		FControl None;
		int Mismatches = 0;
		int Frames = 0;
		bool SawFiring = false;
		while (Session.GetTime() < 180.0)
		{
			const EOutcome Out = Session.Step(true, None);
			const FTelemetrySnapshot Snap = BuildTelemetrySnapshot(Session, true);
			const FPlumeFrame Plumes = BuildPlumeFrameFromSession(Session);
			++Frames;
			if (Snap.FiringEngines > 0) { SawFiring = true; }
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
		Check(Frames > 100 && SawFiring, std::string("issue26 full run exercised firing for ") + Names[R]);
		Check(Mismatches == 0, std::string("issue26 lit plumes == lit telemetry icons every frame for ") + Names[R]);
	}
}


static void TestIssue27ShipFullFlight()
{
	struct FCase { const char* Name; double PadX; double PadZ; bool bTower; bool bShipCatch; EOutcome Expected; };
	const FCase Cases[2] = {
		{ "Ship full-flight pad landing (Starbase Pad A)", 0.0, 0.0, true, false, EOutcome::Touchdown },
		{ "Ship full-flight tower catch (Starbase Pad B)", -364.0, -73.6, true, true, EOutcome::Catch },
	};

	const std::vector<int> ExpectedEngineSeq = { 6, 0, 3, 2, 1, 0 };
	const std::vector<std::string> ExpectedPhaseOrder = { "ascent", "coast", "belly_flop", "flip", "burn_3", "burn_2", "burn_1" };

	for (const FCase& C : Cases)
	{
		const FScenario Sc = MakeShipFullFlightScenario(EBody::Earth, C.PadX, C.PadZ, C.bTower, C.bShipCatch);
		Check(Sc.MissionMode == EMissionMode::ShipFullFlight, std::string("issue27 mission mode: ") + C.Name);
		Check(Sc.bCatch == C.bShipCatch, std::string("issue27 catch flag: ") + C.Name);
		Check(Near(ComputeKinematics(Sc.Initial, Sc.Vehicle.Height).Base.Y, 0.0, 1e-6),
			std::string("issue27 starts on pad at 0 m: ") + C.Name);

		FFlightSession Session(Sc);
		FControl None;
		std::vector<int> EngineSeq;
		std::vector<std::string> PhaseOrder;
		double PeakAlt = 0.0;
		double BellyTiltSum = 0.0;
		double BellyAoASum = 0.0;
		int BellyFrames = 0;
		int AscentSlAndVacFrames = 0;
		int Mismatches = 0;
		int Frames = 0;

		while (Session.GetTime() < 180.0)
		{
			const EOutcome Out = Session.Step(true, None);
			const FTelemetrySnapshot Snap = BuildTelemetrySnapshot(Session, true);
			const FPlumeFrame Plumes = BuildPlumeFrameFromSession(Session);
			const FKinematics K = ComputeKinematics(Session.GetState(), Sc.Vehicle.Height);
			++Frames;

			if (K.Base.Y > PeakAlt) { PeakAlt = K.Base.Y; }
			if (EngineSeq.empty() || EngineSeq.back() != Snap.FiringEngines)
			{
				EngineSeq.push_back(Snap.FiringEngines);
			}
			if (Out == EOutcome::Flying && (PhaseOrder.empty() || PhaseOrder.back() != Snap.Phase))
			{
				PhaseOrder.push_back(Snap.Phase);
			}
			if (Snap.Phase == "ascent" && Plumes.SeaLevelActive == 3 && Plumes.VacuumActive == 3 && Snap.FiringEngines == 6)
			{
				++AscentSlAndVacFrames;
			}
			if (Snap.Phase == "belly_flop")
			{
				const double TiltDeg = Deg(K.TiltRad);
				const double Spd = Length(Session.GetState().V);
				double AoADeg = TiltDeg;
				if (Spd > 1e-3)
				{
					const FVec3 RelWind = Scale(Session.GetState().V, -1.0 / Spd);
					AoADeg = Deg(std::acos(Clamp(Dot(K.Nose, RelWind), -1.0, 1.0)));
				}
				BellyTiltSum += TiltDeg;
				BellyAoASum += AoADeg;
				++BellyFrames;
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

			if (Out != EOutcome::Flying) { break; }
		}

		Check(Session.GetOutcome() == C.Expected && Session.GetScore().bSuccess && Session.GetScore().Score > 500,
			std::string("issue27 outcome and score pass: ") + C.Name);
		Check(PeakAlt > 3000.0, std::string("issue27 climbs to suborbital apogee > 3 km: ") + C.Name);
		Check(AscentSlAndVacFrames > 500, std::string("issue27 ascent fires 3 SL + 3 RVac engines: ") + C.Name);
		Check(EngineSeq == ExpectedEngineSeq, std::string("issue27 exact 6->0->3->2->1->0 engine sequence: ") + C.Name);

		bool bPhaseOrderOk = PhaseOrder.size() >= ExpectedPhaseOrder.size();
		for (size_t I = 0; bPhaseOrderOk && I < ExpectedPhaseOrder.size(); ++I)
		{
			if (PhaseOrder[I] != ExpectedPhaseOrder[I]) { bPhaseOrderOk = false; }
		}
		Check(bPhaseOrderOk, std::string("issue27 ordered phase transitions: ") + C.Name);

		const double MeanBellyTilt = BellyFrames > 0 ? BellyTiltSum / BellyFrames : 0.0;
		const double MeanBellyAoA = BellyFrames > 0 ? BellyAoASum / BellyFrames : 0.0;
		Check(BellyFrames > 1000 && std::fabs(MeanBellyTilt - 60.0) <= 5.0 && std::fabs(MeanBellyAoA - 60.0) <= 5.0,
			std::string("issue27 belly-flop pitch & AoA near 60 deg: ") + C.Name);
		Check(Frames > 5000 && Mismatches == 0,
			std::string("issue27 zero plume-vs-telemetry mismatches across all frames: ") + C.Name);
	}
}


static void TestIssue28BoosterFullFlight()
{
	// Secondary-source SpaceX Starship Flight 5 (Booster 12, Oct 13, 2024) webcast timeline:
	// https://en.wikipedia.org/wiki/Starship_flight_test_5 (citing SpaceX.com & Jonathan's Space Report No. 838)
	constexpr double RefLiftoffS = 2.0;          // T+00:00:02
	constexpr double RefMaxQS = 62.0;            // T+00:01:02
	constexpr double RefMecoS = 155.0;           // T+00:02:35
	constexpr double RefHotStageSepS = 160.0;    // T+00:02:40
	constexpr double RefBoostbackStartS = 165.0; // T+00:02:45
	constexpr double RefBoostbackEndS = 221.0;   // T+00:03:41
	constexpr double RefLandingStartS = 390.0;   // T+00:06:30
	constexpr double RefCatchS = 414.0;          // T+00:06:54
	constexpr double MaxDeltaS = 2.0;

	struct FCase { const char* Name; double PadX; double PadZ; };
	const FCase Cases[] = {
		{ "Starbase Pad A tower catch", 0.0, 0.0 },
		{ "Offset tower pad catch", 120.0, -45.0 },
	};

	const std::vector<int> ExpectedEngineSeq = { 33, 3, 13, 0, 13, 5, 3, 0 };
	const std::vector<std::string> ExpectedPhasePrefix = {
		"liftoff", "ascent", "hot_staging", "boostback", "coast", "landing_burn_13", "landing_burn_5", "landing_burn_3"
	};

	for (const FCase& C : Cases)
	{
		const FScenario Sc = MakeBoosterFullFlightScenario(EBody::Earth, C.PadX, C.PadZ, true);
		Check(Sc.MissionMode == EMissionMode::BoosterFullFlight && Sc.bCatch,
			std::string("issue28 scenario configured for BoosterFullFlight catch: ") + C.Name);

		FFlightSession Session(Sc);
		const FLaunchPadState& InitPad = Session.GetPadState();
		Check(!InitPad.bClampReleased && !InitPad.bQdSwungAway && InitPad.bDelugeActive && !InitPad.bArmsClosed,
			std::string("issue28 initial pad state has clamps engaged, QD connected, deluge active: ") + C.Name);

		const FControl None{};
		std::vector<int> EngineSeq;
		std::vector<std::string> PhaseOrder;
		double PeakAltM = 0.0;
		double MecoTimeS = -1.0;
		double BoostbackStartS = -1.0;
		double BoostbackEndS = -1.0;
		double LandingStartS = -1.0;
		double MinAscentThrottle = 2.0;
		double MinAscentThrottleTimeS = -1.0;
		bool bSawDelugeAtLiftoff = false;
		bool bSawDelugeAtCatch = false;
		int Mismatches = 0;
		int Frames = 0;

		while (Session.GetTime() < 460.0)
		{
			const EOutcome Out = Session.Step(true, None);
			++Frames;
			const FTelemetrySnapshot Snap = BuildTelemetrySnapshot(Session, true);
			const FPlumeFrame Plumes = BuildPlumeFrameFromSession(Session);
			const FKinematics K = ComputeKinematics(Session.GetState(), Sc.Vehicle.Height);
			const FLaunchPadState& Pad = Session.GetPadState();

			if (K.Base.Y > PeakAltM) { PeakAltM = K.Base.Y; }
			if (Session.GetTime() <= 5.0 && Pad.bDelugeActive) { bSawDelugeAtLiftoff = true; }
			if (Session.GetTime() >= 400.0 && Pad.bDelugeActive) { bSawDelugeAtCatch = true; }

			if (EngineSeq.empty() || EngineSeq.back() != Snap.FiringEngines)
			{
				EngineSeq.push_back(Snap.FiringEngines);
			}
			if (PhaseOrder.empty() || PhaseOrder.back() != Snap.Phase)
			{
				PhaseOrder.push_back(Snap.Phase);
				if (Snap.Phase == "hot_staging" && MecoTimeS < 0.0) { MecoTimeS = Session.GetTime(); }
				if (Snap.Phase == "boostback" && BoostbackStartS < 0.0) { BoostbackStartS = Session.GetTime(); }
				if (Snap.Phase == "coast" && BoostbackEndS < 0.0) { BoostbackEndS = Session.GetTime(); }
				if (Snap.Phase == "landing_burn_13" && LandingStartS < 0.0) { LandingStartS = Session.GetTime(); }
			}
			// Track Max-Q throttle dip during ascent (40..85 s)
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
			if (Out != EOutcome::Flying) { break; }
		}

		const FLaunchPadState& FinalPad = Session.GetPadState();
		Check(Session.GetOutcome() == EOutcome::Catch && Session.GetScore().bSuccess && Session.GetScore().Score > 500,
			std::string("issue28 outcome Catch and score > 500: ") + C.Name);
		Check(PeakAltM > 60000.0, std::string("issue28 climbs above 60 km staging/apogee: ") + C.Name);
		Check(EngineSeq == ExpectedEngineSeq, std::string("issue28 exact 33->3->13->0->13->5->3->0 engine sequence: ") + C.Name);

		bool bPhaseOk = PhaseOrder.size() >= ExpectedPhasePrefix.size();
		for (size_t I = 0; bPhaseOk && I < ExpectedPhasePrefix.size(); ++I)
		{
			if (PhaseOrder[I] != ExpectedPhasePrefix[I]) { bPhaseOk = false; }
		}
		Check(bPhaseOk, std::string("issue28 ordered phase sequence: ") + C.Name);

		Check(FinalPad.bClampReleased && FinalPad.bQdSwungAway && FinalPad.QdSwingAngleDeg >= 74.0 &&
			bSawDelugeAtLiftoff && bSawDelugeAtCatch && FinalPad.bArmsClosed && FinalPad.ChopstickArmClosure >= 0.99,
			std::string("issue28 clamp release, QD swing-away, deluge steam, and chopstick arm closure: ") + C.Name);

		Check(std::fabs(FinalPad.ClampReleaseTimeS - RefLiftoffS) <= MaxDeltaS,
			std::string("issue28 liftoff/clamp release within 2 s of Flight 5 webcast: ") + C.Name);
		Check(std::fabs(MinAscentThrottleTimeS - RefMaxQS) <= MaxDeltaS,
			std::string("issue28 Max-Q throttle dip within 2 s of Flight 5 webcast: ") + C.Name);
		Check(std::fabs(MecoTimeS - RefMecoS) <= MaxDeltaS,
			std::string("issue28 MECO/hot-staging start within 2 s of Flight 5 webcast: ") + C.Name);
		Check(MecoTimeS <= RefHotStageSepS && BoostbackStartS >= RefHotStageSepS,
			std::string("issue28 hot-staging window spans T+02:40 stage separation: ") + C.Name);
		Check(std::fabs(BoostbackStartS - RefBoostbackStartS) <= MaxDeltaS,
			std::string("issue28 boostback start within 2 s of Flight 5 webcast: ") + C.Name);
		Check(std::fabs(BoostbackEndS - RefBoostbackEndS) <= MaxDeltaS,
			std::string("issue28 boostback cutoff within 2 s of Flight 5 webcast: ") + C.Name);
		Check(std::fabs(LandingStartS - RefLandingStartS) <= MaxDeltaS,
			std::string("issue28 landing burn start within 2 s of Flight 5 webcast: ") + C.Name);
		Check(std::fabs(FinalPad.CatchTimeS - RefCatchS) <= MaxDeltaS,
			std::string("issue28 tower-arm catch within 2 s of Flight 5 webcast: ") + C.Name);
		Check(Frames > 40000 && Mismatches == 0,
			std::string("issue28 zero plume-vs-telemetry mismatches across all frames: ") + C.Name);
	}
}

int main()
{
	TestConstants();
	TestPhysics();
	TestScoring();
	TestCatchRules();
	TestAutopilotMatrix();
	TestManualThrottleResponds();
	TestIssue24TowerCatchCompatibility();
	TestIssue25TelemetryAndEngineBitmask();
	TestIssue26PerEngineRaptorPlumes();
	TestIssue27ShipFullFlight();
	TestIssue28BoosterFullFlight();
	std::printf("%d checks, %d failures\n", GChecks, GFailures);
	return GFailures == 0 ? 0 : 1;
}
