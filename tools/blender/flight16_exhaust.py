"""Booster and staging exhaust, trench fire and steam for the Flight 16 film (Ram's v4 notes, Dec 24, 2026).

Shapes and colours follow SpaceX's own footage (the "Critical Path" and "Holy Grail" episodes, the Flight 13 and 14
slow-motion clips and the Flight 16 broadcast):
  column     At sea level the 33 jets merge into a straight, see-through column about as wide as the hull: violet at
             the edge, pink inside, gold streaks and a brighter core under the middle engines, ragged further down.
             The bells themselves glow cream. It is not a solid white cone.
  bell       In thin air the same gas has nothing to hold it in, so it fans out into a huge faint bell, many hull
             widths across. Its glow thins with the square of the width, as spreading gas does.
  trench     On the pad the fire leaves sideways through both ends of the flame trench, yellow at the root, orange out.
  steam      Dense white cumulus with crisp edges, lit orange from inside near the fire.

The widths of the bells and every brightness are film assumptions judged against those frames, not measurements.
"""
from __future__ import annotations

import math

try:                                  # importable without Blender so the tests can check the numbers
    import bmesh
    import bpy

    import starship_scene as ss
    from flight16_sky import _G
except ImportError:                   # pragma: no cover - outside Blender
    bmesh = bpy = ss = _G = None

HULL_R = 4.5
PLUME_SPEED = 90.0                    # m/s the streaks run down the plume (slower than real, so frames don't strobe)


# --- Numbers (pure Python) ---------------------------------------------------------------------------------------------
def column_radius(d):
    """Radius of the sea-level column d metres below the bells: about the hull's, spreading slowly."""
    return 4.3 + 0.012 * d


def bell_radius(d, r0, spread):
    """Radius of the thin-air bell d metres below the bells: it opens fast at first, then more slowly."""
    return r0 + spread * max(d, 0.0) ** 0.72


# --- Materials ------------------------------------------------------------------------------------------------------------
def _axes(g):
    """Object coordinates in metres: (separated xyz, distance below the bells, distance off the axis)."""
    p = g.node("ShaderNodeTexCoord").outputs["Object"]
    xyz = g.node("ShaderNodeSeparateXYZ", Vector=p)
    d = g.math("MAXIMUM", g.math("MULTIPLY", xyz.outputs["Z"], -1.0), 0.0)
    flat = g.node("ShaderNodeCombineXYZ", X=xyz.outputs["X"], Y=xyz.outputs["Y"])
    return xyz, d, g.vmath("LENGTH", flat.outputs[0])


def _flow(g, m, d):
    """d minus the distance the gas has run, so noise sampled on it streams away from the engines."""
    n = g.node("ShaderNodeValue")
    n.name = "Flow"
    m["flow_node"] = "Flow"
    return g.math("SUBTRACT", d, n.outputs[0])


def _volume(g, color, strength, density=0.0, tint=(0.7, 0.7, 0.75)):
    v = g.node("ShaderNodeVolumePrincipled")
    v.inputs["Color"].default_value = (*tint, 1)
    v.inputs["Anisotropy"].default_value = 0.2
    g.put(v.inputs["Emission Color"], color)
    g.put(v.inputs["Emission Strength"], strength)
    g.put(v.inputs["Density"], density)
    g.nt.links.new(v.outputs[0], g.node("ShaderNodeOutputMaterial").inputs["Volume"])


