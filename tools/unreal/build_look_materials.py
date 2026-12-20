"""Unreal Editor (5.9) Python script: makes the three materials the site look uses (ASpaceportLookActor).

  /Game/Materials/Look/M_LookEmissive   lights: emissive = Color x Intensity (vector and scalar parameters)
  /Game/Materials/Look/M_LookWetGround  wet concrete and asphalt: base colour Color, low Roughness (parameters)
  /Game/Materials/Look/M_LookVapor      venting vapour: translucent white, soft edges (Opacity parameter)

Without them the game still runs and falls back to the engine's BasicShapeMaterial (no glow, no wet sheen).
The render setup (tools/unreal/setup_render_scenarios.py) runs this first. To run it alone:
  UnrealEditor-Cmd unreal/StarshipLanding/StarshipLanding.uproject \
    -ExecutePythonScript=$PWD/tools/unreal/build_look_materials.py -unattended -nosplash -AllowCommandletRendering
"""
from __future__ import annotations

PKG = "/Game/Materials/Look"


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
    mel = unreal.MaterialEditingLibrary
    node = mel.create_material_expression(mat, cls, x, y)
    node.set_editor_property("parameter_name", name)
    node.set_editor_property("default_value", default)
    return node


def _finish(unreal, mat, name: str) -> None:
    unreal.MaterialEditingLibrary.recompile_material(mat)
    unreal.EditorAssetLibrary.save_asset(f"{PKG}/{name}")
    unreal.log(f"[SiteLook] {PKG}/{name}")


def build(unreal) -> None:
    mel = unreal.MaterialEditingLibrary
    MP = unreal.MaterialProperty

    # Emissive lights.
    m = _fresh(unreal, "M_LookEmissive")
    color = _param(unreal, m, unreal.MaterialExpressionVectorParameter, "Color", unreal.LinearColor(1, 1, 1, 1), -500, 0)
    inten = _param(unreal, m, unreal.MaterialExpressionScalarParameter, "Intensity", 20.0, -500, 220)
    mul = mel.create_material_expression(m, unreal.MaterialExpressionMultiply, -250, 100)
    mel.connect_material_expressions(color, "", mul, "A")
    mel.connect_material_expressions(inten, "", mul, "B")
    mel.connect_material_property(mul, "", MP.MP_EMISSIVE_COLOR)
    _finish(unreal, m, "M_LookEmissive")

    # Wet ground.
    m = _fresh(unreal, "M_LookWetGround")
    color = _param(unreal, m, unreal.MaterialExpressionVectorParameter, "Color", unreal.LinearColor(0.3, 0.31, 0.33, 1), -400, 0)
    rough = _param(unreal, m, unreal.MaterialExpressionScalarParameter, "Roughness", 0.12, -400, 220)
    mel.connect_material_property(color, "", MP.MP_BASE_COLOR)
    mel.connect_material_property(rough, "", MP.MP_ROUGHNESS)
    _finish(unreal, m, "M_LookWetGround")

    # Vapour: translucent, fading toward the silhouette edge.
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
