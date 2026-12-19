#!/usr/bin/env python3
"""Shared core for the render scenarios' previz and checks (no Unreal needed).

* Flies every scenario in Content/Data/RenderScenarios.json with the real FlightCore/MissionCore C++ (compiled
  from tools/verify/dump_scenario_trace.cpp), on autopilot, as AStarshipPawn does in the game.
* Mirrors AStarshipCinematicCamera: fixed position at pad + cameraOffsetM, aimed at the vehicle centre, focal length
  chosen so the vehicle fills `fill` of the frame height (Super 35 16:9 back, 24.89 x 14.00 mm), clamped to
  24..800 mm (24..200 mm for the low surface shot), eased with a 0.6 s lag like the game's zoom.

Coordinates here are FlightCore metres with the pad (or landing site) at the origin: x east, y up, z south.
RenderScenarios.json camera offsets are Unreal axes (east, south, up) and are swapped on load.
"""
from __future__ import annotations

import json
import math
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CORE = REPO / "unreal/StarshipLanding/Source/StarshipLanding"
SCENARIOS_JSON = REPO / "unreal/StarshipLanding/Content/Data/RenderScenarios.json"
SITES_JSON = REPO / "unreal/StarshipLanding/Content/Data/Sites.json"
DUMPER = REPO / "tools/verify/dump_scenario_trace.cpp"

SENSOR_W_MM = 24.89
SENSOR_H_MM = 14.00
ZOOM_LAG_S = 0.6
MAX_FOCAL = {"ground": 800.0, "tower": 800.0, "surface": 200.0}
EARTH_R = 6371000.0


def load_spec() -> dict:
    return json.loads(SCENARIOS_JSON.read_text(encoding="utf-8"))


def load_sites() -> dict:
    return json.loads(SITES_JSON.read_text(encoding="utf-8"))


# ------------------------------------------------------------------------------------------- site geometry
def _to_local(origin: dict, p: dict) -> tuple[float, float]:
    rad = math.pi / 180
    east = (p["lon"] - origin["lon"]) * rad * math.cos(origin["lat"] * rad) * EARTH_R
    north = (p["lat"] - origin["lat"]) * rad * EARTH_R
    return east, -north


@dataclass
class PadInfo:
    has_tower: bool
    ship_catch: bool
    tower_height_m: float
    tower_offset_fc: tuple[float, float]  # tower centre from the pad, FlightCore (x east, z south)


def pad_info(scenario: dict, sites: dict | None = None) -> PadInfo:
    sites = sites or load_sites()
    opts = scenario["options"]
    site = next(s for s in sites["sites"] if s["id"] == opts["Site"])
    pad = next(p for p in site["pads"] if p["id"] == opts["Pad"])
    tower = pad.get("tower")
    if tower and "position" in tower and "lat" in pad.get("position", {}):
        off = _to_local(pad["position"], tower["position"])
    else:
        off = (0.0, -35.0)
    return PadInfo(
        has_tower=bool(tower),
        ship_catch=bool(tower) and bool(pad.get("shipCatchSource", "")),
        tower_height_m=float(tower.get("heightM", 145.0)) if tower else 0.0,
        tower_offset_fc=off,
    )


def body_of(scenario: dict) -> str:
    return scenario["options"].get("Dest", "earth").lower()


# ------------------------------------------------------------------------------------------- traces
def find_cxx() -> list[str]:
    xcode_clang = "/Volumes/backuphome/Applications/Xcode.app/Contents/Developer/Toolchains/XcodeDefault.xctoolchain/usr/bin/clang++"
    mac_sdk = "/Volumes/backuphome/Applications/Xcode.app/Contents/Developer/Platforms/MacOSX.platform/Developer/SDKs/MacOSX.sdk"
    if Path(xcode_clang).exists() and Path(mac_sdk).exists():
        return [xcode_clang, "-isysroot", mac_sdk]
    for cand in ("clang++", "g++", "c++"):
        path = shutil.which(cand)
        if path:
            return [path]
    raise RuntimeError("No C++17 compiler found")


def build_dumper(out_dir: Path) -> Path:
    exe = out_dir / "dump_scenario_trace"
    cmd = find_cxx() + ["-std=c++17", "-O2", "-Wall", "-Wextra", "-Werror", f"-I{CORE / 'Public'}",
                        str(DUMPER), str(CORE / "Private/FlightCore/FlightCore.cpp"),
                        str(CORE / "Private/FlightCore/MissionCore.cpp"), "-o", str(exe)]
    subprocess.run(cmd, check=True)
    return exe


def dumper_args(scenario: dict, sites: dict | None = None) -> list[str]:
    opts = scenario["options"]
    mission = opts.get("Mission", "descent").lower()
    info = pad_info(scenario, sites)
    flight = "full" if mission == "full" else ("descent" if mission == "descent" else "terminal")
    args = ["--flight", flight, "--vehicle", opts.get("Vehicle", "booster").lower(), "--body", body_of(scenario),
            "--tower", "1" if info.has_tower else "0", "--shipcatch", "1" if info.ship_catch else "0", "--hz", "30"]
    if flight == "terminal":
        args += ["--mission", mission]
    return args


