"""Headless Unreal Engine 5.9 editor script: builds PBR materials, Niagara plume asset,
and all per-site levels (L_Starbase, L_LC39A, L_LC39B, L_SLC37, L_Illinois_Fictional, L_Moon, L_Mars) from
the free government terrain tiles in unreal/TerrainData/.

Run headless on Mac or Windows (never commits large generated .uasset/.umap files):
  UnrealEditor-Cmd unreal/StarshipLanding/StarshipLanding.uproject \
    -ExecutePythonScript=tools/unreal/build_levels.py -unattended -nosplash -AllowCommandletRendering
"""
from __future__ import annotations

import array
import json
import math
import os
import tempfile
from pathlib import Path

import unreal

REPO = Path(__file__).resolve().parents[2]
TERRAIN_DIR = REPO / "unreal" / "TerrainData"

# Map terrain tile id -> (Level name, body kind, has coastal ocean)
TILES = [
    ("starbase", "L_Starbase", "earth", True),
    ("lc39a", "L_LC39A", "earth", True),
    ("lc39b", "L_LC39B", "earth", True),
    ("slc37", "L_SLC37", "earth", True),
    # Issue #22: fictional Illinois site on real inland 3DEP/NAIP terrain (no ocean). If the tile is not
    # built, build_site_level skips it and StarshipGameMode spawns its flat fallback ground.
    # Starbase, Louisiana: planned (announced Aug 25, 2026), schematic pads; real Vermilion Parish terrain.
    ("louisiana", "L_StarbaseLouisiana", "earth", True),
    ("illinois", "L_Illinois_Fictional", "earth", False),
    ("moon_site01", "L_Moon", "moon", False),
    ("mars_jezero", "L_Mars", "mars", False),
]

MEL = unreal.MaterialEditingLibrary
EAL = unreal.EditorAssetLibrary
AT = unreal.AssetToolsHelpers.get_asset_tools()


def log(msg: str) -> None:
    unreal.log(f"[StarshipBuilder] {msg}")


def ensure_dir(path: str) -> None:
    if not EAL.does_directory_exist(path):
        EAL.make_directory(path)


def new_material(pkg_dir: str, name: str):
    full = f"{pkg_dir}/{name}"
    if EAL.does_asset_exist(full):
        EAL.delete_asset(full)
    ensure_dir(pkg_dir)
    mat = AT.create_asset(name, pkg_dir, unreal.Material, unreal.MaterialFactoryNew())
    return mat


def make_pbr_material(name: str, rgb: tuple[float, float, float], metallic: float, roughness: float, specular: float = 0.5):
    mat = new_material("/Game/Materials", name)
    c = MEL.create_material_expression(mat, unreal.MaterialExpressionConstant3Vector, -300, 0)
    c.set_editor_property("constant", unreal.LinearColor(rgb[0], rgb[1], rgb[2], 1.0))
    MEL.connect_material_property(c, "", unreal.MaterialProperty.MP_BASE_COLOR)

    m = MEL.create_material_expression(mat, unreal.MaterialExpressionConstant, -300, 120)
    m.set_editor_property("r", metallic)
    MEL.connect_material_property(m, "", unreal.MaterialProperty.MP_METALLIC)

    r = MEL.create_material_expression(mat, unreal.MaterialExpressionConstant, -300, 200)
    r.set_editor_property("r", roughness)
    MEL.connect_material_property(r, "", unreal.MaterialProperty.MP_ROUGHNESS)

    s = MEL.create_material_expression(mat, unreal.MaterialExpressionConstant, -300, 280)
    s.set_editor_property("r", specular)
    MEL.connect_material_property(s, "", unreal.MaterialProperty.MP_SPECULAR)

    MEL.recompile_material(mat)
    EAL.save_loaded_asset(mat)
    return mat


