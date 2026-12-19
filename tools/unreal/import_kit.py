"""Headless Unreal Engine 5.9 editor script: imports GLB environment kit parts from
unreal/ExternalMedia/kit/ into /Game/EnvKit/ (git-ignored, rebuilt locally).

Run headless on Mac or Windows:
  UnrealEditor-Cmd unreal/StarshipLanding/StarshipLanding.uproject \
    -ExecutePythonScript=tools/unreal/import_kit.py -unattended -nosplash -AllowCommandletRendering

Static parts get Nanite enabled; moving parts (carriage, arms, QD arm, elevator car) stay non-Nanite.
Always runs the SM_AxisProbe axis/mirroring bounds check when SM_AxisProbe.glb is present.
"""
from __future__ import annotations

import json
from pathlib import Path

import unreal

REPO = Path(__file__).resolve().parents[2]
KIT_DIR = REPO / "unreal" / "ExternalMedia" / "kit"
DEST_ROOT = "/Game/EnvKit"

MOVING_PARTS = {
    "SM_Carriage",
    "SM_Chopstick_T1_L",
    "SM_Chopstick_T1_R",
    "SM_Chopstick_T2_L",
    "SM_Chopstick_T2_R", "SM_Chopstick_CatchOnly_L", "SM_Chopstick_CatchOnly_R",
    "SM_ShipQD_T1",
    "SM_ShipQD_T2",
    "SM_ElevatorCar",
}

MAT_MAP = {
    "MI_KitSteel_Dark": "/Game/Materials/MI_KitSteel_Dark.MI_KitSteel_Dark",
    "MI_KitSteel_Painted": "/Game/Materials/MI_KitSteel_Painted.MI_KitSteel_Painted",
    "MI_KitConcrete": "/Game/Materials/MI_KitConcrete.MI_KitConcrete",
    "MI_KitHeatStain": "/Game/Materials/MI_KitHeatStain.MI_KitHeatStain",
    "MI_KitEmissive_Red": "/Game/Materials/MI_KitEmissive_Red.MI_KitEmissive_Red",
    "MI_KitEmissive_White": "/Game/Materials/MI_KitEmissive_White.MI_KitEmissive_White",
    "MI_KitCryo_LOX": "/Game/Materials/MI_KitCryo_LOX.MI_KitCryo_LOX",
    "MI_KitCryo_CH4": "/Game/Materials/MI_KitCryo_CH4.MI_KitCryo_CH4",
    "MI_KitDeluge_Steel": "/Game/Materials/MI_KitDeluge_Steel.MI_KitDeluge_Steel",
    "MI_KitDeluge_WaterTank": "/Game/Materials/MI_KitDeluge_WaterTank.MI_KitDeluge_WaterTank",
}

FALLBACK_MAT_MAP = {
    "MI_KitSteel_Dark": "/Game/Materials/M_TowerSteel.M_TowerSteel",
    "MI_KitSteel_Painted": "/Game/Materials/M_TowerSteel.M_TowerSteel",
    "MI_KitConcrete": "/Game/Materials/M_ConcretePad.M_ConcretePad",
    "MI_KitHeatStain": "/Game/Materials/M_DarkMetal.M_DarkMetal",
    "MI_KitCryo_LOX": "/Game/Materials/M_CryoTank.M_CryoTank",
    "MI_KitCryo_CH4": "/Game/Materials/M_CryoTank.M_CryoTank",
    "MI_KitDeluge_Steel": "/Game/Materials/M_StainlessSteel.M_StainlessSteel",
    "MI_KitDeluge_WaterTank": "/Game/Materials/M_CryoTank.M_CryoTank",
}

EAL = unreal.EditorAssetLibrary
AT = unreal.AssetToolsHelpers.get_asset_tools()


def log(msg: str) -> None:
    unreal.log("[KitImport] " + msg)


LOD_SCREEN_SIZES = (1.0, 0.35, 0.12)  # Issue #24 Scalability High LOD0 / LOD1 / LOD2


