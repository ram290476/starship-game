#!/usr/bin/env python3
"""Render the common Starship scenarios (Content/Data/RenderScenarios.json) with Movie Render Queue.

Engine-independent planner and runner. On the Mac mini it:
  1. runs tools/unreal/setup_render_scenarios.py inside the editor once (creates one empty Level Sequence per
     shot and one Movie Render Queue config per preset, and lists which levels are built);
  2. renders every shot as its own command-line Movie Render Queue run: the level opens with the game's own URL
     options (?Site ?Pad ?Vehicle ?Mission ... ?StartAt ?Shot ?CamOffset ?Sync=seq), the flight follows the Level
     Sequence clock, and the cinematic camera tracks the vehicle;
  3. encodes each shot's PNG frames with ffmpeg and joins the shots into one film per scenario, plus a contact sheet.

Usage (from the repository root):
  python3 tools/unreal/render_scenarios.py plan [--preset preview] [--only id,id]
  python3 tools/unreal/render_scenarios.py setup                       # step 1
  python3 tools/unreal/render_scenarios.py render [--preset preview] [--only id,id] [--skip-existing]
  python3 tools/unreal/render_scenarios.py encode [--preset preview] [--only id,id]
  python3 tools/unreal/render_scenarios.py all [--preset preview] [--only id,id]   # setup + render + encode
Or simply: zsh tools/mac/render_scenarios.sh [preview|final|film|uhd] [id,id]

Environment: UE_ROOT (default /Volumes/backuphome/EpicGames/UE_5.9), RENDER_OUT (default
/Volumes/backuphome/starship/refs/video/renders), FFMPEG (default ffmpeg).
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PROJECT_DIR = REPO / "unreal/StarshipLanding"
UPROJECT = PROJECT_DIR / "StarshipLanding.uproject"
SCENARIOS_JSON = PROJECT_DIR / "Content/Data/RenderScenarios.json"
SITES_JSON = PROJECT_DIR / "Content/Data/Sites.json"
SETUP_SCRIPT = REPO / "tools/unreal/setup_render_scenarios.py"

MAPS_FOLDER = "/Game/Maps/"
FALLBACK_MAP = "/Engine/Maps/Entry"  # same fallback as AStarshipGameMode::FallbackMap
RENDER_PKG = "/Game/Cinematics/Render"
SEQUENCE_PREFIX = "LS_Render_"  # AStarshipPawn::Tick syncs the flight only to sequences with this prefix
SHOT_PRESETS = ("ground", "tower", "surface")
DEFAULT_UE_ROOT = "/Volumes/backuphome/EpicGames/UE_5.9"
DEFAULT_OUT = "/Volumes/backuphome/starship/refs/video/renders"
# Written by setup_render_scenarios.py inside the editor: which levels exist.
LEVELS_REPORT = PROJECT_DIR / "Saved/RenderScenarios/levels.json"


# --------------------------------------------------------------------------------------------- data
def load_spec(path: Path = SCENARIOS_JSON) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def select(spec: dict, only: str | None) -> list[dict]:
    if not only:
        return list(spec["scenarios"])
    want = [s.strip() for s in only.split(",") if s.strip()]
    known = {s["id"] for s in spec["scenarios"]}
    unknown = [w for w in want if w not in known]
    if unknown:
        raise SystemExit(f"unknown scenario(s): {', '.join(unknown)}; known: {', '.join(sorted(known))}")
    return [s for s in spec["scenarios"] if s["id"] in want]


def expected_level(scenario: dict, sites: dict | None = None) -> str:
    """The level AStarshipGameMode::Fly would open: the launch site's on Earth, else the destination's."""
    sites = sites or json.loads(SITES_JSON.read_text(encoding="utf-8"))
    dest = scenario["options"].get("Dest", "earth").lower()
    if dest == "earth":
        site = next(s for s in sites["sites"] if s["id"] == scenario["options"]["Site"])
        return site["level"]
    d = next(d for d in sites["destinations"] if d["body"] == dest)
    return d["level"]


def sequence_name(scenario: dict, shot: dict) -> str:
    return f"{SEQUENCE_PREFIX}{scenario['id']}__{shot['id']}"


def sequence_path(scenario: dict, shot: dict) -> str:
    return f"{RENDER_PKG}/{sequence_name(scenario, shot)}"


def config_name(preset: str) -> str:
    return f"MRQ_Starship_{preset}"


def config_path(preset: str) -> str:
    return f"{RENDER_PKG}/{config_name(preset)}"


def frames_dir(preset: str, scenario: dict, shot: dict) -> Path:
    """Where the Movie Render Queue config writes PNGs (see setup_render_scenarios.configure_output)."""
    return PROJECT_DIR / "Saved/MovieRenders" / preset / sequence_name(scenario, shot)


def frame_count(spec: dict, shot: dict) -> int:
    return int(round(float(shot["durationS"]) * int(spec["fps"])))


def fmt_num(v: float) -> str:
    s = f"{float(v):.3f}".rstrip("0").rstrip(".")
    return s if s not in ("-0", "") else "0"


def map_path(scenario: dict, built_levels: set[str] | None = None) -> str:
    level = scenario["level"]
    if built_levels is not None and level not in built_levels:
        return FALLBACK_MAP
    return MAPS_FOLDER + level


def shot_options(spec: dict, scenario: dict, shot: dict, preset: str) -> str:
    """The game's URL options for one shot, as parsed by AStarshipGameMode::InitGame ("?Site=starbase?Pad=B...")."""
    opts = dict(scenario["options"])
    quality = spec["presets"][preset].get("quality", "cine")
    opts.update({"Cam": "cine", "Hud": "0", "Sync": "seq", "Quality": quality})
    if scenario.get("skipTimeline"):
        opts["SkipTimeline"] = "1"
    if float(shot.get("startAtS", 0)) > 0:
        opts["StartAt"] = fmt_num(shot["startAtS"])
    opts["Shot"] = shot["shot"]
    opts["CamOffset"] = ",".join(fmt_num(v) for v in shot["cameraOffsetM"])
    if shot.get("fill"):
        opts["Fill"] = fmt_num(shot["fill"])
    # Camera options from Ram's launch and catch references (read by AStarshipGameMode::InitGame).
    if shot.get("aim") and shot["aim"] != "center":
        opts["Aim"] = str(shot["aim"])
    if shot.get("focalMm"):
        opts["Focal"] = fmt_num(shot["focalMm"])
    if shot.get("dollyMs"):
        opts["Dolly"] = ",".join(fmt_num(v) for v in shot["dollyMs"])
    if shot.get("fStop"):
        opts["FStop"] = fmt_num(shot["fStop"])
    if shot.get("shake"):
        opts["Shake"] = fmt_num(shot["shake"])
    if shot.get("slowmo") and float(shot["slowmo"]) != 1.0:
        opts["Slowmo"] = fmt_num(shot["slowmo"])
    if shot.get("clock"):
        opts["Clock"] = "1"
    return "".join(f"?{k}={v}" for k, v in opts.items())


