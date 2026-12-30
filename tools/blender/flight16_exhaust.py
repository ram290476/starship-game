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
import random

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


def mat_column(length, r_scale=1.0, strength=0.14, rough=0.0):
    """rough 0 is the clean column of a distant view; 1 is the liftoff close-up (NSF, Flight 13): torn from the bells
    down, with bright lumps racing through it."""
    m, g = _new("ExhaustColumn")
    m["flow_k"] = 1.0 + 0.45 * rough
    xyz, d, r = _axes(g)
    z = _flow(g, m, d)
    x, y = xyz.outputs["X"], xyz.outputs["Y"]
    # Long streaks near the engines, rolling turbulence further down that also frays the edge.
    sv = g.node("ShaderNodeCombineXYZ", X=x, Y=y, Z=g.math("MULTIPLY", z, 0.05)).outputs[0]
    streak = g.noise(sv, 0.62, 3.0, 0.5)
    tv = g.node("ShaderNodeCombineXYZ", X=x, Y=y, Z=g.math("MULTIPLY", z, 0.45)).outputs[0]
    turb = g.noise(tv, 0.24, 6.0, 0.6, 0.4)
    far = g.smooth(d, 12.0 - 10.0 * rough, 90.0 - 48.0 * rough)
    radius = g.math("MULTIPLY", g.math("ADD", 4.3, g.math("MULTIPLY", d, 0.012)), r_scale)
    rho = g.math("DIVIDE", r, radius)
    rho = g.math("ADD", rho, g.math("MULTIPLY", g.math("SUBTRACT", turb, 0.5), g.mixf(far, 0.25 + 0.55 * rough, 1.7 + 0.5 * rough)))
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
    if rough:
        lv = g.node("ShaderNodeCombineXYZ", X=x, Y=y, Z=g.math("MULTIPLY", z, 0.30)).outputs[0]
        lump = g.smooth(g.noise(lv, 0.34, 5.0, 0.62, 0.8), 0.36, 0.66, 1.0 - 0.72 * rough, 1.0 + 1.5 * rough)
        s = g.math("MULTIPLY", s, lump)
        # Fire still burning in the outer skin just under the bells.
        lick = g.math("MULTIPLY", g.smooth(turb, 0.50, 0.68), _exp(g, d, 26.0))
        col = g.mix(g.math("MULTIPLY", lick, 0.85 * rough), col, (1.0, 0.30, 0.03))
        s = g.math("ADD", s, g.math("MULTIPLY", lick, 2.6 * rough))
    tail = g.smooth(d, length, length * 0.8)
    s = g.math("MULTIPLY", g.math("MULTIPLY", s, edge), g.math("MULTIPLY", tail, strength))
    _volume(g, col, s)                                            # no smoke in it: scattered light would turn it milky
    return m