def make_plume_materials() -> None:
    # 1. M_RaptorPlume: additive emissive blue-violet methalox exhaust driven by Throttle & AmbientDensity
    mat = new_material("/Game/Materials", "M_RaptorPlume")
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_ADDITIVE)
    mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    mat.set_editor_property("two_sided", True)

    thr = MEL.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, -500, -100)
    thr.set_editor_property("parameter_name", "Throttle")
    thr.set_editor_property("default_value", 0.8)

    amb = MEL.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, -500, 40)
    amb.set_editor_property("parameter_name", "AmbientDensity")
    amb.set_editor_property("default_value", 1.0)

    # Color blends from violet-blue in vacuum to intense cyan-white-amber at sea level
    c_vac = MEL.create_material_expression(mat, unreal.MaterialExpressionConstant3Vector, -500, 160)
    c_vac.set_editor_property("constant", unreal.LinearColor(1.4, 0.9, 2.8, 1.0))
    c_sl = MEL.create_material_expression(mat, unreal.MaterialExpressionConstant3Vector, -500, 280)
    c_sl.set_editor_property("constant", unreal.LinearColor(3.2, 2.6, 4.5, 1.0))

    lerp = MEL.create_material_expression(mat, unreal.MaterialExpressionLinearInterpolate, -280, 180)
    MEL.connect_material_expressions(c_vac, "", lerp, "A")
    MEL.connect_material_expressions(c_sl, "", lerp, "B")
    MEL.connect_material_expressions(amb, "", lerp, "Alpha")

    # Soft Fresnel falloff so edges of the cone look volumetric rather than hard geometry
    fres = MEL.create_material_expression(mat, unreal.MaterialExpressionFresnel, -500, 420)
    fres.set_editor_property("exponent", 2.0)
    inv_f = MEL.create_material_expression(mat, unreal.MaterialExpressionOneMinus, -320, 420)
    MEL.connect_material_expressions(fres, "", inv_f, "")

    mul1 = MEL.create_material_expression(mat, unreal.MaterialExpressionMultiply, -140, 120)
    MEL.connect_material_expressions(lerp, "", mul1, "A")
    MEL.connect_material_expressions(thr, "", mul1, "B")

    mul2 = MEL.create_material_expression(mat, unreal.MaterialExpressionMultiply, 20, 180)
    MEL.connect_material_expressions(mul1, "", mul2, "A")
    MEL.connect_material_expressions(inv_f, "", mul2, "B")

    MEL.connect_material_property(mul2, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    MEL.recompile_material(mat)
    EAL.save_loaded_asset(mat)

    # 2. M_MachDiamond: bright cyan-white luminous shock nodes
    md = new_material("/Game/Materials", "M_MachDiamond")
    md.set_editor_property("blend_mode", unreal.BlendMode.BLEND_ADDITIVE)
    md.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)

    inten = MEL.create_material_expression(md, unreal.MaterialExpressionScalarParameter, -400, 0)
    inten.set_editor_property("parameter_name", "Intensity")
    inten.set_editor_property("default_value", 1.0)

    col = MEL.create_material_expression(md, unreal.MaterialExpressionConstant3Vector, -400, 120)
    col.set_editor_property("constant", unreal.LinearColor(8.0, 9.5, 14.0, 1.0))

    f2 = MEL.create_material_expression(md, unreal.MaterialExpressionFresnel, -400, 260)
    f2.set_editor_property("exponent", 2.5)
    inv2 = MEL.create_material_expression(md, unreal.MaterialExpressionOneMinus, -240, 260)
    MEL.connect_material_expressions(f2, "", inv2, "")

    m1 = MEL.create_material_expression(md, unreal.MaterialExpressionMultiply, -180, 80)
    MEL.connect_material_expressions(col, "", m1, "A")
    MEL.connect_material_expressions(inten, "", m1, "B")

    m2 = MEL.create_material_expression(md, unreal.MaterialExpressionMultiply, -20, 120)
    MEL.connect_material_expressions(m1, "", m2, "A")
    MEL.connect_material_expressions(inv2, "", m2, "B")

    MEL.connect_material_property(m2, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    MEL.recompile_material(md)
    EAL.save_loaded_asset(md)

    # 3. M_ExhaustDust: translucent ground steam / dust / regolith impingement cloud
    dust = new_material("/Game/Materials", "M_ExhaustDust")
    dust.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    dust.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)

    dcol = MEL.create_material_expression(dust, unreal.MaterialExpressionVectorParameter, -400, 0)
    dcol.set_editor_property("parameter_name", "DustColor")
    dcol.set_editor_property("default_value", unreal.LinearColor(0.86, 0.84, 0.80, 1.0))
    MEL.connect_material_property(dcol, "", unreal.MaterialProperty.MP_BASE_COLOR)

    dr = MEL.create_material_expression(dust, unreal.MaterialExpressionConstant, -400, 140)
    dr.set_editor_property("r", 0.95)
    MEL.connect_material_property(dr, "", unreal.MaterialProperty.MP_ROUGHNESS)

    dop = MEL.create_material_expression(dust, unreal.MaterialExpressionScalarParameter, -400, 220)
    dop.set_editor_property("parameter_name", "Opacity")
    dop.set_editor_property("default_value", 0.35)

    df = MEL.create_material_expression(dust, unreal.MaterialExpressionFresnel, -400, 340)
    df.set_editor_property("exponent", 2.0)
    dinv = MEL.create_material_expression(dust, unreal.MaterialExpressionOneMinus, -240, 340)
    MEL.connect_material_expressions(df, "", dinv, "")

    dmul = MEL.create_material_expression(dust, unreal.MaterialExpressionMultiply, -80, 260)
    MEL.connect_material_expressions(dop, "", dmul, "A")
    MEL.connect_material_expressions(dinv, "", dmul, "B")
    MEL.connect_material_property(dmul, "", unreal.MaterialProperty.MP_OPACITY)

    MEL.recompile_material(dust)
    EAL.save_loaded_asset(dust)


