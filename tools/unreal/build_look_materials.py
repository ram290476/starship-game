"""Unreal Editor (5.9) Python script: makes the materials the site look uses (ASpaceportLookActor).

Photoreal surfaces (physically based: real base colours, metallic, roughness and normal maps):
  /Game/Materials/Look/M_LookWetGround   wet concrete aprons and ground, with puddles that turn to mirror
  /Game/Materials/Look/M_LookWetAsphalt  the avenue: darker, wetter asphalt with puddles
  /Game/Materials/Look/M_LookStainless   the display stacks: stainless steel with streaks
  /Game/Materials/Look/M_LookTowerSteel  towers, trucks and the transporter deck: weathered, rust-streaked steel
  /Game/Materials/Look/M_RaptorBell      Raptor engine bells: heat-tinted bronze steel
Lights and fallbacks:
  /Game/Materials/Look/M_LookEmissive    lights: emissive = Color x Intensity (vector and scalar parameters)
  /Game/Materials/Look/M_LookVapor       venting vapour when the engine has no local fog volumes

Textures: tools/media/fetch_look_textures.py downloads CC0 Poly Haven texture sets (LookTextures.json) into
unreal/ExternalMedia/textures/look/. When they are there this script imports them to /Game/Textures/Look and
wires them in; when they are not, every material still builds with the same parameters, untextured. The
surfaces are mapped in world space, so they need no mesh UVs and tile at a real-world size (TileM).
Puddles come from a world-space noise mask: Wetness (0..1) darkens and smooths the whole surface, and
PuddleAmount (0..1) sets how much of it is standing water (roughness 0.03, flat normal).

The render setup (tools/unreal/setup_render_scenarios.py) runs this first. To run it alone:
  UnrealEditor-Cmd unreal/StarshipLanding/StarshipLanding.uproject \
    -ExecutePythonScript=$PWD/tools/unreal/build_look_materials.py -unattended -nosplash -AllowCommandletRendering
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

PKG = "/Game/Materials/Look"
TEX_PKG = "/Game/Textures/Look"
REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools" / "media"))
import fetch_look_textures as flt  # noqa: E402

# name -> surface settings. tint multiplies the texture (or is the colour when untextured); every value is a
# game assumption chosen to match the reference look and real materials' measured ranges.
SURFACES = {
    "M_LookWetGround": {"slot": "concrete", "tint": (0.55, 0.55, 0.56), "metallic": 0.0, "roughScale": 0.9,
                        "wetness": 0.6, "puddles": 0.35, "puddleScaleM": 9.0, "vertical": False},
    "M_LookWetAsphalt": {"slot": "asphalt", "tint": (0.42, 0.42, 0.44), "metallic": 0.0, "roughScale": 0.85,
                         "wetness": 0.8, "puddles": 0.45, "puddleScaleM": 12.0, "vertical": False},
    "M_LookStainless": {"slot": "stainless", "tint": (0.66, 0.66, 0.67), "metallic": 1.0, "roughScale": 0.55,
                        "wetness": 0.0, "puddles": 0.0, "puddleScaleM": 3.0, "vertical": True},
    "M_LookTowerSteel": {"slot": "towerSteel", "tint": (0.48, 0.47, 0.46), "metallic": 0.6, "roughScale": 1.0,
                         "wetness": 0.2, "puddles": 0.0, "puddleScaleM": 3.0, "vertical": True},
    # Raptor bells (VehicleMeshBuilder's bell section): heat-tinted bronze steel, as on flown engines.
    "M_RaptorBell": {"slot": "stainless", "tint": (0.58, 0.40, 0.26), "metallic": 1.0, "roughScale": 0.6,
                     "wetness": 0.0, "puddles": 0.0, "puddleScaleM": 1.0, "vertical": True},
}
MATERIALS = list(SURFACES) + ["M_LookEmissive", "M_LookVapor"]


def tile_m(slot: str) -> float:
    spec = json.loads(flt.SPEC.read_text())
    return float(spec["slots"][slot]["tileM"])


def _fresh(unreal, name: str):
    path = f"{PKG}/{name}"
    eal = unreal.EditorAssetLibrary
    if not eal.does_directory_exist(PKG):
        eal.make_directory(PKG)
    if eal.does_asset_exist(path):
        eal.delete_asset(path)
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    return tools.create_asset(asset_name=name, package_path=PKG, asset_class=unreal.Material,
                              factory=unreal.MaterialFactoryNew())


def _param(unreal, mat, cls, name: str, default, x: int, y: int):
    node = unreal.MaterialEditingLibrary.create_material_expression(mat, cls, x, y)
    node.set_editor_property("parameter_name", name)
    node.set_editor_property("default_value", default)
    return node


def _scalar(unreal, mat, name, value, x, y):
    return _param(unreal, mat, unreal.MaterialExpressionScalarParameter, name, float(value), x, y)


def _const(unreal, mat, value, x, y):
    node = unreal.MaterialEditingLibrary.create_material_expression(mat, unreal.MaterialExpressionConstant, x, y)
    node.set_editor_property("r", float(value))
    return node


def _op(unreal, mat, cls, a, b, x, y, a_pin="A", b_pin="B"):
    mel = unreal.MaterialEditingLibrary
    node = mel.create_material_expression(mat, cls, x, y)
    mel.connect_material_expressions(a, "", node, a_pin)
    if b is not None:
        mel.connect_material_expressions(b, "", node, b_pin)
    return node


def _mask(unreal, mat, src, channels: str, x, y):
    node = unreal.MaterialEditingLibrary.create_material_expression(mat, unreal.MaterialExpressionComponentMask, x, y)
    for ch in "rgba":
        node.set_editor_property(ch, ch in channels)
    unreal.MaterialEditingLibrary.connect_material_expressions(src, "", node, "")
    return node


def _finish(unreal, mat, name: str) -> None:
    unreal.MaterialEditingLibrary.recompile_material(mat)
    unreal.EditorAssetLibrary.save_asset(f"{PKG}/{name}")
    unreal.log(f"[SiteLook] {PKG}/{name}")


def import_textures(unreal, slot: str) -> dict:
    """Imports a fetched texture set (if present) and returns kind -> Texture2D."""
    out = {}
    paths = flt.local_paths(slot)
    if not all(p.exists() for p in paths.values()):
        unreal.log_warning(f"[SiteLook] no textures for {slot}; run tools/media/fetch_look_textures.py "
                           f"(material builds untextured)")
        return out
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    for kind, path in paths.items():
        task = unreal.AssetImportTask()
        task.set_editor_property("filename", str(path))
        task.set_editor_property("destination_path", f"{TEX_PKG}/{slot}")
        task.set_editor_property("destination_name", f"T_{slot}_{kind}")
        task.set_editor_property("automated", True)
        task.set_editor_property("replace_existing", True)
        task.set_editor_property("save", False)
        tools.import_asset_tasks([task])
        tex = unreal.load_asset(f"{TEX_PKG}/{slot}/T_{slot}_{kind}")
        if not tex:
            continue
        if kind == "normal":
            tex.set_editor_property("srgb", False)
            tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP)
        elif kind == "roughness":
            tex.set_editor_property("srgb", False)
            tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_MASKS)
        unreal.EditorAssetLibrary.save_asset(tex.get_path_name())
        out[kind] = tex
    return out


def _sample(unreal, mat, tex, kind: str, uv, x, y):
    mel = unreal.MaterialEditingLibrary
    node = mel.create_material_expression(mat, unreal.MaterialExpressionTextureSample, x, y)
    node.set_editor_property("texture", tex)
    sampler = {"normal": unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL,
               "roughness": unreal.MaterialSamplerType.SAMPLERTYPE_MASKS}.get(
        kind, unreal.MaterialSamplerType.SAMPLERTYPE_COLOR)
    node.set_editor_property("sampler_type", sampler)
    mel.connect_material_expressions(uv, "", node, "UVs")
    return node


def build_surface(unreal, name: str, s: dict, textures: dict, tile: float) -> None:
    mel = unreal.MaterialEditingLibrary
    MP = unreal.MaterialProperty
    E = unreal
    m = _fresh(unreal, name)

    # World-space UVs at a real-world tile size: XY for ground, (X+Y, Z) for vertical surfaces.
    wp = mel.create_material_expression(m, E.MaterialExpressionWorldPosition, -1800, 0)
    if s["vertical"]:
        xy = _op(unreal, m, E.MaterialExpressionAdd, _mask(unreal, m, wp, "r", -1600, -60),
                 _mask(unreal, m, wp, "g", -1600, 40), -1450, 0)
        uv_raw = _op(unreal, m, E.MaterialExpressionAppendVector, xy, _mask(unreal, m, wp, "b", -1600, 140), -1300, 0)
    else:
        uv_raw = _mask(unreal, m, wp, "rg", -1600, 0)
    tile_cm = _op(unreal, m, E.MaterialExpressionMultiply, _scalar(unreal, m, "TileM", tile, -1450, 200),
                  _const(unreal, m, 100.0, -1450, 300), -1300, 220)
    uv = _op(unreal, m, E.MaterialExpressionDivide, uv_raw, tile_cm, -1150, 60)

    tint = _param(unreal, m, E.MaterialExpressionVectorParameter, "Color", E.LinearColor(*s["tint"], 1.0), -900, -300)
    if "diffuse" in textures:
        base = _op(unreal, m, E.MaterialExpressionMultiply,
                   _sample(unreal, m, textures["diffuse"], "diffuse", uv, -950, -150), tint, -650, -200)
    else:
        base = tint
    rough_scale = _scalar(unreal, m, "RoughnessScale", s["roughScale"], -900, 300)
    if "roughness" in textures:
        rough_tex = _mask(unreal, m, _sample(unreal, m, textures["roughness"], "roughness", uv, -950, 150), "r", -700, 150)
    else:
        rough_tex = _scalar(unreal, m, "Roughness", 0.45 if s["metallic"] < 0.5 else 0.3, -900, 150)
    rough = _op(unreal, m, E.MaterialExpressionMultiply, rough_tex, rough_scale, -550, 200)

    # Large-scale variation so no surface reads as one flat value: streaks on metal, stains on concrete.
    noise = mel.create_material_expression(m, E.MaterialExpressionNoise, -950, 500)
    noise.set_editor_property("scale", 1.0 / (s["puddleScaleM"] * 100.0))
    noise.set_editor_property("levels", 4)
    noise.set_editor_property("output_min", 0.0)
    noise.set_editor_property("output_max", 1.0)
    mel.connect_material_expressions(wp, "", noise, "Position")

    wet = _scalar(unreal, m, "Wetness", s["wetness"], -700, 650)
    puddles = _scalar(unreal, m, "PuddleAmount", s["puddles"], -700, 750)
    # puddle mask = saturate((noise - (1 - PuddleAmount)) * 8)
    thresh = _op(unreal, m, E.MaterialExpressionSubtract, _const(unreal, m, 1.0, -550, 800), puddles, -400, 760)
    over = _op(unreal, m, E.MaterialExpressionSubtract, noise, thresh, -250, 600)
    sharp = _op(unreal, m, E.MaterialExpressionMultiply, over, _const(unreal, m, 8.0, -250, 720), -100, 620)
    puddle_mask = mel.create_material_expression(m, E.MaterialExpressionSaturate, 50, 620)
    mel.connect_material_expressions(sharp, "", puddle_mask, "")

    # Wet surfaces darken and smooth; standing water is a near-mirror (roughness 0.03) with a flat normal.
    wet_rough = _op(unreal, m, E.MaterialExpressionLinearInterpolate, rough,
                    _op(unreal, m, E.MaterialExpressionMultiply, rough, _const(unreal, m, 0.35, -400, 380), -250, 380),
                    -100, 300)
    mel.connect_material_expressions(wet, "", wet_rough, "Alpha")
    final_rough = _op(unreal, m, E.MaterialExpressionLinearInterpolate, wet_rough, _const(unreal, m, 0.03, 50, 420),
                      200, 320)
    mel.connect_material_expressions(puddle_mask, "", final_rough, "Alpha")

    dark = _op(unreal, m, E.MaterialExpressionLinearInterpolate, _const(unreal, m, 1.0, -250, 0),
               _const(unreal, m, 0.6, -250, 80), -100, 0)
    mel.connect_material_expressions(wet, "", dark, "Alpha")
    stain = _op(unreal, m, E.MaterialExpressionLinearInterpolate, _const(unreal, m, 0.85, -250, 160),
                _const(unreal, m, 1.08, -250, 240), -100, 160)
    mel.connect_material_expressions(noise, "", stain, "Alpha")
    shade = _op(unreal, m, E.MaterialExpressionMultiply, dark, stain, 50, 80)
    final_base = _op(unreal, m, E.MaterialExpressionMultiply, base, shade, 200, -100)

    metallic = _scalar(unreal, m, "Metallic", s["metallic"], 200, 160)
    mel.connect_material_property(final_base, "", MP.MP_BASE_COLOR)
    mel.connect_material_property(metallic, "", MP.MP_METALLIC)
    mel.connect_material_property(final_rough, "", MP.MP_ROUGHNESS)
    if "normal" in textures:
        n = _sample(unreal, m, textures["normal"], "normal", uv, -950, 900)
        flat = mel.create_material_expression(m, E.MaterialExpressionConstant3Vector, 50, 980)
        flat.set_editor_property("constant", E.LinearColor(0.0, 0.0, 1.0, 1.0))
        nrm = _op(unreal, m, E.MaterialExpressionLinearInterpolate, n, flat, 200, 900)
        mel.connect_material_expressions(puddle_mask, "", nrm, "Alpha")
        mel.connect_material_property(nrm, "", MP.MP_NORMAL)
    _finish(unreal, m, name)


def build(unreal) -> None:
    mel = unreal.MaterialEditingLibrary
    MP = unreal.MaterialProperty

    textures = {s["slot"]: import_textures(unreal, s["slot"]) for s in SURFACES.values()}
    for name, s in SURFACES.items():
        build_surface(unreal, name, s, textures[s["slot"]], tile_m(s["slot"]))

    # Emissive lights.
    m = _fresh(unreal, "M_LookEmissive")
    color = _param(unreal, m, unreal.MaterialExpressionVectorParameter, "Color", unreal.LinearColor(1, 1, 1, 1), -500, 0)
    inten = _param(unreal, m, unreal.MaterialExpressionScalarParameter, "Intensity", 20.0, -500, 220)
    mul = mel.create_material_expression(m, unreal.MaterialExpressionMultiply, -250, 100)
    mel.connect_material_expressions(color, "", mul, "A")
    mel.connect_material_expressions(inten, "", mul, "B")
    mel.connect_material_property(mul, "", MP.MP_EMISSIVE_COLOR)
    _finish(unreal, m, "M_LookEmissive")

    # Vapour fallback (used only when the engine has no local fog volumes): translucent, soft edges.
    m = _fresh(unreal, "M_LookVapor")
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    m.set_editor_property("two_sided", True)
    color = _param(unreal, m, unreal.MaterialExpressionVectorParameter, "Color", unreal.LinearColor(0.92, 0.93, 0.95, 1), -500, 0)
    opacity = _param(unreal, m, unreal.MaterialExpressionScalarParameter, "Opacity", 0.35, -500, 220)
    fres = mel.create_material_expression(m, unreal.MaterialExpressionFresnel, -500, 380)
    inv = mel.create_material_expression(m, unreal.MaterialExpressionOneMinus, -300, 380)
    mul = mel.create_material_expression(m, unreal.MaterialExpressionMultiply, -150, 260)
    mel.connect_material_expressions(fres, "", inv, "")
    mel.connect_material_expressions(opacity, "", mul, "A")
    mel.connect_material_expressions(inv, "", mul, "B")
    mel.connect_material_property(color, "", MP.MP_BASE_COLOR)
    mel.connect_material_property(mul, "", MP.MP_OPACITY)
    _finish(unreal, m, "M_LookVapor")


if __name__ == "__main__":
    import unreal  # type: ignore

    build(unreal)