def mat_bell(r0, spread, length, strength):
    """Exhaust in thin air. Emission falls as 1/radius^2: the same gas, spread over a wider and wider bell. It is not a
    smooth cone: the edge is torn into rolling clouds and loose filaments, a little different on every side (NSF's
    tracking view of Flight 13 at 500 s of their reel, and the onboard staging views)."""
    m, g = _new("ExhaustBell")
    xyz, d, r = _axes(g)
    z = _flow(g, m, d)
    radius = g.math("ADD", r0, g.math("MULTIPLY", g.math("POWER", d, 0.72), spread))
    rho = g.math("DIVIDE", r, radius)
    x = g.math("DIVIDE", xyz.outputs["X"], radius)
    y = g.math("DIVIDE", xyz.outputs["Y"], radius)
    # Big rolls first: they push the edge in and out and bend the finer clouds, so nothing runs straight.
    big = g.noise(g.node("ShaderNodeCombineXYZ", X=x, Y=y, Z=g.math("MULTIPLY", z, 0.0085)).outputs[0], 1.25, 3.0, 0.55, 0.9)
    bend = g.math("MULTIPLY", g.math("SUBTRACT", big, 0.5), 1.1)
    v = g.node("ShaderNodeCombineXYZ", X=g.math("ADD", x, bend), Y=g.math("SUBTRACT", y, bend),
               Z=g.math("ADD", g.math("MULTIPLY", z, 0.021), bend)).outputs[0]
    cloud = g.noise(v, 2.3, 9.0, 0.66, 1.1)
    fil = g.math("SUBTRACT", 1.0, g.math("MULTIPLY", g.math("ABSOLUTE", g.math("SUBTRACT", g.noise(v, 3.6, 7.0, 0.62, 1.6),
                                                                               0.5)), 9.0))
    fil = g.math("MAXIMUM", fil, 0.0)                                        # thin bright threads
    grow = g.smooth(d, 0.0, 22.0)                                            # smooth only right at the bells
    rho = g.math("ADD", rho, g.math("MULTIPLY", grow, g.math("ADD", g.math("MULTIPLY", g.math("SUBTRACT", big, 0.5), 1.5),
                                                             g.math("MULTIPLY", g.math("SUBTRACT", cloud, 0.5), 0.9))))
    shell = g.math("MULTIPLY", g.smooth(rho, 1.0, 0.74), g.smooth(rho, 0.25, 0.85, 0.35, 1.35))
    torn = g.math("ADD", g.smooth(cloud, 0.42, 0.64, 0.05, 2.0), g.math("MULTIPLY", fil, 0.9))
    torn = g.mixf(grow, 1.0, torn)
    core = _exp(g, g.math("POWER", g.math("DIVIDE", g.math("MAXIMUM", rho, 0.0), 0.20), 2.0), 1.0)
    thin = g.math("POWER", g.math("DIVIDE", r0, radius), 1.7)
    s = g.math("ADD", g.math("MULTIPLY", shell, torn), g.math("MULTIPLY", core, g.mixf(grow, 1.6, 0.7)))
    s = g.math("MULTIPLY", g.math("MULTIPLY", s, thin), g.math("MULTIPLY", g.smooth(d, length, length * 0.25), strength))
    near = _exp(g, d, 14.0)
    hue = g.mix(g.smooth(big, 0.40, 0.60), (0.36, 0.52, 1.0), (0.72, 0.46, 0.95))     # blue-grey with violet patches
    col = g.mix(near, g.mix(g.math("MULTIPLY", core, 0.6), hue, (0.95, 0.72, 0.95)), (1.0, 0.70, 0.42))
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


def mat_steam(fire_at, density=0.22, reach=19.0, name="PadSteamCloud", churn=0.22):
    """Cumulus steam in a unit sphere: noise in world metres eats into the edge, so the puffs read as one cloud."""
    m, g = _new(name)
    m["churn_rate"] = churn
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
    glow = _exp(g, g.vmath("DISTANCE", pos, fire_at), reach)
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


def is_vacuum(engine):
    """True for a vacuum Raptor of ss.ship_layout(). (A booster engine's third value is how many share its ring.)"""
    return len(engine) > 2 and engine[2] is True


def _glowing_bells(engines, strength, color=(1.0, 0.80, 0.52)):
    """The inside of each lit bell, following the nozzle's curve: hottest up at the throat, dimmer down at the rim, so the
    bell's round shape shows from below."""
    m = bpy.data.materials.get("LitBell") or bpy.data.materials.new("LitBell")
    g = ss._nodes(m)
    nt, out = g
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*color, 1)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeMapRange")
    ramp.interpolation_type = "SMOOTHSTEP"
    for key, v in (("From Min", 0.0), ("From Max", 1.5), ("To Min", 0.30 * strength), ("To Max", 2.4 * strength)):
        ramp.inputs[key].default_value = v
    nt.links.new(sep.outputs["Z"], ramp.inputs["Value"])
    nt.links.new(ramp.outputs["Result"], em.inputs["Strength"])
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    bm = bmesh.new()
    for e in engines:
        vac = is_vacuum(e)
        exit_r = ss.VEHICLE["rvac_exit_r" if vac else "sl_exit_r"]
        if not vac and len(e) > 2 and e[2] == 20:
            exit_r = ss.OUTER_EXIT_R                          # or the glow would show through the outside of the bell
        length = ss.VEHICLE["rvac_len" if vac else "raptor_len"] * ss.BELL_SHARE[vac]
        prof = [(max(0.03, exit_r * ss.bell_radius_at(1 - u, vac) - 0.03), 0.03 + u * length * 0.97)
                for u in [k / 16 for k in range(17)]]
        ss.lathe(bm, prof, (e[0], e[1], 0.0), 28, cap_top=True)
    return ss.new_obj("LitBells", bm, m)


def _lamp(energy, color, size, z):
    lamp = bpy.data.objects.new("PlumeLight", bpy.data.lights.new("PlumeLight", "POINT"))
    lamp.data.energy, lamp.data.color, lamp.data.shadow_soft_size = energy, color, size
    lamp.location = (0, 0, z)
    bpy.context.collection.objects.link(lamp)
    return lamp