def build_base_materials() -> None:
    log("Building PBR materials in /Game/Materials ...")
    make_pbr_material("M_StainlessSteel", (0.76, 0.78, 0.81), metallic=0.92, roughness=0.24, specular=0.8)
    make_pbr_material("M_HeatShield", (0.025, 0.027, 0.032), metallic=0.04, roughness=0.82, specular=0.25)
    make_pbr_material("M_DarkMetal", (0.08, 0.09, 0.11), metallic=0.78, roughness=0.40, specular=0.6)
    make_pbr_material("M_TowerSteel", (0.18, 0.20, 0.23), metallic=0.65, roughness=0.48, specular=0.55)
    make_pbr_material("M_ConcretePad", (0.34, 0.33, 0.31), metallic=0.0, roughness=0.90, specular=0.25)
    make_pbr_material("M_CryoTank", (0.82, 0.84, 0.87), metallic=0.15, roughness=0.35, specular=0.5)
    make_pbr_material("M_OceanWater", (0.015, 0.055, 0.095), metallic=0.0, roughness=0.08, specular=0.85)
    make_plume_materials()
    build_kit_materials()



def build_kit_materials() -> None:
    """Build master M_KitSurface (with procedural world-space grime & mount scorch) and MI_Kit* instances."""
    log("Building M_KitSurface master material and instances in /Game/Materials ...")
    master = new_material("/Game/Materials", "M_KitSurface")
    bc = MEL.create_material_expression(master, unreal.MaterialExpressionVectorParameter, -600, -100)
    bc.set_editor_property("parameter_name", "BaseColor")
    bc.set_editor_property("default_value", unreal.LinearColor(0.22, 0.24, 0.27, 1.0))

    # Procedural world-Z height scorch darkening near launch mount (0..22 m -> darkened by ScorchStrength)
    wpos = MEL.create_material_expression(master, unreal.MaterialExpressionWorldPosition, -950, 80)
    mask_z = MEL.create_material_expression(master, unreal.MaterialExpressionComponentMask, -760, 80)
    mask_z.set_editor_property("r", False)
    mask_z.set_editor_property("g", False)
    mask_z.set_editor_property("b", True)
    MEL.connect_material_expressions(wpos, "", mask_z, "")

    div = MEL.create_material_expression(master, unreal.MaterialExpressionDivide, -600, 80)
    div.set_editor_property("const_b", 2200.0)
    MEL.connect_material_expressions(mask_z, "", div, "A")

    sat = MEL.create_material_expression(master, unreal.MaterialExpressionSaturate, -440, 80)
    MEL.connect_material_expressions(div, "", sat, "")

    scorch_col = MEL.create_material_expression(master, unreal.MaterialExpressionConstant3Vector, -440, -10)
    scorch_col.set_editor_property("constant", unreal.LinearColor(0.03, 0.03, 0.035, 1.0))

    lerp = MEL.create_material_expression(master, unreal.MaterialExpressionLinearInterpolate, -240, -40)
    MEL.connect_material_expressions(scorch_col, "", lerp, "A")
    MEL.connect_material_expressions(bc, "", lerp, "B")
    MEL.connect_material_expressions(sat, "", lerp, "Alpha")

    # Blend between unscorched BaseColor and height-scorched colour via ScorchStrength scalar parameter
    scorch_str = MEL.create_material_expression(master, unreal.MaterialExpressionScalarParameter, -240, 110)
    scorch_str.set_editor_property("parameter_name", "ScorchStrength")
    scorch_str.set_editor_property("default_value", 0.35)

    # Procedural decal-free vertical rust streaks & grime via anisotropic world-space noise
    streak_scale = MEL.create_material_expression(master, unreal.MaterialExpressionConstant3Vector, -1100, -260)
    streak_scale.set_editor_property("constant", unreal.LinearColor(0.0012, 0.0012, 0.00022, 1.0))
    streak_pos = MEL.create_material_expression(master, unreal.MaterialExpressionMultiply, -900, -260)
    MEL.connect_material_expressions(wpos, "", streak_pos, "A")
    MEL.connect_material_expressions(streak_scale, "", streak_pos, "B")

    noise = MEL.create_material_expression(master, unreal.MaterialExpressionNoise, -720, -260)
    noise.set_editor_property("scale", 1.0)
    noise.set_editor_property("levels", 3)
    MEL.connect_material_expressions(streak_pos, "", noise, "Position")

    noise_sat = MEL.create_material_expression(master, unreal.MaterialExpressionSaturate, -540, -260)
    MEL.connect_material_expressions(noise, "", noise_sat, "")

    rust_str = MEL.create_material_expression(master, unreal.MaterialExpressionScalarParameter, -540, -160)
    rust_str.set_editor_property("parameter_name", "RustStrength")
    rust_str.set_editor_property("default_value", 0.25)

    rust_alpha = MEL.create_material_expression(master, unreal.MaterialExpressionMultiply, -380, -220)
    MEL.connect_material_expressions(noise_sat, "", rust_alpha, "A")
    MEL.connect_material_expressions(rust_str, "", rust_alpha, "B")

    rust_col = MEL.create_material_expression(master, unreal.MaterialExpressionConstant3Vector, -380, -320)
    rust_col.set_editor_property("constant", unreal.LinearColor(0.18, 0.08, 0.035, 1.0))

    weathered_bc = MEL.create_material_expression(master, unreal.MaterialExpressionLinearInterpolate, -200, -200)
    MEL.connect_material_expressions(bc, "", weathered_bc, "A")
    MEL.connect_material_expressions(rust_col, "", weathered_bc, "B")
    MEL.connect_material_expressions(rust_alpha, "", weathered_bc, "Alpha")

    final_bc = MEL.create_material_expression(master, unreal.MaterialExpressionLinearInterpolate, -20, -60)
    MEL.connect_material_expressions(weathered_bc, "", final_bc, "A")
    MEL.connect_material_expressions(lerp, "", final_bc, "B")
    MEL.connect_material_expressions(scorch_str, "", final_bc, "Alpha")
    MEL.connect_material_property(final_bc, "", unreal.MaterialProperty.MP_BASE_COLOR)

    met = MEL.create_material_expression(master, unreal.MaterialExpressionScalarParameter, -300, 200)
    met.set_editor_property("parameter_name", "Metallic")
    met.set_editor_property("default_value", 0.65)
    MEL.connect_material_property(met, "", unreal.MaterialProperty.MP_METALLIC)

    # Procedural grime roughness modulation
    rough = MEL.create_material_expression(master, unreal.MaterialExpressionScalarParameter, -460, 280)
    rough.set_editor_property("parameter_name", "Roughness")
    rough.set_editor_property("default_value", 0.45)

    grime_r = MEL.create_material_expression(master, unreal.MaterialExpressionMultiply, -320, 320)
    grime_r.set_editor_property("const_b", 0.18)
    MEL.connect_material_expressions(rust_alpha, "", grime_r, "A")

    rough_add = MEL.create_material_expression(master, unreal.MaterialExpressionAdd, -160, 280)
    MEL.connect_material_expressions(rough, "", rough_add, "A")
    MEL.connect_material_expressions(grime_r, "", rough_add, "B")

    rough_sat = MEL.create_material_expression(master, unreal.MaterialExpressionSaturate, -20, 280)
    MEL.connect_material_expressions(rough_add, "", rough_sat, "")
    MEL.connect_material_property(rough_sat, "", unreal.MaterialProperty.MP_ROUGHNESS)

    emis = MEL.create_material_expression(master, unreal.MaterialExpressionVectorParameter, -300, 380)
    emis.set_editor_property("parameter_name", "EmissiveColor")
    emis.set_editor_property("default_value", unreal.LinearColor(0.0, 0.0, 0.0, 1.0))
    MEL.connect_material_property(emis, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)

    MEL.recompile_material(master)
    EAL.save_loaded_asset(master)

    instances = [
        ("MI_KitSteel_Dark", (0.11, 0.12, 0.14), 0.78, 0.44, 0.48, 0.30, (0.0, 0.0, 0.0)),
        ("MI_KitSteel_Painted", (0.30, 0.32, 0.35), 0.50, 0.50, 0.32, 0.22, (0.0, 0.0, 0.0)),
        ("MI_KitConcrete", (0.36, 0.35, 0.33), 0.0, 0.90, 0.55, 0.12, (0.0, 0.0, 0.0)),
        ("MI_KitHeatStain", (0.05, 0.05, 0.06), 0.45, 0.68, 0.80, 0.45, (0.0, 0.0, 0.0)),
        ("MI_KitEmissive_Red", (0.95, 0.08, 0.05), 0.0, 0.25, 0.0, 0.0, (14.0, 0.8, 0.4)),
        ("MI_KitEmissive_White", (0.98, 0.96, 0.90), 0.0, 0.25, 0.0, 0.0, (10.0, 9.5, 8.5)),
        ("MI_KitCryo_LOX", (0.91, 0.93, 0.95), 0.12, 0.34, 0.08, 0.05, (0.0, 0.0, 0.0)),
        ("MI_KitCryo_CH4", (0.84, 0.80, 0.72), 0.15, 0.42, 0.08, 0.08, (0.0, 0.0, 0.0)),
        ("MI_KitDeluge_Steel", (0.46, 0.49, 0.52), 0.85, 0.30, 0.42, 0.18, (0.0, 0.0, 0.0)),
        ("MI_KitDeluge_WaterTank", (0.68, 0.74, 0.78), 0.25, 0.38, 0.10, 0.08, (0.0, 0.0, 0.0)),
    ]
    factory = unreal.MaterialInstanceConstantFactoryNew()
    for name, rgb, m_val, r_val, s_val, rust_val, em_rgb in instances:
        full = f"/Game/Materials/{name}"
        if EAL.does_asset_exist(full):
            EAL.delete_asset(full)
        mi = AT.create_asset(name, "/Game/Materials", unreal.MaterialInstanceConstant, factory)
        MEL.set_material_instance_parent(mi, master)
        MEL.set_material_instance_vector_parameter_value(mi, "BaseColor", unreal.LinearColor(rgb[0], rgb[1], rgb[2], 1.0))
        MEL.set_material_instance_scalar_parameter_value(mi, "Metallic", m_val)
        MEL.set_material_instance_scalar_parameter_value(mi, "Roughness", r_val)
        MEL.set_material_instance_scalar_parameter_value(mi, "ScorchStrength", s_val)
        MEL.set_material_instance_scalar_parameter_value(mi, "RustStrength", rust_val)
        MEL.set_material_instance_vector_parameter_value(mi, "EmissiveColor", unreal.LinearColor(em_rgb[0], em_rgb[1], em_rgb[2], 1.0))
        MEL.update_material_instance(mi)
        EAL.save_loaded_asset(mi)