def fly(exe: Path, scenario: dict, sites: dict | None = None) -> list[dict]:
    out = subprocess.check_output([str(exe)] + dumper_args(scenario, sites), text=True)
    return [json.loads(line) for line in out.splitlines() if line.strip()]


def fly_all(spec: dict | None = None) -> dict[str, list[dict]]:
    spec = spec or load_spec()
    sites = load_sites()
    with tempfile.TemporaryDirectory(prefix="render_scenarios_") as td:
        exe = build_dumper(Path(td))
        return {sc["id"]: fly(exe, sc, sites) for sc in spec["scenarios"]}


def flight_end_s(trace: list[dict]) -> float:
    """Time the flight ends (catch or landing); the trace keeps 3 s after it for the hold."""
    for r in trace:
        if r["outcome"] != "Flying":
            return r["t"]
    return trace[-1]["t"]


def sample(trace: list[dict], t: float) -> dict:
    """Linear interpolation of the 30 Hz trace at time t (clamped)."""
    if t <= trace[0]["t"]:
        return trace[0]
    if t >= trace[-1]["t"]:
        return trace[-1]
    lo, hi = 0, len(trace) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if trace[mid]["t"] <= t:
            lo = mid
        else:
            hi = mid
    a, b = trace[lo], trace[hi]
    u = (t - a["t"]) / max(1e-9, b["t"] - a["t"])
    out = dict(a if u < 0.5 else b)
    for k in ("base", "nose", "vel"):
        out[k] = [a[k][i] + (b[k][i] - a[k][i]) * u for i in range(3)]
    for k in ("throttle", "deluge", "chopsticks", "tilt_deg", "prop_kg"):
        out[k] = a[k] + (b[k] - a[k]) * u
    out["t"] = t
    return out


# ------------------------------------------------------------------------------------------- camera
def ue_to_fc(v: list[float]) -> tuple[float, float, float]:
    """Unreal (east, south, up) to FlightCore (east, up, south)."""
    return (float(v[0]), float(v[2]), float(v[1]))


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def norm(a):
    n = math.sqrt(dot(a, a)) or 1.0
    return (a[0] / n, a[1] / n, a[2] / n)


def vehicle_center(rec: dict) -> tuple[float, float, float]:
    b, n = rec["base"], rec["nose"]
    return ((b[0] + n[0]) / 2, (b[1] + n[1]) / 2, (b[2] + n[2]) / 2)


@dataclass
class CameraFrame:
    pos: tuple[float, float, float]
    forward: tuple[float, float, float]
    right: tuple[float, float, float]
    up: tuple[float, float, float]
    focal_mm: float

    def focal_px(self, width_px: int) -> float:
        return width_px * self.focal_mm / SENSOR_W_MM

    def project(self, p, width_px: int, height_px: int):
        """Pixel (u, v, depth); depth <= 0 means behind the camera."""
        d = sub(p, self.pos)
        z = dot(d, self.forward)
        if z <= 0.05:
            return None
        f = self.focal_px(width_px)
        return (width_px / 2 + f * dot(d, self.right) / z, height_px / 2 - f * dot(d, self.up) / z, z)


def wanted_focal(shot: dict, cam_pos, rec: dict) -> float:
    aim = vehicle_center(rec)
    dist = math.sqrt(dot(sub(aim, cam_pos), sub(aim, cam_pos)))
    visible = rec["height_m"] / max(0.05, float(shot.get("fill", 0.35)))
    focal = SENSOR_H_MM * dist / max(0.01, visible)
    return min(max(focal, 24.0), MAX_FOCAL[shot["shot"]])


def camera_track(shot: dict, trace: list[dict], fps: int) -> list[tuple[dict, CameraFrame]]:
    """(flight sample, camera) for every output frame of a shot, as AStarshipCinematicCamera::Tick would set it."""
    cam_pos = ue_to_fc(shot["cameraOffsetM"])
    frames = []
    smoothed = 0.0
    n = int(round(float(shot["durationS"]) * fps))
    dt = 1.0 / fps
    for i in range(n):
        rec = sample(trace, float(shot["startAtS"]) + i * dt)
        aim = vehicle_center(rec)
        fwd = norm(sub(aim, cam_pos))
        right = norm(cross(fwd, (0.0, 1.0, 0.0)))
        up = cross(right, fwd)
        want = wanted_focal(shot, cam_pos, rec)
        if smoothed <= 0:
            smoothed = want
        else:  # FMath::FInterpTo with speed 1 / ZoomLagS
            smoothed += (want - smoothed) * min(1.0, dt / ZOOM_LAG_S)
        frames.append((rec, CameraFrame(cam_pos, fwd, right, up, smoothed)))
    return frames


def vehicle_screen_fraction(rec: dict, cam: CameraFrame, w: int = 1920, h: int = 1080) -> tuple[float, bool]:
    """Fraction of frame height the vehicle spans, and whether both ends are inside the frame."""
    b = cam.project(tuple(rec["base"]), w, h)
    n = cam.project(tuple(rec["nose"]), w, h)
    if not b or not n:
        return 0.0, False
    frac = math.hypot(n[0] - b[0], n[1] - b[1]) / h
    inside = all(0 <= p[0] <= w and 0 <= p[1] <= h for p in (b, n))
    return frac, inside
