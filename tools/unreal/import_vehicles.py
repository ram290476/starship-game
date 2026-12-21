"""Headless Unreal Engine 5.9 editor script: imports the prepared Sketchfab vehicle models as
/Game/Vehicles/SM_Starship (ship) and /Game/Vehicles/SM_SuperHeavy (booster).

The prepared GLBs come from tools/media/fetch_media.py --only model (git-ignored
unreal/ExternalMedia/sketchfab/). Generated .uasset files stay local and are git-ignored.

  UnrealEditor-Cmd <project>/StarshipLanding.uproject -ExecutePythonScript=<repo>/tools/unreal/import_vehicles.py -unattended -nosplash -AllowCommandletRendering

The pawn loads those two paths if they exist and otherwise draws the procedural placeholder. It scales
the mesh by its bounding-box height to the sourced height (52 m ship, 72 m booster) and puts the base
at the pivot, which matches these GLBs (+Z up after import, base at Z=0, centred horizontally).

Where a Sketchfab GLB isn't there, the Blender model takes its place: tools/blender/starship_scene.py --export
writes SM_Starship.glb and SM_SuperHeavy.glb (33 and 3 + 3 Raptors hanging below the skirt, with their
powerheads) to git-ignored unreal/ExternalMedia/blender/, with the same base and axes.
"""
from __future__ import annotations

from pathlib import Path

import unreal

REPO = Path(__file__).resolve().parents[2]
MEDIA = REPO / "unreal" / "ExternalMedia" / "sketchfab"
BLENDER = REPO / "unreal" / "ExternalMedia" / "blender"

VEHICLES = [
    # prepared GLB, folder that keeps its materials and textures, destination asset
    (MEDIA / "clarence365-block3" / "SM_Starship_prepared.glb", "/Game/Vehicles/Starship", "/Game/Vehicles/SM_Starship"),
    (MEDIA / "ijsz23-superheavy-v3" / "SM_SuperHeavy_prepared.glb", "/Game/Vehicles/SuperHeavy", "/Game/Vehicles/SM_SuperHeavy"),
]

EAL = unreal.EditorAssetLibrary
AT = unreal.AssetToolsHelpers.get_asset_tools()


def log(msg: str) -> None:
    unreal.log("[VehicleImport] " + msg)


def source_for(src: Path, target: str) -> Path:
    """The Sketchfab GLB when it's there, otherwise the Blender model of the same name."""
    if src.exists():
        return src
    fallback = BLENDER / (target.rsplit("/", 1)[1] + ".glb")
    if fallback.exists():
        log("using the Blender model %s" % fallback.name)
        return fallback
    raise SystemExit("[VehicleImport] missing %s; run tools/media/fetch_media.py --only model, or "
                     "tools/blender/starship_scene.py --export %s, first" % (src, BLENDER))


def import_vehicle(src: Path, folder: str, target: str) -> None:
    src = source_for(src, target)
    name = target.rsplit("/", 1)[1]
    for d in (folder,):
        if EAL.does_directory_exist(d):
            EAL.delete_directory(d)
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

    meshes = [p.split(".")[0] for p in EAL.list_assets(folder, recursive=True)
              if isinstance(EAL.load_asset(p), unreal.StaticMesh)]
    if len(meshes) != 1:
        raise SystemExit("[VehicleImport] expected one static mesh from %s, found %s" % (src.name, meshes))
    # Renaming the mesh keeps its material references; the redirector left behind is removed.
    if not EAL.rename_asset(meshes[0], target):
        raise SystemExit("[VehicleImport] could not rename %s to %s" % (meshes[0], target))
    if EAL.does_asset_exist(meshes[0]):
        EAL.delete_asset(meshes[0])

    sm = EAL.load_asset(target)
    sub = unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem)
    settings = sub.get_nanite_settings(sm)
    if not settings.get_editor_property("enabled"):
        settings.set_editor_property("enabled", True)
        sub.set_nanite_settings(sm, settings, True)
    EAL.save_directory(folder, only_if_is_dirty=False, recursive=True)
    EAL.save_asset(target)
    b = sm.get_bounding_box()
    log("%s: bounds min %s max %s, sections %d, nanite %s" % (target, b.min, b.max, sm.get_num_sections(0),
                                                          sub.get_nanite_settings(sm).get_editor_property("enabled")))
    for slot in sm.get_editor_property("static_materials"):
        mi = slot.get_editor_property("material_interface")
        log("  slot %s: %s" % (slot.get_editor_property("material_slot_name"), mi.get_path_name() if mi else None))


def main() -> None:
    for src, folder, target in VEHICLES:
        import_vehicle(src, folder, target)
    log("Vehicle meshes imported.")


if __name__ == "__main__":
    main()