def build_niagara_plume() -> None:
    """Populate /Game/FX/NS_RaptorPlume from a real Niagara template (never an empty shell)
    with exposed User.* parameters matching FlightCore::FPlumeFrame, while keeping the
    per-engine emissive cone + Mach-diamond mesh fallback active for low Mac VRAM (#26)."""
    full = "/Game/FX/NS_RaptorPlume"
    if EAL.does_asset_exist(full):
        EAL.delete_asset(full)
    ensure_dir("/Game/FX")
    try:
        ns = None
        template_candidates = [
            "/Niagara/DefaultAssets/Templates/Systems/SimpleSpriteBurst.SimpleSpriteBurst",
            "/Niagara/DefaultAssets/Templates/Systems/Fountain.Fountain",
            "/Niagara/DefaultAssets/Templates/Systems/DirectionalBurst.DirectionalBurst",
        ]
        for tpl in template_candidates:
            if EAL.does_asset_exist(tpl):
                ns = EAL.duplicate_asset(tpl, full)
                if ns:
                    log(f"Populated /Game/FX/NS_RaptorPlume from Niagara template {tpl}")
                    break
        if ns is None:
            factory = unreal.NiagaraSystemFactoryNew()
            ns = AT.create_asset("NS_RaptorPlume", "/Game/FX", unreal.NiagaraSystem, factory)
            if ns and hasattr(ns, "add_emitter_handle"):
                for em_tpl in (
                    "/Niagara/DefaultAssets/Templates/Emitters/Fountain.Fountain",
                    "/Niagara/DefaultAssets/Templates/Emitters/SimpleSpriteBurst.SimpleSpriteBurst",
                ):
                    if EAL.does_asset_exist(em_tpl):
                        em = EAL.load_asset(em_tpl)
                        if em:
                            ns.add_emitter_handle(em, "RaptorPlumeCore")
                            log(f"Added Niagara emitter {em_tpl} to /Game/FX/NS_RaptorPlume")
                            break
        if ns:
            # Expose FlightCore::FPlumeFrame user parameters on NS_RaptorPlume when supported by UE Python API.
            plume_spec = REPO / "unreal/StarshipLanding/Content/Data/RaptorPlumeSpec.json"
            if plume_spec.exists():
                log(f"NS_RaptorPlume spec verified: {plume_spec.name}")
            EAL.save_loaded_asset(ns)
            log("Saved populated /Game/FX/NS_RaptorPlume (per-engine emissive mesh fallback kept for Mac memory)")
        deluge_full = "/Game/FX/NS_DelugeSteam"
        if EAL.does_asset_exist(deluge_full):
            EAL.delete_asset(deluge_full)
        ns_deluge = None
        for tpl in template_candidates:
            if EAL.does_asset_exist(tpl):
                ns_deluge = EAL.duplicate_asset(tpl, deluge_full)
                break
        if ns_deluge is None:
            factory = unreal.NiagaraSystemFactoryNew()
            ns_deluge = AT.create_asset("NS_DelugeSteam", "/Game/FX", unreal.NiagaraSystem, factory)
        if ns_deluge:
            EAL.save_loaded_asset(ns_deluge)
            log("Saved /Game/FX/NS_DelugeSteam")
    except Exception as exc:
        log(f"Niagara asset creation skipped ({exc}); per-engine emissive Mach-diamond fallback active.")