def build_column(engines, length, throttle=1.0, rough=0.0):
    """Sea-level booster plume for the lit engines: glowing bells, the column and its light."""
    cluster = max(math.hypot(e[0], e[1]) for e in engines) + 0.65
    k = min(1.0, cluster / 4.3)                                   # fewer engines, a slimmer column
    prof = [(column_radius(d) * k * (1.12 + 0.25 * rough * min(1.0, d / 6.0) + 0.75 * min(1.0, d / 90.0)), -d) for d in
            (0.0, length * 0.05, length * 0.1, length * 0.3, length * 0.6, length)]
    return [_glowing_bells(engines, 3.0),
            _lathe_volume("ExhaustColumn", prof, mat_column(length, k, 0.13 * throttle / max(k, 0.35), rough)),
            _lamp(2.0e5 * throttle * k, (1.0, 0.40, 0.08), cluster, -8.0)]


def build_bell(engines, length, spread, strength, light=1.0):
    """Thin-air plume for the lit engines: one wide faint bell, with a bright root under each engine."""
    r0 = max(math.hypot(e[0], e[1]) for e in engines) + 0.8
    prof = [(bell_radius(d, r0, spread) * 1.45, -d) for d in
            [length * (i / 14.0) ** 2 for i in range(15)]]
    roots = bmesh.new()
    for e in engines:
        r = ss.VEHICLE["rvac_exit_r"] if is_vacuum(e) else ss.VEHICLE["sl_exit_r"]
        ss.lathe(roots, [(r * 0.9, 0.0), (r * 1.0, -1.5), (r * 0.5, -5.0), (0.03, -9.0)], (e[0], e[1], 0.0), 18)
    return [_glowing_bells(engines, 6.0),
            ss.new_obj("JetRoots", roots, ss.mat_emit("JetRoot", (1.0, 0.78, 0.62), 2.5, soft=0.5)),
            _lathe_volume("ExhaustBell", prof, mat_bell(r0, spread, length, strength)),
            _lamp(1.2e6 * light, (1.0, 0.74, 0.55), r0, -6.0)]


def mat_vacuum_jet(length, r0, spread, strength):
    """One Raptor in empty space at night: a smooth violet-white fan right at the nozzle that thins out into a wide, faint
    blue haze (SpaceX's flap camera during the ship's night burn, "Critical Path", 1866 s)."""
    m, g = _new("VacuumJet")
    xyz, d, r = _axes(g)
    radius = g.math("ADD", r0, g.math("MULTIPLY", d, spread))
    rho = g.math("DIVIDE", r, radius)
    thin = g.math("POWER", g.math("DIVIDE", r0, radius), 1.55)
    body = _exp(g, g.math("POWER", g.math("DIVIDE", rho, 0.55), 2.0), 1.0)
    core = _exp(g, g.math("POWER", g.math("DIVIDE", rho, 0.16), 2.0), 1.0)
    s = g.math("MULTIPLY", g.math("ADD", body, g.math("MULTIPLY", core, 1.6)), thin)
    s = g.math("MULTIPLY", s, g.math("MULTIPLY", g.smooth(d, length, length * 0.15), strength))
    s = g.math("MULTIPLY", s, g.smooth(rho, 1.45, 0.9))
    col = g.mix(_exp(g, d, 5.0), (0.16, 0.42, 1.0), (0.66, 0.58, 1.0))
    _volume(g, col, s)
    return m


def build_vacuum_jet(engine, length=70.0, spread=0.85, strength=2.2, watts=5.0e4):
    """The plume, the lit bell and the blue light of one engine burning in orbit."""
    r0 = ss.VEHICLE["sl_exit_r"] * 0.95
    prof = [((r0 + d * spread) * 1.45, -d) for d in [length * (i / 14.0) ** 2 for i in range(15)]]
    jet = _lathe_volume("VacuumJet", prof, mat_vacuum_jet(length, r0, spread, strength))
    lamp = _lamp(watts, (0.45, 0.62, 1.0), 0.8, -3.0)
    for o in (jet, lamp):
        o.location.x, o.location.y = engine[0], engine[1]
    return [_glowing_bells([engine], 9.0, (0.80, 0.80, 1.0)), jet, lamp]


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
            n["Flow"].outputs[0].default_value = (t % 1000.0) * PLUME_SPEED * m.get("flow_k", 1.0)
        if "churn_node" in m:
            n["Churn"].inputs["W"].default_value = (t % 1000.0) * m.get("churn_rate", 1.6 if m.name.startswith("TrenchFire") else 0.22)
        if heat is not None and "heat_node" in m:
            n["Heat"].outputs[0].default_value = heat


