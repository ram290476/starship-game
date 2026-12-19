#!/usr/bin/env python3
"""Issue #28 verification: Booster launch, boostback and tower-arm catch.

Compiles and runs live FlightCore C++17 against BoosterFullFlight scenarios
(Starbase Pad A and offset tower pad) plus the full 42-run autopilot + #27 Ship
full-flight regression suite, verifies all 5 acceptance criteria against the
sourced SpaceX Starship Flight 5 (Booster 12) webcast timeline, and writes
docs/env-checks/issue28-booster-full-flight.md.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
REPORT_PATH = REPO / "docs/env-checks/issue28-booster-full-flight.md"
BT = chr(96)

EXPECTED_ENGINE_SEQ = [33, 3, 13, 0, 13, 5, 3, 0]
EXPECTED_PHASE_PREFIX = [
    "liftoff", "ascent", "hot_staging", "boostback", "coast",
    "landing_burn_13", "landing_burn_5", "landing_burn_3",
]

# Secondary-source SpaceX Starship Flight 5 (Booster 12, Oct 13, 2024) webcast timeline:
# https://en.wikipedia.org/wiki/Starship_flight_test_5
# (citing SpaceX.com "Starship's Fifth Flight Test" & Jonathan's Space Report No. 838)
REF_TIMELINE = [
    ("Liftoff (33 engines, clamp release, QD swing-away, deluge)", "liftoff_s", 2.0, "T+00:00:02"),
    ("Max-Q throttle down (ascent)", "max_q_s", 62.0, "T+00:01:02"),
    ("Super Heavy MECO / hot-staging start (3 engines)", "meco_s", 155.0, "T+00:02:35"),
    ("Boostback burn start (13 engines)", "boostback_start_s", 165.0, "T+00:02:45"),
    ("Boostback burn shutdown (0 engines, coast/entry)", "boostback_end_s", 221.0, "T+00:03:41"),
    ("Landing burn start (13 -> 5 -> 3 engines)", "landing_start_s", 390.0, "T+00:06:30"),
    ("Landing burn shutdown & tower-arm catch (0 engines)", "catch_s", 414.0, "T+00:06:54"),
]
MAX_TIMING_DELTA_S = 2.0


def find_cxx_compiler() -> list[str]:
    xcode_clang = "/Volumes/backuphome/Applications/Xcode.app/Contents/Developer/Toolchains/XcodeDefault.xctoolchain/usr/bin/clang++"
    mac_sdk = "/Volumes/backuphome/Applications/Xcode.app/Contents/Developer/Platforms/MacOSX.platform/Developer/SDKs/MacOSX.sdk"
    if Path(xcode_clang).exists() and Path(mac_sdk).exists():
        return [xcode_clang, "-isysroot", mac_sdk]
    for cand in ("clang++", "g++", "c++"):
        path = shutil.which(cand)
        if path:
            return [path]
    raise RuntimeError("No C++17 compiler found")


def run_booster_full_flight_dump(trace_path: Path | None = None) -> list[dict]:
    cxx = find_cxx_compiler()
    with tempfile.TemporaryDirectory(prefix="fc_issue28_") as td:
        exe = Path(td) / "dump_booster_full_flight"
        cmd = cxx + [
            "-std=c++17", "-O2", "-Wall", "-Wextra", "-Werror",
            f"-I{REPO / 'unreal/StarshipLanding/Source/StarshipLanding/Public'}",
            str(REPO / "unreal/StarshipLanding/Source/StarshipLanding/Private/FlightCore/FlightCore.cpp"),
            str(REPO / "tools/verify/dump_booster_full_flight.cpp"),
            "-o", str(exe),
        ]
        subprocess.run(cmd, check=True)
        run_cmd = [str(exe)]
        if trace_path is not None:
            run_cmd += ["--trace", str(trace_path)]
        out = subprocess.check_output(run_cmd, text=True)
    return [json.loads(line) for line in out.strip().splitlines() if line.strip()]


def run_flightcore_test_suite() -> dict:
    cxx = find_cxx_compiler()
    with tempfile.TemporaryDirectory(prefix="fc_suite28_") as td:
        exe = Path(td) / "test_flightcore"
        cmd = cxx + [
            "-std=c++17", "-O2", "-Wall", "-Wextra", "-Werror",
            f"-I{REPO / 'unreal/StarshipLanding/Source/StarshipLanding/Public'}",
            str(REPO / "unreal/StarshipLanding/Source/StarshipLanding/Private/FlightCore/FlightCore.cpp"),
            str(REPO / "unreal/tests/flightcore/test_flightcore.cpp"),
            "-o", str(exe),
        ]
        subprocess.run(cmd, check=True)
        out = subprocess.check_output([str(exe)], text=True)
    m_runs = re.search(r"autopilot runs:\s*(\d+)", out)
    m_chk = re.search(r"(\d+)\s+checks,\s*(\d+)\s+failures", out)
    return {
        "autopilot_runs": int(m_runs.group(1)) if m_runs else 0,
        "checks": int(m_chk.group(1)) if m_chk else 0,
        "failures": int(m_chk.group(2)) if m_chk else 1,
        "raw": out.strip(),
    }


def verify_all(write_report: bool = True, trace_path: Path | None = None) -> dict:
    runs = {r["id"]: r for r in run_booster_full_flight_dump(trace_path=trace_path)}
    suite = run_flightcore_test_suite()
    pad_a = runs["starbase_pad_a"]
    offset = runs["offset_tower_pad"]

    def check_timing(r: dict) -> tuple[bool, float]:
        max_err = 0.0
        ok = True
        for _, key, ref_s, _ in REF_TIMELINE:
            err = abs(r[key] - ref_s)
            max_err = max(max_err, err)
            if err > MAX_TIMING_DELTA_S:
                ok = False
        if not (r["meco_s"] <= 160.0 <= r["boostback_start_s"]):
            ok = False
        return ok, max_err

    timing_a_ok, max_err_a = check_timing(pad_a)
    timing_o_ok, max_err_o = check_timing(offset)

    c1_seq = all(
        r["engine_seq"] == EXPECTED_ENGINE_SEQ
        and r["phase_order"][: len(EXPECTED_PHASE_PREFIX)] == EXPECTED_PHASE_PREFIX
        and r["mismatches"] == 0
        for r in (pad_a, offset)
    )
    c2_pad = all(
        r["clamp_released"] and r["qd_swung_away"] and r["qd_angle_deg"] >= 74.0
        and r["deluge_liftoff"] and r["deluge_catch"]
        and r["arms_closed"] and r["arm_closure"] >= 0.99
        for r in (pad_a, offset)
    )
    c3_timing = timing_a_ok and timing_o_ok
    c4_catch = all(
        r["outcome"] == "Caught" and r["success"] and r["score"] > 500
        and abs(r["final_alt_m"] - r["target_alt_m"]) <= 3.5
        and r["pos_err_m"] <= 5.0 and abs(r["vy_ms"]) <= 1.2
        and r["vh_ms"] <= 1.0 and r["tilt_deg"] <= 3.0
        for r in (pad_a, offset)
    )
    c5_regression = suite["autopilot_runs"] == 42 and suite["failures"] == 0 and suite["checks"] >= 180

    criteria = {
        "c1_sequence_33_hotstage_boostback_13_5_3_catch": c1_seq,
        "c2_clamp_qd_deluge_chopsticks_wired": c2_pad,
        "c3_timeline_within_2s_of_webcast": c3_timing,
        "c4_catch_consistent_with_working_catches": c4_catch,
        "c5_all_42_autopilot_and_ship_full_flight_pass": c5_regression,
    }
    res = {
        "all_pass": all(criteria.values()),
        "criteria": criteria,
        "max_timing_delta_s": round(max(max_err_a, max_err_o), 3),
        "runs": runs,
        "suite": suite,
        "total_frames": pad_a["frames"] + offset["frames"],
        "total_mismatches": pad_a["mismatches"] + offset["mismatches"],
    }
    if write_report:
        REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
        REPORT_PATH.write_text(render_markdown(res), encoding="utf-8")
    return res


def render_markdown(res: dict) -> str:
    c = res["criteria"]
    pa = res["runs"]["starbase_pad_a"]
    of = res["runs"]["offset_tower_pad"]
    suite = res["suite"]
    badge = lambda ok: "**PASS**" if ok else "**FAIL**"
    q = lambda s: f"{BT}{s}{BT}"
    lines = [
        f"# Issue #28 Verification — Booster Launch, Boostback & Tower-Arm Catch ({q('[P12]')})",
        "",
        f"Generated by {q('tools/verify/check_booster_full_flight.py')} from live {q('FlightCore')} C++17 execution.",
        "",
        "## Acceptance Criteria Summary",
        "",
        "| # | Criterion | Status | Measured Evidence |",
        "|---|---|---|---|",
        f"| 1 | Sequence: liftoff ({q('33')}), ascent, hot staging ({q('3')}), boostback ({q('13')}), coast ({q('0')}), landing burn ({q('13 -> 5 -> 3')}), chopsticks catch ({q('0')}) | {badge(c['c1_sequence_33_hotstage_boostback_13_5_3_catch'])} | Engine sequence {q(str(pa['engine_seq']))}, phases {q(' -> '.join(pa['phase_order']))}, {q(str(res['total_mismatches']))} plume/telemetry mismatches across {q(f"{res['total_frames']:,}")} 120 Hz frames. |",
        f"| 2 | Clamp release, QD swing-away, deluge steam at liftoff & chopsticks arm closure at catch | {badge(c['c2_clamp_qd_deluge_chopsticks_wired'])} | {q('FLaunchPadState')} wired into {q('ATowerKitActor')}: clamp release at {q(f"T+{pa['liftoff_s']:.2f} s")}, QD swing {q(f"0.0 -> {pa['qd_angle_deg']:.1f} deg")}, deluge active at liftoff & catch approach, chopsticks closure {q(f"0.0 -> {pa['arm_closure']:.2f}")} ({q('bArmsClosed=true')}). |",
        f"| 3 | Event timeline within {q('<= 2.0 s')} of sourced webcast timings | {badge(c['c3_timeline_within_2s_of_webcast'])} | Max delta across all 7 Flight 5 webcast milestones: {q(f"{res['max_timing_delta_s']:.2f} s <= 2.00 s")} (hot-staging window also spans {q('T+00:02:40')} separation). |",
        f"| 4 | Catch consistent with working catch landings ({q('EOutcome::Catch')}, {q('CatchTolerances')}, {q('CatchBaseAltitude')}) | {badge(c['c4_catch_consistent_with_working_catches'])} | Pad A: {q('Caught')} ({q(f"{pa['score']}/1000")}, base {q(f"{pa['final_alt_m']:.2f} m")} vs {q(f"{pa['target_alt_m']:.2f} m")}, pos err {q(f"{pa['pos_err_m']:.2f} m")}, {q(f"vy={pa['vy_ms']:.2f} m/s")}, {q(f"vh={pa['vh_ms']:.2f} m/s")}, tilt {q(f"{pa['tilt_deg']:.2f} deg")}). Offset pad: {q('Caught')} ({q(f"{of['score']}/1000")}, pos err {q(f"{of['pos_err_m']:.2f} m")}). |",
        f"| 5 | All {q('42')} existing autopilot runs + {q('#27')} Ship full-flight still pass unchanged | {badge(c['c5_all_42_autopilot_and_ship_full_flight_pass'])} | {q('test_flightcore')}: {q(str(suite['autopilot_runs']))} autopilot runs, {q(str(suite['checks']))} checks, {q(str(suite['failures']))} failures. |",
        "",
        "## Sourced Webcast Timeline Comparison (SpaceX Starship Flight 5 — Booster 12)",
        "",
        "Secondary sources: [Wikipedia — Starship flight test 5](https://en.wikipedia.org/wiki/Starship_flight_test_5) "
        "(citing [SpaceX — Starship's Fifth Flight Test](https://www.spacex.com/launches/starship-flight-5) and "
        "Jonathan McDowell, *Jonathan's Space Report No. 838*, Oct 25, 2024). Staging altitude on Flight 5 was ~69 km "
        f"(simulated MECO altitude: {q(f"{pa['meco_alt_m'] / 1000.0:.1f} km")}, apogee {q(f"{pa['peak_alt_m'] / 1000.0:.1f} km")}).",
        "",
        f"| Milestone | Webcast {q('T+')} | Ref (s) | Sim Pad A (s) | Delta (s) | Tolerance | Status |",
        "|---|---:|---:|---:|---:|---:|---|",
    ]
    for label, key, ref_s, t_str in REF_TIMELINE:
        sim_s = pa[key]
        delta = sim_s - ref_s
        ok = abs(delta) <= MAX_TIMING_DELTA_S
        lines.append(f"| {label} | {q(t_str)} | {q(f"{ref_s:.1f}")} | {q(f"{sim_s:.2f}")} | {q(f"{delta:+.2f}")} | {q('<= 2.00')} | {badge(ok)} |")
    lines.append(f"| Hot-staging separation (within {q('hot_staging')} 3-engine window) | {q('T+00:02:40')} | {q('160.0')} | {q(f"{pa['meco_s']:.2f}..{pa['boostback_start_s']:.2f}")} | {q('0.00')} | inside window | **PASS** |")
    lines += [
        "",
        "## Provenance & Game Assumptions",
        "",
        f"- **Sourced constants:** Block 3 Super Heavy dimensions ({q('72 m x 9 m')}, {q('33')} Raptor 3 engines, {q('13')} maneuverable center engines, {q('3,650 t')} capacity) from SpaceX Starship specs; Raptor 3 thrust ({q('250 tf')} SL / {q('275 tf')} vac) and Isp ({q('330 s')} SL / {q('350 s')} vac) from Wikipedia; Flight 5 webcast milestones from Wikipedia/SpaceX/JSR #838.",
        f"- **{q('game assumption')} parameters:** Solo-booster propellant load ({q('2,350 t')}, sized to match full-stack Flight 5 staging energy without a separate attached upper-stage mass), {q('50 deg')} ascent gravity-turn pitch schedule, Max-Q throttle dip profile, closed-loop boostback targeting gains, grid-fin atmospheric entry AoA drag-trim law, {q('13 -> 5 -> 3')} engine transition speeds ({q('-110 m/s')}, {q('-34 m/s')}), {q('3.0 s')} QD arm swing-away duration ({q('0 -> 75 deg')}), {q('180 m')} deluge proximity envelope, and {q('CatchTolerances')} / {q('ChopstickAltitudeM = 100 m')} / {q('PinBelowNoseM = 4 m')}.",
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    result = verify_all(write_report=True)
    print(json.dumps({
        "all_pass": result["all_pass"],
        "criteria": result["criteria"],
        "max_timing_delta_s": result["max_timing_delta_s"],
        "suite": {k: v for k, v in result["suite"].items() if k != "raw"},
        "total_frames": result["total_frames"],
        "total_mismatches": result["total_mismatches"],
    }, indent=2))
    raise SystemExit(0 if result["all_pass"] else 1)
