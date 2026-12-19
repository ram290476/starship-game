// Dumps deterministic FlightCore per-frame telemetry logs (JSON lines) for Issue #25 verification
// and preview video rendering. Pure C++17, zero Unreal headers.
#include "FlightCore/FlightCore.h"

#include <cstdio>
#include <string>
#include <vector>

using namespace FlightCore;

static void PrintJsonEscaped(const std::string& S)
{
	std::putchar('"');
	for (char C : S)
	{
		if (C == '"' || C == '\\') { std::putchar('\\'); }
		std::putchar(C);
	}
	std::putchar('"');
}

static void EmitSnapshotLine(const char* RunName, int FrameIdx, const FTelemetrySnapshot& Snap)
{
	const std::vector<FEngineSlot>& Layout = GetEngineLayout(Snap.VehicleId);
	int LitCount = 0;
	for (const FEngineSlot& Slot : Layout)
	{
		if (EngineBrightness(Snap.EngineBitmask, Slot.Index, Snap.Throttle) > 0.0) { ++LitCount; }
	}
	std::printf("{\"run\":\"%s\",\"frame\":%d,\"vehicle\":\"%s\",\"outcome\":\"%s\",\"autopilot\":%s,"
		"\"time_s\":%.6f,\"speed_ms\":%.6f,\"alt_m\":%.6f,\"vs_ms\":%.6f,\"hs_ms\":%.6f,"
		"\"prop_kg\":%.3f,\"prop_t\":%.6f,\"prop_pct\":%.6f,\"throttle\":%.6f,\"throttle_pct\":%.6f,"
		"\"firing_engines\":%d,\"total_engines\":%d,\"lit_icons\":%d,\"bitmask\":%llu,",
		RunName, FrameIdx,
		Snap.VehicleId == EVehicle::Booster ? "booster" : "ship",
		OutcomeName(Snap.Outcome),
		Snap.bAutopilot ? "true" : "false",
		Snap.MissionTimeS, Snap.SpeedMs, Snap.AltitudeM, Snap.VerticalSpeedMs, Snap.HorizontalSpeedMs,
		Snap.PropellantKg, Snap.PropellantTonnes, Snap.PropellantPct, Snap.Throttle, Snap.ThrottlePct,
		Snap.FiringEngines, Snap.TotalEngines, LitCount,
		static_cast<unsigned long long>(Snap.EngineBitmask));
	std::printf("\"time_text\":"); PrintJsonEscaped(Snap.MissionTimeText);
	std::printf(",\"speed_text\":"); PrintJsonEscaped(Snap.SpeedText);
	std::printf(",\"alt_text\":"); PrintJsonEscaped(Snap.AltitudeText);
	std::printf(",\"vs_text\":"); PrintJsonEscaped(Snap.VerticalSpeedText);
	std::printf(",\"hs_text\":"); PrintJsonEscaped(Snap.HorizontalSpeedText);
	std::printf(",\"prop_text\":"); PrintJsonEscaped(Snap.PropellantText);
	std::printf(",\"throttle_text\":"); PrintJsonEscaped(Snap.ThrottleText);
	std::printf(",\"phase_text\":"); PrintJsonEscaped(Snap.PhaseText);
	std::printf(",\"engine_count_text\":"); PrintJsonEscaped(Snap.EngineCountText);
	std::printf("}\n");
}

static void RunScenarioLog(const char* Name, const FScenario& Sc)
{
	FFlightSession Session(Sc);
	const FControl None;
	int Frame = 0;
	while (Session.GetTime() < 180.0)
	{
		const EOutcome Out = Session.Step(true, None);
		const FTelemetrySnapshot Snap = BuildTelemetrySnapshot(Session, true);
		EmitSnapshotLine(Name, Frame++, Snap);
		if (Out != EOutcome::Flying) { break; }
	}
}

int main()
{
	RunScenarioLog("booster_earth_catch", MakeScenario(EVehicle::Booster, EBody::Earth, 0.0, 0.0, true, false));
	RunScenarioLog("ship_earth_pad", MakeScenario(EVehicle::Ship, EBody::Earth, 0.0, 0.0, false, false));
	RunScenarioLog("ship_earth_catch", MakeScenario(EVehicle::Ship, EBody::Earth, 0.0, 0.0, true, true));
	return 0;
}