def import_part(src: Path) -> dict:
    name = src.stem
    folder = f"{DEST_ROOT}/{name}_Import"
    target = f"{DEST_ROOT}/{name}"

    if EAL.does_directory_exist(folder):
        EAL.delete_directory(folder)
    if EAL.does_asset_exist(target):
        EAL.delete_asset(target)

    task = unreal.AssetImportTask()
    task.filename = str(src)
    task.destination_path = folder
    task.destination_name = name
    task.replace_existing = True
    task.automated = True
    task.save = True
    AT.import_asset_tasks([task])

    meshes = [
        p.split(".")[0]
        for p in EAL.list_assets(folder, recursive=True)
        if isinstance(EAL.load_asset(p), unreal.StaticMesh)
    ]
    if len(meshes) != 1:
        raise SystemExit(f"[KitImport] expected 1 StaticMesh from {src.name}, found {meshes}")

    if not EAL.rename_asset(meshes[0], target):
        raise SystemExit(f"[KitImport] could not rename {meshes[0]} -> {target}")
    if EAL.does_asset_exist(meshes[0]):
        EAL.delete_asset(meshes[0])

    sm = EAL.load_asset(target)
    sub = unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem)
    enable_nanite = name not in MOVING_PARTS
    settings = sub.get_nanite_settings(sm)
    if settings.get_editor_property("enabled") != enable_nanite:
        settings.set_editor_property("enabled", enable_nanite)
        sub.set_nanite_settings(sm, settings, True)

    # Assign project material instances if present, otherwise fall back to base materials
    static_mats = sm.get_editor_property("static_materials")
    for idx, slot in enumerate(static_mats):
        slot_name = str(slot.get_editor_property("material_slot_name"))
        mi_path = MAT_MAP.get(slot_name)
        mat = EAL.load_asset(mi_path) if mi_path and EAL.does_asset_exist(mi_path.split(".")[0]) else None
        if mat is None and slot_name in FALLBACK_MAT_MAP:
            fb = FALLBACK_MAT_MAP[slot_name]
            if EAL.does_asset_exist(fb.split(".")[0]):
                mat = EAL.load_asset(fb)
        if mat is not None:
            sm.set_material(idx, mat)

    EAL.save_directory(folder, only_if_is_dirty=False, recursive=True)
    EAL.save_asset(target)

    b = sm.get_bounding_box()
    info = {
        "asset": target,
        "nanite": bool(sub.get_nanite_settings(sm).get_editor_property("enabled")),
        "min_cm": [round(float(b.min.x), 2), round(float(b.min.y), 2), round(float(b.min.z), 2)],
        "max_cm": [round(float(b.max.x), 2), round(float(b.max.y), 2), round(float(b.max.z), 2)],
        "sections": int(sm.get_num_sections(0)),
    }
    log(f"{target}: bounds_cm {info['min_cm']}..{info['max_cm']}, nanite={info['nanite']}, sections={info['sections']}")
    return info


def verify_axis_probe(info: dict) -> None:
    """Verify UE glTF import axis/scale/mirroring on SM_AxisProbe (expected 0..1000, 0..600, 0..1400 cm)."""
    expected_min = [0.0, 0.0, 0.0]
    expected_max = [1000.0, 600.0, 1400.0]
    tol = 2.0  # 2 cm tolerance
    for i, axis in enumerate(("X", "Y", "Z")):
        if abs(info["min_cm"][i] - expected_min[i]) > tol or abs(info["max_cm"][i] - expected_max[i]) > tol:
            raise SystemExit(
                f"[KitImport] AXIS/MIRRORING CHECK FAILED on {axis}: "
                f"got {info['min_cm']}..{info['max_cm']} cm, expected {expected_min}..{expected_max} cm"
            )
    log("SM_AxisProbe axis/mirroring check PASSED (0..1000 X, 0..600 Y, 0..1400 Z cm).")


def ensure_kit_materials() -> None:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import build_levels  # noqa: E402
    build_levels.build_kit_materials()


def main() -> None:
    if not KIT_DIR.exists():
        raise SystemExit(f"[KitImport] missing {KIT_DIR}; run python3 tools/kit/build_kit.py first")
    glbs = sorted(KIT_DIR.glob("*.glb"))
    if not glbs:
        raise SystemExit(f"[KitImport] no .glb files in {KIT_DIR}")
    ensure_kit_materials()
    results = {}
    for g in glbs:
        results[g.stem] = import_part(g)
    if "SM_AxisProbe" in results:
        verify_axis_probe(results["SM_AxisProbe"])
    (KIT_DIR / "ue_import_report.json").write_text(json.dumps(results, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    log(f"Imported {len(results)} kit parts into {DEST_ROOT}.")


if __name__ == "__main__":
    main()