def _new(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.node_tree.nodes.clear()
    m["exhaust"] = True
    return m, _G(m.node_tree)


def _exp(g, v, scale):
    return g.math("EXPONENT", g.math("DIVIDE", v, -scale))


def mat_column(length, r_scale=1.0, strength=0.14):
    m, g = _new("ExhaustColumn")
    xyz, d, r = _axes(g)
    z = _flow(g, m, d)
    x, y = xyz.outputs["X"], xyz.outputs["Y"]
    # Long streaks near the engines, rolling turbulence further down that also frays the edge.
    sv = g.node("ShaderNodeCombineXYZ", X=x, Y=y, Z=g.math("MULTIPLY", z, 0.05)).outputs[0]
    streak = g.noise(sv, 0.62, 3.0, 0.5)
    tv = g.node("ShaderNodeCombineXYZ", X=x, Y=y, Z=g.math("MULTIPLY", z, 0.45)).outputs[0]
    turb = g.noise(tv, 0.24, 6.0, 0.6, 0.4)
    far = g.smooth(d, 12.0, 90.0)
    radius = g.math("MULTIPLY", g.math("ADD", 4.3, g.math("MULTIPLY", d, 0.012)), r_scale)
    rho = g.math("DIVIDE", r, radius)
    rho = g.math("ADD", rho, g.math("MULTIPLY", g.math("SUBTRACT", turb, 0.5), g.mixf(far, 0.25, 1.7)))
    edge = g.smooth(rho, 1.0, 0.72)
    col = g.mix(g.smooth(rho, 0.35, 0.98), (1.0, 0.20, 0.26), (0.22, 0.10, 1.0))
    col = g.mix(far, col, g.mix(g.smooth(turb, 0.4, 0.62), (0.45, 0.07, 0.90), (1.0, 0.20, 0.52)))
    gold = g.math("MULTIPLY", g.math("MULTIPLY", g.smooth(streak, 0.46, 0.60), g.smooth(rho, 0.8, 0.3)), _exp(g, d, 45.0))
    col = g.mix(gold, col, (1.0, 0.36, 0.03))
    body = g.math("MULTIPLY", g.mixf(far, g.smooth(streak, 0.3, 0.7, 0.45, 1.25), g.smooth(turb, 0.3, 0.7, 0.35, 1.5)),
                  _exp(g, d, length * 0.7))
    # The bright core: nothing right at the bells, strongest a few metres under the middle engines.
    core = g.math("MULTIPLY", _exp(g, g.math("POWER", g.math("DIVIDE", rho, 0.30), 2.0), 1.0),
                  g.math("MULTIPLY", g.smooth(d, 0.5, 7.0), _exp(g, d, 22.0)))
    col = g.mix(g.math("MULTIPLY", core, 0.8), col, (1.0, 0.55, 0.22))
    s = g.math("ADD", g.math("MULTIPLY", body, g.math("ADD", 1.0, g.math("MULTIPLY", gold, 5.0))), g.math("MULTIPLY", core, 7.0))
    s = g.math("MULTIPLY", s, g.smooth(rho, 0.95, 0.4, 0.55, 1.7))                # warmer and brighter inside
    tail = g.smooth(d, length, length * 0.8)
    s = g.math("MULTIPLY", g.math("MULTIPLY", s, edge), g.math("MULTIPLY", tail, strength))
    _volume(g, col, s)                                            # no smoke in it: scattered light would turn it milky
    return m


def mat_bell(r0, spread, length, strength):
    """Exhaust in thin air. Emission falls as 1/radius^2: the same gas, spread over a wider and wider bell."""
    m, g = _new("ExhaustBell")
    xyz, d, r = _axes(g)
    z = _flow(g, m, d)
    radius = g.math("ADD", r0, g.math("MULTIPLY", g.math("POWER", d, 0.72), spread))
    rho = g.math("DIVIDE", r, radius)
    # Wisps that fan out with the gas: noise on the position divided by the local width.
    x = g.math("DIVIDE", xyz.outputs["X"], radius)
    y = g.math("DIVIDE", xyz.outputs["Y"], radius)
    v = g.node("ShaderNodeCombineXYZ", X=x, Y=y, Z=g.math("MULTIPLY", z, 0.006)).outputs[0]
    wisp = g.noise(v, 2.6, 6.0, 0.58, 0.3)
    rho = g.math("ADD", rho, g.math("MULTIPLY", g.math("SUBTRACT", wisp, 0.5), 0.35))
    shell = g.math("MULTIPLY", g.smooth(rho, 1.0, 0.86), g.smooth(rho, 0.35, 0.9, 0.45, 1.3))
    core = _exp(g, g.math("POWER", g.math("DIVIDE", rho, 0.22), 2.0), 1.0)
    thin = g.math("POWER", g.math("DIVIDE", r0, radius), 2.0)
    s = g.math("ADD", g.math("MULTIPLY", shell, g.smooth(wisp, 0.3, 0.7, 0.4, 1.4)), g.math("MULTIPLY", core, 1.6))
    s = g.math("MULTIPLY", g.math("MULTIPLY", s, thin), g.math("MULTIPLY", g.smooth(d, length, length * 0.35), strength))
    near = _exp(g, d, 14.0)
    col = g.mix(near, g.mix(g.math("MULTIPLY", core, 0.7), (0.42, 0.55, 1.0), (0.95, 0.72, 0.95)), (1.0, 0.70, 0.42))
    _volume(g, col, s)
    return m


def mat_fire(strength):
    """Fire leaving the trench, in a unit sphere: yellow in the middle, orange to red at the ragged edge."""
    m, g = _new("TrenchFire")
    tc = g.node("ShaderNodeTexCoord")
    pos = g.node("ShaderNodeNewGeometry").outputs["Position"]
    n = g.node("ShaderNodeTexNoise")
    n.noise_dimensions = "4D"
    n.name = "Churn"
    m["churn_node"] = "Churn"
    n.inputs["Scale"].default_value, n.inputs["Detail"].default_value = 0.16, 6.0
    g.put(n.inputs["Vector"], pos)
    v = g.math("SUBTRACT", 1.0, g.vmath("LENGTH", tc.outputs["Object"]))
    v = g.math("ADD", v, g.math("MULTIPLY", g.math("SUBTRACT", n.outputs["Fac"], 0.5), 1.3))
    heat = g.node("ShaderNodeValue")
    heat.name = "Heat"
    heat.outputs[0].default_value = 1.0
    m["heat_node"] = "Heat"
    s = g.math("MULTIPLY", g.smooth(v, 0.15, 0.75), g.math("MULTIPLY", heat.outputs[0], strength))
    _volume(g, g.mix(g.smooth(v, 0.2, 0.7), (1.0, 0.22, 0.0), (1.0, 0.55, 0.0)), s, g.smooth(v, 0.1, 0.5, 0.0, 0.03))
    return m


def mat_steam(fire_at, density=0.22):
    """Cumulus steam in a unit sphere: noise in world metres eats into the edge, so the puffs read as one cloud."""
    m, g = _new("PadSteamCloud")
    tc = g.node("ShaderNodeTexCoord")
    pos = g.node("ShaderNodeNewGeometry").outputs["Position"]
    n = g.node("ShaderNodeTexNoise")
    n.noise_dimensions = "4D"
    n.name = "Churn"
    m["churn_node"] = "Churn"
    n.inputs["Scale"].default_value, n.inputs["Detail"].default_value = 0.055, 9.0
    n.inputs["Roughness"].default_value = 0.6
    g.put(n.inputs["Vector"], pos)
    v = g.math("SUBTRACT", 1.0, g.vmath("LENGTH", tc.outputs["Object"]))
    v = g.math("ADD", v, g.math("MULTIPLY", g.math("SUBTRACT", n.outputs["Fac"], 0.5), 1.5))
    dens = g.smooth(v, 0.22, 0.36, 0.0, density)
    heat = g.node("ShaderNodeValue")
    heat.name = "Heat"
    heat.outputs[0].default_value = 1.0
    m["heat_node"] = "Heat"
    # Lit from inside near the fire, and a little skylight everywhere (many more bounces than the render traces).
    glow = _exp(g, g.vmath("DISTANCE", pos, fire_at), 19.0)
    glow = g.math("MULTIPLY", glow, g.math("MULTIPLY", heat.outputs[0], 3.2))
    col = g.add_rgb(g.scale_rgb((1.0, 0.36, 0.0), glow), (0.13, 0.14, 0.16, 1.0))
    zz = g.node("ShaderNodeSeparateXYZ", Vector=pos).outputs["Z"]
    _volume(g, col, dens, dens)
    v_ = next(k for k in g.nt.nodes if k.type == "PRINCIPLED_VOLUME")
    g.put(v_.inputs["Color"], g.mix(g.smooth(zz, 5.0, 45.0), (0.93, 0.87, 0.78), (0.98, 0.98, 0.99)))
    v_.inputs["Anisotropy"].default_value = 0.3
    return m


# --- Objects ----------------------------------------------------------------------------------------------------------------
def _lathe_volume(name, profile, mat):
    bm = bmesh.new()
    ss.lathe(bm, profile, (0, 0, 0), 40, cap_bottom=True, cap_top=True)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    return ss.new_obj(name, bm, mat, False)


def _glowing_bells(engines, exit_r, strength):
    """The inside of each lit bell, cream-coloured."""
    bm = bmesh.new()
    for e in engines:
        ss.lathe(bm, [(exit_r * 0.93, 0.10), (exit_r * 0.60, 0.55), (0.05, 0.9)], (e[0], e[1], 0.0), 20)
    return ss.new_obj("LitBells", bm, ss.mat_emit("LitBell", (1.0, 0.80, 0.52), strength), False)


def _lamp(energy, color, size, z):
    lamp = bpy.data.objects.new("PlumeLight", bpy.data.lights.new("PlumeLight", "POINT"))
    lamp.data.energy, lamp.data.color, lamp.data.shadow_soft_size = energy, color, size
    lamp.location = (0, 0, z)
    bpy.context.collection.objects.link(lamp)
    return lamp


def build_column(engines, length, throttle=1.0):
    """Sea-level booster plume for the lit engines: glowing bells, the column and its light."""
    cluster = max(math.hypot(e[0], e[1]) for e in engines) + 0.65
    k = min(1.0, cluster / 4.3)                                   # fewer engines, a slimmer column
    prof = [(column_radius(d) * k * (1.12 + 0.75 * min(1.0, d / 90.0)), -d) for d in
            (0.0, length * 0.1, length * 0.3, length * 0.6, length)]
    return [_glowing_bells(engines, ss.VEHICLE["sl_exit_r"], 3.0),
            _lathe_volume("ExhaustColumn", prof, mat_column(length, k, 0.13 * throttle / max(k, 0.35))),
            _lamp(2.0e5 * throttle * k, (1.0, 0.40, 0.08), cluster, -8.0)]


def build_bell(engines, length, spread, strength, light=1.0):
    """Thin-air plume for the lit engines: one wide faint bell, with a bright root under each engine."""
    r0 = max(math.hypot(e[0], e[1]) for e in engines) + 0.8
    prof = [(bell_radius(d, r0, spread) * 1.18, -d) for d in
            [length * (i / 14.0) ** 2 for i in range(15)]]
    roots = bmesh.new()
    for e in engines:
        r = ss.VEHICLE["rvac_exit_r"] if len(e) > 2 and e[2] else ss.VEHICLE["sl_exit_r"]
        ss.lathe(roots, [(r * 0.9, 0.0), (r * 1.0, -1.5), (r * 0.5, -5.0), (0.03, -9.0)], (e[0], e[1], 0.0), 18)
    return [_glowing_bells(engines, ss.VEHICLE["sl_exit_r"], 6.0),
            ss.new_obj("JetRoots", roots, ss.mat_emit("JetRoot", (1.0, 0.78, 0.62), 2.5, soft=0.5)),
            _lathe_volume("ExhaustBell", prof, mat_bell(r0, spread, length, strength)),
            _lamp(1.2e6 * light, (1.0, 0.74, 0.55), r0, -6.0)]


def _puff(name, mat):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=10, radius=1.0)
    return ss.new_obj(name, bm, mat, False)


def animate(t, heat=None):
    """Run the gas down the plumes, churn the steam and fire, and set how hot the pad's fire is (0 to 1)."""
    for m in bpy.data.materials:
        if not m.get("exhaust"):
            continue
        n = m.node_tree.nodes
        if "flow_node" in m:
            n["Flow"].outputs[0].default_value = (t % 1000.0) * PLUME_SPEED
        if "churn_node" in m:
            n["Churn"].inputs["W"].default_value = (t % 1000.0) * (1.6 if m.name.startswith("TrenchFire") else 0.22)
        if heat is not None and "heat_node" in m:
            n["Heat"].outputs[0].default_value = heat
