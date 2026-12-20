"""Unreal Editor (5.9) Python script: prepares the Movie Render Queue assets for the render scenarios.

Reads unreal/StarshipLanding/Content/Data/RenderScenarios.json and creates, under /Game/Cinematics/Render/:
  * LS_Render_<scenario>__<shot>: one empty Level Sequence per shot, as long as the shot. It has no camera cut
    track, so Movie Render Queue renders the player's view, which the game points at AStarshipCinematicCamera
    (?Cam=cine). AStarshipPawn steps the flight to this sequence's clock (?Sync=seq).
  * MRQ_Starship_<preset>: one Movie Render Queue config per preset (preview, final, film, uhd): deferred rendering,
    PNG frames, spatial and temporal anti-aliasing samples, warm-up frames, cinematic console variables, and a
    Game Overrides setting with *no* game mode override, so the project's AStarshipGameMode runs the flight.
It first makes the site look's materials (tools/unreal/build_look_materials.py). It also writes
Saved/RenderScenarios/levels.json, listing which levels are built (render_scenarios.py falls back
to flat ground for the others).

Run by `python3 tools/unreal/render_scenarios.py setup`, or directly:
  UnrealEditor-Cmd unreal/StarshipLanding/StarshipLanding.uproject \
    -ExecutePythonScript=$PWD/tools/unreal/setup_render_scenarios.py -unattended -nosplash -AllowCommandletRendering
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_look_materials  # noqa: E402
import render_scenarios as rs  # noqa: E402

# Cinematic console variables per preset (same intent as the in-game Cinematic preset on G; game assumptions).
CVARS = {
    "preview": {"r.MotionBlurQuality": 4, "r.DepthOfFieldQuality": 4, "r.VolumetricFog.GridPixelSize": 8},
    "final": {"r.MotionBlurQuality": 4, "r.DepthOfFieldQuality": 4, "r.VolumetricFog.GridPixelSize": 4,
              "r.VolumetricFog.GridSizeZ": 128},
    "uhd": {"r.MotionBlurQuality": 4, "r.DepthOfFieldQuality": 4, "r.VolumetricFog.GridPixelSize": 4,
            "r.VolumetricFog.GridSizeZ": 128},
    # Photoreal look: finer volumetric fog (sharper light shafts and vapour), higher-quality Lumen lighting and
    # reflections, sharper shadows, and full view distance. Engine console variables; values are game assumptions.
    "film": {"r.MotionBlurQuality": 4, "r.DepthOfFieldQuality": 4, "r.BloomQuality": 5, "r.Tonemapper.Quality": 5,
             "r.VolumetricFog.GridPixelSize": 2, "r.VolumetricFog.GridSizeZ": 256,
             "r.VolumetricFog.HistoryMissSupersampleCount": 16,
             "r.Lumen.ScreenProbeGather.DownsampleFactor": 8, "r.Lumen.ScreenProbeGather.TracingOctahedronResolution": 16,
             "r.Lumen.Reflections.DownsampleFactor": 1, "r.Lumen.Reflections.MaxRoughnessToTrace": 0.6,
             "r.Shadow.MaxResolution": 4096, "r.Shadow.DistanceScale": 2, "r.Shadow.RadiusThreshold": 0.01,
             "r.ViewDistanceScale": 3, "r.SkylightIntensityMultiplier": 1, "r.SSR.Quality": 4},
}


def ensure_dir(unreal, path: str) -> None:
    if not unreal.EditorAssetLibrary.does_directory_exist(path):
        unreal.EditorAssetLibrary.make_directory(path)


def fresh_asset(unreal, name: str, cls, factory):
    path = f"{rs.RENDER_PKG}/{name}"
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        unreal.EditorAssetLibrary.delete_asset(path)
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    return tools.create_asset(asset_name=name, package_path=rs.RENDER_PKG, asset_class=cls, factory=factory)


def make_sequence(unreal, spec: dict, scenario: dict, shot: dict):
    name = rs.sequence_name(scenario, shot)
    seq = fresh_asset(unreal, name, unreal.LevelSequence, unreal.LevelSequenceFactoryNew())
    fps = int(spec["fps"])
    seq.set_display_rate(unreal.FrameRate(fps, 1))
    seq.set_playback_start(0)
    seq.set_playback_end(rs.frame_count(spec, shot))
    unreal.EditorAssetLibrary.save_asset(f"{rs.RENDER_PKG}/{name}")
    return seq


def set_cvar(setting, name: str, value) -> None:
    # 5.3+ has add_or_update_console_variable; older builds expose the console_variables map.
    if hasattr(setting, "add_or_update_console_variable"):
        setting.add_or_update_console_variable(name, float(value))
    else:
        cvars = dict(setting.get_editor_property("console_variables"))
        cvars[name] = float(value)
        setting.set_editor_property("console_variables", cvars)


def configure_output(unreal, cfg, spec: dict, preset_id: str, preset: dict) -> None:
    out = cfg.find_or_add_setting_by_class(unreal.MoviePipelineOutputSetting)
    out.set_editor_property("output_directory", unreal.DirectoryPath(f"{{project_dir}}/Saved/MovieRenders/{preset_id}"))
    # render_scenarios.frames_dir() expects <preset>/<sequence name>/<sequence name>.<frame>.png
    out.set_editor_property("file_name_format", "{sequence_name}/{sequence_name}.{frame_number}")
    w, h = preset["resolution"]
    out.set_editor_property("output_resolution", unreal.IntPoint(int(w), int(h)))
    out.set_editor_property("use_custom_frame_rate", True)
    out.set_editor_property("output_frame_rate", unreal.FrameRate(int(spec["fps"]), 1))
    out.set_editor_property("override_existing_output", True)
    out.set_editor_property("zero_pad_frame_numbers", 4)


def make_config(unreal, spec: dict, preset_id: str, preset: dict):
    cfg = fresh_asset(unreal, rs.config_name(preset_id), unreal.MoviePipelinePrimaryConfig,
                      unreal.MoviePipelinePrimaryConfigFactory())
    configure_output(unreal, cfg, spec, preset_id, preset)
    cfg.find_or_add_setting_by_class(unreal.MoviePipelineDeferredPassBase)
    cfg.find_or_add_setting_by_class(unreal.MoviePipelineImageSequenceOutput_PNG)

    aa = cfg.find_or_add_setting_by_class(unreal.MoviePipelineAntiAliasingSetting)
    aa.set_editor_property("spatial_sample_count", int(preset["spatialSamples"]))
    aa.set_editor_property("temporal_sample_count", int(preset["temporalSamples"]))
    aa.set_editor_property("override_anti_aliasing", True)
    aa.set_editor_property("anti_aliasing_method", unreal.AntiAliasingMethod.AAM_NONE)
    aa.set_editor_property("engine_warm_up_count", int(preset["engineWarmUpFrames"]))
    aa.set_editor_property("render_warm_up_count", int(preset["renderWarmUpFrames"]))
    aa.set_editor_property("render_warm_up_frames", True)

    cv = cfg.find_or_add_setting_by_class(unreal.MoviePipelineConsoleVariableSetting)
    for name, value in CVARS.get(preset_id, CVARS["preview"]).items():
        set_cvar(cv, name, value)

    game = cfg.find_or_add_setting_by_class(unreal.MoviePipelineGameOverrideSetting)
    # Keep the project's AStarshipGameMode: it reads the shot options and flies the scenario.
    game.set_editor_property("game_mode_override", None)
    game.set_editor_property("cinematic_quality_settings", True)
    game.set_editor_property("flush_streaming_managers", True)

    unreal.EditorAssetLibrary.save_asset(rs.config_path(preset_id))
    return cfg


def write_levels_report(unreal, spec: dict) -> dict:
    levels = sorted({s["level"] for s in spec["scenarios"]})
    report = {"levels": {lv: bool(unreal.EditorAssetLibrary.does_asset_exist(rs.MAPS_FOLDER + lv)) for lv in levels}}
    rs.LEVELS_REPORT.parent.mkdir(parents=True, exist_ok=True)
    rs.LEVELS_REPORT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def run_in_unreal() -> None:
    import unreal  # type: ignore

    spec = rs.load_spec()
    # The site look's materials (lights, wet ground, vapour); the game falls back to plain ones without them.
    build_look_materials.build(unreal)
    ensure_dir(unreal, rs.RENDER_PKG)
    for preset_id, preset in spec["presets"].items():
        make_config(unreal, spec, preset_id, preset)
        unreal.log(f"[RenderScenarios] config {rs.config_path(preset_id)}")
    shots = 0
    for sc in spec["scenarios"]:
        for shot in sc["shots"]:
            make_sequence(unreal, spec, sc, shot)
            shots += 1
    report = write_levels_report(unreal, spec)
    missing = [lv for lv, ok in report["levels"].items() if not ok]
    unreal.log(f"[RenderScenarios] {shots} shot sequences in {rs.RENDER_PKG}; levels missing: {missing or 'none'}")


if __name__ == "__main__":
    run_in_unreal()