def level_url(spec: dict, scenario: dict, shot: dict, preset: str, built_levels: set[str] | None = None) -> str:
    """Map path plus the shot's options."""
    return map_path(scenario, built_levels) + shot_options(spec, scenario, shot, preset)


def ue_root() -> Path:
    return Path(os.environ.get("UE_ROOT", DEFAULT_UE_ROOT))


def editor_binary(cmd: bool = False) -> Path:
    """UnrealEditor (renders need the GPU, so the game runs from the full editor binary) or UnrealEditor-Cmd."""
    root = ue_root() / "Engine/Binaries"
    if sys.platform == "darwin":
        return root / "Mac" / ("UnrealEditor-Cmd" if cmd else "UnrealEditor.app/Contents/MacOS/UnrealEditor")
    if sys.platform.startswith("win"):
        return root / "Win64" / ("UnrealEditor-Cmd.exe" if cmd else "UnrealEditor.exe")
    return root / "Linux" / ("UnrealEditor-Cmd" if cmd else "UnrealEditor")


def render_command(spec: dict, scenario: dict, shot: dict, preset: str, built_levels: set[str] | None = None) -> list[str]:
    """One command-line Movie Render Queue run (Epic: 'Command Line Rendering' with -LevelSequence/-MoviePipelineConfig)."""
    w, h = spec["presets"][preset]["resolution"]
    return [
        str(editor_binary()),
        str(UPROJECT),
        level_url(spec, scenario, shot, preset, built_levels),
        "-game",
        # Also on the command line, so the options survive if Movie Render Queue reloads the map.
        f"-StarshipOptions={shot_options(spec, scenario, shot, preset)}",
        f"-LevelSequence={sequence_path(scenario, shot)}",
        f"-MoviePipelineConfig={config_path(preset)}",
        "-windowed",
        f"-ResX={w}",
        f"-ResY={h}",
        "-NoLoadingScreen",
        "-NoSplash",
        "-Unattended",
        "-log",
        "-StdOut",
        "-allowStdOutLogVerbosity",
    ]


def setup_command() -> list[str]:
    return [str(editor_binary(cmd=True)), str(UPROJECT), f"-ExecutePythonScript={SETUP_SCRIPT}",
            "-unattended", "-nosplash", "-AllowCommandletRendering"]


def read_built_levels() -> set[str] | None:
    if not LEVELS_REPORT.exists():
        return None
    data = json.loads(LEVELS_REPORT.read_text(encoding="utf-8"))
    return {name for name, ok in data.get("levels", {}).items() if ok}


# --------------------------------------------------------------------------------------------- steps
def cmd_plan(args) -> int:
    spec = load_spec()
    built = read_built_levels()
    for sc in select(spec, args.only):
        print(f"# {sc['id']}: {sc['title']} [{sc['status']}]")
        for shot in sc["shots"]:
            print(f"#   {shot['id']}: {shot['shot']} shot, T+{fmt_num(shot['startAtS'])} s for {fmt_num(shot['durationS'])} s,"
                  f" {frame_count(spec, shot)} frames -> {frames_dir(args.preset, sc, shot)}")
            print("   " + " ".join(_quote(a) for a in render_command(spec, sc, shot, args.preset, built)))
    return 0