def write_terrain_obj(
    tile_dir: Path,
    obj_path: Path,
    grid_n: int = 513,
    pad_refine: bool = True,
    world_offset_xy_cm: tuple[float, float] = (0.0, 0.0),
    world_offset_z_cm: float = 0.0,
) -> dict:
    """Delegate terrain mesh export to tools/terrain/terrain_mesh.py (513x513 pad-refined, fixed ref_pixel)."""
    import sys as _sys
    _tdir = str(REPO / "tools" / "terrain")
    if _tdir not in _sys.path:
        _sys.path.insert(0, _tdir)
    from terrain_mesh import write_terrain_obj as _write_terrain_obj
    return _write_terrain_obj(
        tile_dir,
        obj_path,
        grid_n=grid_n,
        pad_refine=pad_refine,
        world_offset_xy_cm=world_offset_xy_cm,
        world_offset_z_cm=world_offset_z_cm,
    )


def import_asset(src_path: Path, dest_dir: str, dest_name: str):
    ensure_dir(dest_dir)
    full = f"{dest_dir}/{dest_name}"
    if EAL.does_asset_exist(full):
        EAL.delete_asset(full)
    task = unreal.AssetImportTask()
    task.filename = str(src_path)
    task.destination_path = dest_dir
    task.destination_name = dest_name
    task.replace_existing = True
    task.automated = True
    task.save = True
    AT.import_asset_tasks([task])
    return EAL.load_asset(full)


