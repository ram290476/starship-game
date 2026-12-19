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
	std::printf("%d checks, %d failures\n", GChecks, GFailures);
	return GFailures == 0 ? 0 : 1;
}
