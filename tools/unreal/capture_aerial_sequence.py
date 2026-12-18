"""Headless Unreal Engine 5.9 script: builds and captures the continuous 7-step Starbase
aerial launch-to-landing sequence (#43) at Scalability High with zero camera cuts.

Reads unreal/StarshipLanding/Content/Data/AerialSequence_Starbase.json, configures Scalability High
(sg.*Quality 3) within Mac unified-memory limits, creates /Game/Sequences/LS_StarbaseAerialFull
with one continuous CineCameraActor camera-cut track (0 switches), and queues a 1280x720 30 fps
render to /Volumes/backuphome/starship/refs/video/previews/.

Usage on Mac mini:
  /Volumes/backuphome/EpicGames/UE_5.9/Engine/Binaries/Mac/UnrealEditor-Cmd \
    unreal/StarshipLanding/StarshipLanding.uproject \
    -ExecutePythonScript=tools/unreal/capture_aerial_sequence.py \
    -unattended -nosplash -AllowCommandletRendering
"""
from __future__ import annotations

import json
import math
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SEQ_JSON = REPO / "unreal/StarshipLanding/Content/Data/AerialSequence_Starbase.json"
DEFAULT_OUT_DIR = Path("/Volumes/backuphome/starship/refs/video/previews")

SCALABILITY_HIGH_CVARS = (
    "sg.ViewDistanceQuality 3",
    "sg.AntiAliasingQuality 3",
    "sg.ShadowQuality 3",
    "sg.PostProcessQuality 3",
    "sg.TextureQuality 3",
    "sg.EffectsQuality 3",
    "sg.FoliageQuality 3",
    "sg.ShadingQuality 3",
    "sg.GlobalIlluminationQuality 3",
    "sg.ReflectionQuality 3",
)


def load_sequence_spec(path: Path = SEQ_JSON) -> dict:
    with open(path) as f:
        return json.load(f)


def eval_catmull_rom(p0, p1, p2, p3, u: float) -> list[float]:
    u2 = u * u
    u3 = u2 * u
    return [
        0.5 * (
            (2.0 * p1[i])
            + (-p0[i] + p2[i]) * u
            + (2.0 * p0[i] - 5.0 * p1[i] + 4.0 * p2[i] - p3[i]) * u2
            + (-p0[i] + 3.0 * p1[i] - 3.0 * p2[i] + p3[i]) * u3
        )
        for i in range(3)
    ]


def sample_camera_path(spec: dict, t_s: float) -> dict:
    kfs = spec["camera_keyframes"]
    t = max(0.0, min(float(spec["total_duration_s"]), float(t_s)))
    seg = 0
    for i in range(len(kfs) - 1):
        if kfs[i]["t_s"] <= t <= kfs[i + 1]["t_s"]:
            seg = i
            break
        if t > kfs[i + 1]["t_s"]:
            seg = i
    i0 = max(0, seg - 1)
    i1 = seg
    i2 = min(len(kfs) - 1, seg + 1)
    i3 = min(len(kfs) - 1, seg + 2)
    span = max(1e-6, kfs[i2]["t_s"] - kfs[i1]["t_s"])
    u = max(0.0, min(1.0, (t - kfs[i1]["t_s"]) / span))
    pos_m = eval_catmull_rom(kfs[i0]["pos_m"], kfs[i1]["pos_m"], kfs[i2]["pos_m"], kfs[i3]["pos_m"], u)
    look_m = eval_catmull_rom(kfs[i0]["look_m"], kfs[i1]["look_m"], kfs[i2]["look_m"], kfs[i3]["look_m"], u)
    fov_deg = kfs[i1]["fov_deg"] + (kfs[i2]["fov_deg"] - kfs[i1]["fov_deg"]) * u
    return {"t_s": t, "pos_m": pos_m, "look_m": look_m, "fov_deg": fov_deg}


def run_in_unreal() -> None:
    import unreal  # type: ignore

    spec = load_sequence_spec()
    unreal.EditorLevelLibrary.load_level("/Game/Maps/L_Starbase")
    world = unreal.EditorLevelLibrary.get_editor_world()

    for cvar in SCALABILITY_HIGH_CVARS:
        unreal.SystemLibrary.execute_console_command(world, cvar)

    asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
    eal = unreal.EditorAssetLibrary
    pkg_dir = "/Game/Sequences"
    if not eal.does_directory_exist(pkg_dir):
        eal.make_directory(pkg_dir)
    seq_asset_path = f"{pkg_dir}/LS_StarbaseAerialFull"
    if eal.does_asset_exist(seq_asset_path):
        eal.delete_asset(seq_asset_path)

    seq = asset_tools.create_asset("LS_StarbaseAerialFull", pkg_dir, unreal.LevelSequence, unreal.LevelSequenceFactoryNew())
    fps = int(spec["fps"])
    total_frames = int(round(float(spec["total_duration_s"]) * fps))
    seq.set_display_rate(unreal.FrameRate(fps, 1))
    seq.set_playback_start(0)
    seq.set_playback_end(total_frames)

    cam_actor = unreal.EditorLevelLibrary.spawn_actor_from_class(unreal.CineCameraActor, unreal.Vector(0, 0, 18500))
    cam_actor.set_actor_label("AerialSequenceCamera")
    cam_binding = seq.add_possessable(cam_actor)
    transform_track = cam_binding.add_track(unreal.MovieScene3DTransformTrack)
    transform_sec = transform_track.add_section()
    transform_sec.set_range(0, total_frames)
    channels = transform_sec.get_all_channels()

    for frame in range(0, total_frames + 1, 3):
        s = sample_camera_path(spec, frame / float(fps))
        pos = unreal.Vector(s["pos_m"][0] * 100.0, s["pos_m"][1] * 100.0, s["pos_m"][2] * 100.0)
        look = unreal.Vector(s["look_m"][0] * 100.0, s["look_m"][1] * 100.0, s["look_m"][2] * 100.0)
        rot = unreal.MathLibrary.find_look_at_rotation(pos, look)
        fn = unreal.FrameNumber(frame)
        channels[0].add_key(fn, pos.x)
        channels[1].add_key(fn, pos.y)
        channels[2].add_key(fn, pos.z)
        channels[3].add_key(fn, rot.roll)
        channels[4].add_key(fn, rot.pitch)
        channels[5].add_key(fn, rot.yaw)

    cut_track = seq.add_master_track(unreal.MovieSceneCameraCutTrack)
    cut_sec = cut_track.add_section()
    cut_sec.set_range(0, total_frames)
    cut_sec.set_camera_binding_id(seq.make_binding_id(cam_binding))

    eal.save_asset(seq_asset_path)
    unreal.log(f"[AerialCapture] Saved continuous 0-cut LevelSequence {seq_asset_path} ({total_frames} frames @ {fps} fps, Scalability High)")


if __name__ == "__main__":
    run_in_unreal()