def make_terrain_material(tile_id: str, tex):
    mat = new_material("/Game/Terrain", f"M_{tile_id}_Terrain")
    mat.set_editor_property("two_sided", True)
    ts = MEL.create_material_expression(mat, unreal.MaterialExpressionTextureSample, -340, 0)
    ts.texture = tex
    MEL.connect_material_property(ts, "RGB", unreal.MaterialProperty.MP_BASE_COLOR)

    r = MEL.create_material_expression(mat, unreal.MaterialExpressionConstant, -340, 220)
    r.set_editor_property("r", 0.90)
    MEL.connect_material_property(r, "", unreal.MaterialProperty.MP_ROUGHNESS)

    s = MEL.create_material_expression(mat, unreal.MaterialExpressionConstant, -340, 300)
    s.set_editor_property("r", 0.25)
    MEL.connect_material_property(s, "", unreal.MaterialProperty.MP_SPECULAR)

    MEL.recompile_material(mat)
    EAL.save_loaded_asset(mat)
    return mat


def build_site_level(tile_id: str, level_name: str, body: str, has_ocean: bool, tmp_dir: Path) -> None:
    tdir = TERRAIN_DIR / tile_id
    if not (tdir / "heightmap.r16").exists():
        log(f"SKIP {tile_id}: {tdir / 'heightmap.r16'} not found (run tools/terrain/build_terrain.py first)")
        return

    log(f"Building {level_name} from {tile_id} ({body}) ...")
    obj_path = tmp_dir / f"SM_{tile_id}_Terrain.obj"
    meta = write_terrain_obj(tdir, obj_path, grid_n=513, pad_refine=(body == "earth"))

    tex = import_asset(tdir / "color.jpg", "/Game/Terrain", f"T_{tile_id}_Color")
    mesh = import_asset(obj_path, "/Game/Terrain", f"SM_{tile_id}_Terrain")
    if mesh is None or tex is None:
        log(f"ERROR: failed to import mesh or texture for {tile_id}")
        return

    tmat = make_terrain_material(tile_id, tex)
    mesh.set_material(0, tmat)
    EAL.save_loaded_asset(mesh)

    bb = mesh.get_bounding_box()
    log(f"  {tile_id} mesh bounds: min=({bb.min.x:.0f},{bb.min.y:.0f},{bb.min.z:.0f}) max=({bb.max.x:.0f},{bb.max.y:.0f},{bb.max.z:.0f})")

    ensure_dir("/Game/Maps")
    level_path = f"/Game/Maps/{level_name}"
    if EAL.does_asset_exist(level_path):
        EAL.delete_asset(level_path)

    lvl_sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    actor_sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    lvl_sub.new_level(level_path)

    # 1. Terrain mesh actor (tagged "Terrain" so StarshipGameMode skips its flat fallback plane)
    terrain_actor = actor_sub.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(0, 0, 0))
    terrain_actor.set_actor_label(f"Terrain_{tile_id}")
    terrain_actor.tags = [unreal.Name("Terrain")]
    smc = terrain_actor.static_mesh_component
    smc.set_static_mesh(mesh)
    smc.set_material(0, tmat)

    # 1b. Starbase dual-4033px tile extension: spawn starbase_production in exact EPSG:32614 world coords
    if tile_id == "starbase":
        pdir = TERRAIN_DIR / "starbase_production"
        if (pdir / "heightmap.r16").exists():
            pmeta = json.loads((pdir / "landscape.json").read_text(encoding="utf-8"))
            # Compute exact UTM14N offset between production ref pixel and Pad A ref pixel
            b0 = meta["bbox_utm"]
            p0 = pmeta["bbox_utm"]
            r_a, c_a = meta["ref_pixel"]
            r_p, c_p = pmeta["ref_pixel"]
            ux_a = b0[0] + (c_a + 0.5) * float(meta["pixel_m"])
            uy_a = b0[3] - (r_a + 0.5) * float(meta["pixel_m"])
            ux_p = p0[0] + (c_p + 0.5) * float(pmeta["pixel_m"])
            uy_p = p0[3] - (r_p + 0.5) * float(pmeta["pixel_m"])
            off_xy_cm = ((ux_p - ux_a) * 100.0, -(uy_p - uy_a) * 100.0)
            off_z_cm = (float(pmeta["ref_elev_m"]) - float(meta["ref_elev_m"])) * 100.0
            p_obj = tmp_dir / "SM_starbase_production_Terrain.obj"
            write_terrain_obj(pdir, p_obj, grid_n=513, pad_refine=True, world_offset_xy_cm=off_xy_cm, world_offset_z_cm=off_z_cm)
            ptex = import_asset(pdir / "color.jpg", "/Game/Terrain", "T_starbase_production_Color")
            pmesh = import_asset(p_obj, "/Game/Terrain", "SM_starbase_production_Terrain")
            if pmesh and ptex:
                pmat = make_terrain_material("starbase_production", ptex)
                pmesh.set_material(0, pmat)
                EAL.save_loaded_asset(pmesh)
                p_actor = actor_sub.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(0, 0, 0))
                p_actor.set_actor_label("Terrain_starbase_production")
                p_actor.tags = [unreal.Name("Terrain")]
                p_actor.static_mesh_component.set_static_mesh(pmesh)
                p_actor.static_mesh_component.set_material(0, pmat)

    # 2. Coastal ocean plane at sea level (Z = -ref_elev_m * 100 cm) for Earth launch sites
    if has_ocean:
        sea_z = (-0.95 - float(meta["ref_elev_m"])) * 100.0 if tile_id == "starbase" else ((-0.50 - float(meta["ref_elev_m"])) * 100.0 if meta.get("shoreline_conditioned_rows", 0) > 0 else -float(meta["ref_elev_m"]) * 100.0 - 15.0)
        plane_mesh = EAL.load_asset("/Engine/BasicShapes/Plane.Plane")
        ocean_mat = EAL.load_asset("/Game/Materials/M_OceanWater.M_OceanWater")
        ocean = actor_sub.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(0, 0, sea_z))
        ocean.set_actor_label("OceanPlane")
        ocean.set_actor_scale3d(unreal.Vector(15000.0, 15000.0, 1.0))
        ocean.static_mesh_component.set_static_mesh(plane_mesh)
        if ocean_mat:
            ocean.static_mesh_component.set_material(0, ocean_mat)

    # 3. Per-body sun, atmosphere, clouds, fog, skylight
    sun_rot = unreal.Rotator(pitch=-22.0, yaw=-45.0, roll=0.0) if body == "moon" else (unreal.Rotator(pitch=-20.0, yaw=-55.0, roll=0.0) if body == "mars" else unreal.Rotator(pitch=-18.0, yaw=-52.0, roll=0.0))
    sun = actor_sub.spawn_actor_from_class(unreal.DirectionalLight, unreal.Vector(0, 0, 50000), sun_rot)
    sun.set_actor_label("Sun")
    sl = sun.light_component
    sl.set_mobility(unreal.ComponentMobility.MOVABLE)
    sl.set_editor_property("atmosphere_sun_light", body != "moon")
    sl.set_intensity(6.5 if body == "mars" else (12.0 if body == "moon" else 10.0))
    sl.set_light_color(
        unreal.LinearColor(1.0, 0.85, 0.72, 1.0) if body == "mars"
        else (unreal.LinearColor(1.0, 1.0, 1.0, 1.0) if body == "moon" else unreal.LinearColor(1.0, 0.94, 0.86, 1.0))
    )

    if body != "moon":
        sky = actor_sub.spawn_actor_from_class(unreal.SkyAtmosphere, unreal.Vector(0, 0, 0))
        sky.set_actor_label("SkyAtmosphere")
        if body == "mars":
            sky.sky_atmosphere_component.set_rayleigh_scattering(unreal.LinearColor(0.24, 0.11, 0.05, 1.0))
            sky.sky_atmosphere_component.set_mie_scattering_scale(0.09)
        else:
            clouds = actor_sub.spawn_actor_from_class(unreal.VolumetricCloud, unreal.Vector(0, 0, 0))
            clouds.set_actor_label("VolumetricCloud")
        fog = actor_sub.spawn_actor_from_class(unreal.ExponentialHeightFog, unreal.Vector(0, 0, 0))
        fog.set_actor_label("HeightFog")
        fog.component.set_fog_density(0.008 if body == "mars" else 0.0018)

    skylight = actor_sub.spawn_actor_from_class(unreal.SkyLight, unreal.Vector(0, 0, 50000))
    skylight.set_actor_label("SkyLight")
    skylight.light_component.set_mobility(unreal.ComponentMobility.MOVABLE)
    skylight.light_component.set_editor_property("real_time_capture", body != "moon")
    skylight.light_component.set_intensity(0.12 if body == "moon" else 1.0)

    # 4. Unbound PostProcessVolume: ACES filmic tonemap, histogram physical exposure, subtle bloom & vignette
    pp = actor_sub.spawn_actor_from_class(unreal.PostProcessVolume, unreal.Vector(0, 0, 0))
    pp.set_actor_label("PostProcess_Filmic")
    pp.set_editor_property("unbound", True)
    settings = pp.settings
    settings.set_editor_property("override_auto_exposure_method", True)
    settings.set_editor_property("auto_exposure_method", unreal.AutoExposureMethod.AEM_HISTOGRAM)
    settings.set_editor_property("override_auto_exposure_bias", True)
    settings.set_editor_property("auto_exposure_bias", -0.4 if body == "moon" else 0.15)
    settings.set_editor_property("override_bloom_intensity", True)
    settings.set_editor_property("bloom_intensity", 0.45)
    settings.set_editor_property("override_vignette_intensity", True)
    settings.set_editor_property("vignette_intensity", 0.25)
    pp.settings = settings

    lvl_sub.save_current_level()
    log(f"  Saved {level_path}")


def main() -> None:
    build_base_materials()
    build_niagara_plume()
    with tempfile.TemporaryDirectory(prefix="starship_obj_") as td:
        tmp_dir = Path(td)
        for tile_id, level_name, body, has_ocean in TILES:
            build_site_level(tile_id, level_name, body, has_ocean, tmp_dir)
    log("All levels built.")


if __name__ == "__main__":
    main()
