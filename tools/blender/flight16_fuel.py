"""Propellant loading for the Flight 16 film (Ram's notes, Dec 25, 2026): how full each tank is through the countdown,
the shape of the tanks for the panel on the left of the picture, and the frost that climbs the booster as they fill. The
vehicles themselves stay solid: the panel shows the filling (Ram, Dec 25).

What it follows:
  fill       SpaceX's own fueling panel on the Flight 16 webcast (read at T-15:48, 5:18, 5:03, 4:28, 4:13 and 3:23), and
             the start and end times in the countdown on spacex.com. Between those readings the fill is a straight line.
  tanks      The tank outlines on that panel, scaled by the 9 m hull. On both stages the methane tank stands over the
             oxygen tank, and the methane runs down a pipe through the oxygen.
"""
from __future__ import annotations

import math

try:                                  # importable without Blender, for the overlay and the tests
    import bpy

    from flight16_sky import _G
except ImportError:                   # pragma: no cover - outside Blender
    bpy = _G = None

# (T+ s, fraction full)
FILL = {
    "ship_ch4": [(-2094, 0.0), (-948, 0.745), (-318, 0.982), (-203, 0.983), (-130, 0.985)],
    "ship_lox": [(-2165, 0.0), (-948, 0.775), (-318, 0.989), (-130, 0.989)],
    "booster_ch4": [(-2035, 0.0), (-948, 0.577), (-318, 0.919), (-303, 0.927), (-268, 0.945), (-253, 0.953),
                    (-203, 0.977), (-170, 0.985)],
    "booster_lox": [(-2153, 0.0), (-948, 0.585), (-318, 0.923), (-303, 0.931), (-268, 0.949), (-253, 0.957),
                    (-203, 0.980), (-170, 0.989)],
}
R = 4.35                              # inside of the hull
PIPE_R = 0.75                         # the methane downcomer


def _dome(z_wall, rise, r0=R, n=8):
    """Points from the wall up (or down) to the axis: a flattened dome."""
    return [(r0 * math.cos(k * math.pi / 2 / n), z_wall + rise * math.sin(k * math.pi / 2 / n)) for k in range(1, n + 1)]


# Each tank: (outer profile bottom to top as (r, z)), and what stands inside it from below or above, as (r, z). Heights are
# above that stage's own base.
TANKS = {
    "booster_lox": (list(reversed(_dome(6.0, -2.6))) + [(R, 6.0), (R, 44.4)], [(PIPE_R, 3.4), (PIPE_R, 42.1), (R, 44.4)]),
    "booster_ch4": ([(PIPE_R, 42.1), (R, 44.4), (R, 66.4)] + _dome(66.4, 2.4), []),
    "ship_lox": (list(reversed(_dome(7.2, -3.2))) + [(R, 7.2), (R, 22.4)], [(PIPE_R, 4.0), (PIPE_R, 20.4), (R, 22.4)]),
    "ship_ch4": ([(PIPE_R, 20.4), (R, 22.4), (R, 31.6)] + _dome(31.6, 3.2), []),
}


def fill(t):
    """How full each tank is at mission time t, 0 to 1."""
    out = {}
    for name, keys in FILL.items():
        v = keys[-1][1] if t >= keys[-1][0] else 0.0
        for (t0, a), (t1, b) in zip(keys, keys[1:]):
            if t0 <= t < t1:
                v = a + (b - a) * (t - t0) / (t1 - t0)
        out[name] = v
    return out


def radius_at(profile, z):
    if not profile or z < profile[0][1] or z > profile[-1][1]:
        return 0.0
    for (r0, z0), (r1, z1) in zip(profile, profile[1:]):
        if z0 <= z <= z1:
            return r1 if z1 == z0 else r0 + (r1 - r0) * (z - z0) / (z1 - z0)
    return profile[-1][0]


def _slices(name, n=240):
    outer, inner = TANKS[name]
    z0, z1 = outer[0][1], outer[-1][1]
    for i in range(n):
        z = z0 + (z1 - z0) * (i + 0.5) / n
        yield z + (z1 - z0) * 0.5 / n, max(0.0, radius_at(outer, z) ** 2 - radius_at(inner, z) ** 2)


_TABLE = {}


def level(name, frac):
    """Height of the liquid's surface when the tank is `frac` full by volume."""
    if name not in _TABLE:
        s, tab = 0.0, []
        for z, a in _slices(name):
            s += a
            tab.append((z, s))
        _TABLE[name] = [(z, a / s) for z, a in tab]
    z_prev, a_prev = TANKS[name][0][0][1], 0.0
    for z, a in _TABLE[name]:
        if a >= frac:
            return z_prev + (z - z_prev) * (frac - a_prev) / max(a - a_prev, 1e-9)
        z_prev, a_prev = z, a
    return z_prev


# --- Frost ----------------------------------------------------------------------------------------------------------------
def climbing_frost():
    """Bare steel that frosts over where cold propellant stands behind it, with a ragged upper edge."""
    m = bpy.data.materials.new("FrostClimb")
    m.use_nodes = True
    m.node_tree.nodes.clear()
    g = _G(m.node_tree)
    pos = g.node("ShaderNodeNewGeometry").outputs["Position"]
    z = g.node("ShaderNodeSeparateXYZ", Vector=pos).outputs["Z"]
    z = g.math("ADD", z, g.math("MULTIPLY", g.math("SUBTRACT", g.noise(pos, 0.7, 5.0, 0.6), 0.5), 5.0))
    cold = 0.0
    for tank in ("booster_lox", "booster_ch4"):
        lo, hi = g.node("ShaderNodeValue"), g.node("ShaderNodeValue")
        lo.name, hi.name = f"{tank}_lo", f"{tank}_hi"
        above = g.smooth(g.math("SUBTRACT", z, lo.outputs[0]), -1.0, 1.0)
        below = g.smooth(g.math("SUBTRACT", hi.outputs[0], z), -1.0, 1.5)
        cold = g.math("MAXIMUM", cold, g.math("MULTIPLY", above, below))
    b = g.node("ShaderNodeBsdfPrincipled")
    g.put(b.inputs["Base Color"], g.mix(cold, (0.62, 0.62, 0.64), (0.80, 0.82, 0.85)))
    g.put(b.inputs["Metallic"], g.math("SUBTRACT", 1.0, cold))
    g.put(b.inputs["Roughness"], g.mixf(cold, 0.28, 0.75))
    g.nt.links.new(b.outputs[0], g.node("ShaderNodeOutputMaterial").inputs["Surface"])
    return m


def set_frost(m, base_z, t):
    n = m.node_tree.nodes
    for tank, v in fill(t).items():
        if f"{tank}_lo" in n:
            lo = TANKS[tank][0][0][1]
            n[f"{tank}_lo"].outputs[0].default_value = base_z + lo
            n[f"{tank}_hi"].outputs[0].default_value = base_z + (level(tank, v) if v > 0.002 else lo - 12.0)