def _quote(a: str) -> str:
    return f'"{a}"' if any(c in a for c in " ?") else a


def cmd_setup(args) -> int:
    exe = editor_binary(cmd=True)
    if not exe.exists():
        raise SystemExit(f"Unreal not found at {exe} (set UE_ROOT)")
    print("Creating render sequences and Movie Render Queue configs in the editor ...", flush=True)
    return subprocess.call(setup_command())


def cmd_render(args) -> int:
    spec = load_spec()
    built = read_built_levels()
    if built is None:
        print("No levels report yet; run 'setup' first. Rendering on the levels as named.", file=sys.stderr)
    failures = 0
    for sc in select(spec, args.only):
        if built is not None and sc["level"] not in built:
            print(f"! {sc['id']}: level {sc['level']} is not built yet; this shot uses flat ground ({FALLBACK_MAP}).")
        for shot in sc["shots"]:
            out = frames_dir(args.preset, sc, shot)
            want = frame_count(spec, shot)
            if args.skip_existing and out.is_dir() and len(list(out.glob("*.png"))) >= want:
                print(f"= {sc['id']}/{shot['id']}: {want} frames already rendered")
                continue
            if out.is_dir():
                shutil.rmtree(out)
            cmd = render_command(spec, sc, shot, args.preset, built)
            print(f"> {sc['id']}/{shot['id']} ({want} frames, {args.preset})", flush=True)
            rc = subprocess.call(cmd)
            got = len(list(out.glob("*.png"))) if out.is_dir() else 0
            if rc != 0 or got < want:
                failures += 1
                print(f"! {sc['id']}/{shot['id']}: exit {rc}, {got}/{want} frames in {out}", file=sys.stderr)
    return 1 if failures else 0


def ffmpeg() -> str:
    return os.environ.get("FFMPEG", "ffmpeg")


def encode_shot(frames: Path, fps: int, out_mp4: Path) -> None:
    pngs = sorted(frames.glob("*.png"))
    if not pngs:
        raise FileNotFoundError(f"no PNG frames in {frames}")
    lst = frames / "_frames.txt"
    lst.write_text("".join(f"file '{p.name}'\nduration {1.0 / fps:.6f}\n" for p in pngs), encoding="utf-8")
    subprocess.check_call([ffmpeg(), "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                           "-r", str(fps), "-c:v", "libx264", "-preset", "slow", "-crf", "16",
                           "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out_mp4)])


def join_shots(parts: list[Path], out_mp4: Path) -> None:
    lst = out_mp4.with_suffix(".txt")
    lst.write_text("".join(f"file '{p.resolve()}'\n" for p in parts), encoding="utf-8")
    subprocess.check_call([ffmpeg(), "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                           "-c", "copy", "-movflags", "+faststart", str(out_mp4)])
    lst.unlink()


def prores_master(src_mp4: Path, out_mov: Path) -> None:
    subprocess.check_call([ffmpeg(), "-y", "-loglevel", "error", "-i", str(src_mp4), "-c:v", "prores_ks",
                           "-profile:v", "3", "-pix_fmt", "yuv422p10le", str(out_mov)])


def contact_sheet(film: Path, out_png: Path, n: int = 12) -> None:
    subprocess.check_call([ffmpeg(), "-y", "-loglevel", "error", "-i", str(film), "-vf",
                           f"thumbnail=60,scale=480:-1,tile=4x{(n + 3) // 4}", "-frames:v", "1", str(out_png)])


def cmd_encode(args) -> int:
    spec = load_spec()
    out_root = Path(os.environ.get("RENDER_OUT", DEFAULT_OUT)) / args.preset
    out_root.mkdir(parents=True, exist_ok=True)
    encode = spec["presets"][args.preset].get("encode", "h264")
    fps = int(spec["fps"])
    for sc in select(spec, args.only):
        parts = []
        for shot in sc["shots"]:
            frames = frames_dir(args.preset, sc, shot)
            part = out_root / f"{sc['id']}__{shot['id']}.mp4"
            encode_shot(frames, fps, part)
            parts.append(part)
        film = out_root / f"{sc['id']}.mp4"
        join_shots(parts, film)
        contact_sheet(film, out_root / f"{sc['id']}_contact.png")
        if "prores" in encode:
            prores_master(film, out_root / f"{sc['id']}.mov")
        print(f"= {film}")
    return 0


def cmd_all(args) -> int:
    rc = cmd_setup(args)
    if rc != 0:
        return rc
    rc = cmd_render(args)
    enc = cmd_encode(args)
    return rc or enc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("plan", cmd_plan), ("setup", cmd_setup), ("render", cmd_render), ("encode", cmd_encode), ("all", cmd_all)):
        p = sub.add_parser(name)
        p.set_defaults(fn=fn)
        p.add_argument("--preset", default="preview", choices=sorted(load_spec()["presets"]))
        p.add_argument("--only", default=None, help="comma-separated scenario ids")
        p.add_argument("--skip-existing", action="store_true", help="keep shots that already have all their frames")
    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