# --- Violence at the pad and at staging -------------------------------------------------------------------------------------
def shake(t, t_ignition=-3.0):
    """How hard the ground and cameras shake, 0 to 1: up with the engines, hardest just after liftoff, then easing."""
    up = min(1.0, max(0.0, (t - t_ignition) / 2.4))
    return up * up * (1.0 if t < 5.0 else math.exp(-(t - 5.0) / 5.0))


def rattle(t, seed=0.0):
    """A jolt for time t, each of (across, up, roll) in about -1 to 1. Several uneven rates, so it never settles into a
    wobble."""
    out = []
    for k, (a, b, c, d) in enumerate(((7.3, 11.9, 17.1, 2.1), (8.9, 13.7, 19.3, 2.7), (5.3, 9.1, 14.9, 1.7))):
        p = seed + 2.4 * k
        out.append(0.42 * math.sin(6.283 * a * t + p) + 0.30 * math.sin(6.283 * b * t + 1.7 * p + 1.0)
                   + 0.18 * math.sin(6.283 * c * t + 2.9 * p) + 0.30 * math.sin(6.283 * d * t + p * 0.6))
    return out


class Billows:
    """Steam blown out of both ends of the flame trench, as puffs for flight16_cloud. They leave the mouths one after
    another and race out low and wide across the flats, fanning as they go. Only then do they climb, slowly, and most far
    from the pad, so the banks slope up and away from it, one side higher than the other (Ram, Dec 30, 2026; the
    Flight 16 webcast from T-3 to T+12)."""

    def __init__(self, place, grade, trench_from=20.0, n=230, seed=17, t_start=-2.8, t_end=9.0, big=1.0):
        rnd = random.Random(seed)
        self.place, self.grade, self.start = place, grade, trench_from
        self.puffs = []
        for i in range(n):
            f = (i // 2) / max(1, n // 2 - 1)
            side = 1 if i % 2 == 0 else -1
            tall = 1.0 if side > 0 else 0.70
            low = (i // 2) % 3 == 2                                            # a third stay low and rush outward
            reach = 25.0 + 150.0 * rnd.random() ** 0.8 + (20.0 if low else 0.0)
            rise = rnd.uniform(2, 9) if low else (10.0 + 0.62 * reach) * rnd.uniform(0.35, 1.15) * tall
            self.puffs.append((side, t_start + (t_end - t_start) * f ** 1.7 + rnd.uniform(-0.1, 0.1), reach, rise,
                               rnd.uniform(-1, 1), rnd.uniform(12, 24) * big, rnd.uniform(0.8, 1.05), i))
        self.wash = [(s * rnd.uniform(20, 46), rnd.uniform(-22, 22), rnd.uniform(-2.2, 2.5), rnd.uniform(8, 14) * big, n + i)
                     for i, s in enumerate((-1, 1) * 9)]
        self.wash += [(rnd.uniform(-30, 30), s * rnd.uniform(28, 40), rnd.uniform(-1.4, 3.5), rnd.uniform(4, 7) * big, n + 18 + i)
                      for i, s in enumerate((-1, 1) * 10)]

    def at(self, t):
        out = []
        for x, y, born, size, i in self.wash:                                  # round the foot of the mount: it closes in
            age = t - born
            if age > 0.03:
                go = 1.0 - math.exp(-age / 1.5)
                r = size * (0.3 + 0.7 * go) + 0.8 * age
                wx, wy = self.place((x * (0.7 + 0.6 * go), y * (0.7 + 0.6 * go)))
                out.append((wx, wy, self.grade + 0.45 * r + 0.9 * age, r * 1.2, r * 1.2, r * 0.9, i))
        for side, born, reach, rise, across, size, squash, i in self.puffs:
            age = t - born
            if age <= 0.03:
                continue
            go, up = 1.0 - math.exp(-age / 1.0), 1.0 - math.exp(-max(0.0, age - 1.2) / 3.6)
            r = 4.0 + size * (1.0 - math.exp(-age / 1.2)) + 0.7 * age
            x = side * (self.start + reach * go + 2.5 * age)
            wx, wy = self.place((x, across * (4.0 + 0.36 * reach * go)))
            out.append((wx, wy, self.grade + 0.5 * r + rise * up + (2.0 + 0.03 * rise) * max(0.0, age - 4.0), r * 1.2, r * 1.1,
                        r * squash * (0.6 + 0.4 * up), i))
        return out


class GroundBlast:
    """The plume striking the deck as the stack climbs: fire and steam thrown out flat all round the ring, in uneven
    pulses that tumble up at their ends. Puffs for flight16_cloud."""

    def __init__(self, deck_z, height, inner=9.0, n=44, seed=5, view=None):
        rnd = random.Random(seed)
        self.z, self.height, self.inner, self.view = deck_z, height, inner, view
        self.bits = [(2 * math.pi * (i + rnd.uniform(-0.4, 0.4)) / n * 5.0, rnd.uniform(0.7, 1.3), rnd.uniform(0, 1),
                      rnd.uniform(0.7, 1.35), 500 + i) for i in range(n)]

    def at(self, t):
        h, out = self.height(t), []
        k = min(1.0, max(0.0, (h - 1.0) / 6.0)) * math.exp(-max(0.0, h - 60.0) / 60.0)
        if k < 0.05:
            return out
        for a, life, ph, size, i in self.bits:
            f = (t / life + ph) % 1.0                                          # each pulse runs out and dies
            a += 2.0 * math.sin(12.9898 * (math.floor(t / life + ph) + 7.0 * ph))
            r = self.inner + 34.0 * (1.0 - math.exp(-2.2 * f)) * size
            s = size * (2.2 + 7.0 * f) * k * min(1.0, 5.0 * (1.0 - f))
            if self.view is not None and math.cos(a - self.view) > 0.35:         # keep the engines in view of the camera
                s *= 0.35
            if s > 0.8:
                out.append((r * math.cos(a), r * math.sin(a), self.z + 0.4 * s + 9.0 * f * f - 5.0 * max(0.0, r - 24.0) / 20.0,
                            s * 1.3, s * 1.3, s * 0.85, i))
        return out


class StagingBurst:
    """Hot staging's first second: the ship's exhaust strikes the booster's dome and bursts out sideways through the
    vented ring as billowing orange fire, every tongue its own size and speed, then thins to violet wisps
    ("Critical Path", 1830-1836 s)."""

    def __init__(self, parent, z, n=44, seed=31):
        rnd = random.Random(seed)
        self.fire, self.wisp = mat_fire(0.14), self._wisp()
        self.z, self.bits = z, []
        for i in range(n):
            hot = i < n * 0.6
            ob = _puff(f"Burst{i}", self.fire if hot else self.wisp)
            ob.parent = parent
            self.bits.append((ob, rnd.uniform(0, 2 * math.pi), rnd.uniform(-0.55, 0.35), rnd.uniform(0.0, 1.1 if hot else 2.4),
                              rnd.uniform(28, 75), rnd.uniform(0.6, 1.25) if hot else rnd.uniform(1.6, 3.0),
                              rnd.uniform(5, 13) if hot else rnd.uniform(14, 30)))

    @staticmethod
    def _wisp():
        m, g = _new("StagingWisp")
        n = g.node("ShaderNodeTexNoise")
        n.noise_dimensions, n.name = "4D", "Churn"
        m["churn_node"], m["churn_rate"] = "Churn", 0.6
        n.inputs["Scale"].default_value, n.inputs["Detail"].default_value, n.inputs["Distortion"].default_value = 1.5, 8.0, 1.4
        p = g.node("ShaderNodeTexCoord").outputs["Object"]
        g.put(n.inputs["Vector"], p)
        v = g.math("ADD", g.math("SUBTRACT", 1.0, g.vmath("LENGTH", p)), g.math("MULTIPLY", g.math("SUBTRACT", n.outputs["Fac"], 0.5), 2.2))
        _volume(g, (0.62, 0.42, 1.0, 1.0), g.math("MULTIPLY", g.smooth(v, 0.42, 0.85), 0.012))
        return m

    def set(self, s):
        """s: seconds since the ship's engines lit."""
        for ob, a, lift, born, speed, life, size in self.bits:
            f = (s - born) / life
            ob.hide_render = not 0.0 < f < 1.0
            if ob.hide_render:
                continue
            run = speed * life * (1.0 - math.exp(-1.6 * f)) / 1.6
            r = 4.0 + run
            k = size * (0.25 + 1.0 * f ** 0.6) * min(1.0, 5.0 * (1.0 - f))
            ob.location = (r * math.cos(a), r * math.sin(a), self.z + lift * run)
            ob.scale = (k * 2.1, k, k * 0.75)
            ob.rotation_euler = (0.0, -math.atan(lift), a)
