"""Propellant loading for the Flight 16 film (Ram's notes, Dec 25, 2026): how full each tank is through the countdown,
the tanks inside the two stages, and the cutaway that shows them filling.

What it follows:
  fill       SpaceX's own fueling panel on the Flight 16 webcast (read at T-15:48, 5:18, 5:03, 4:28, 4:13 and 3:23), and
             the start and end times in the countdown on spacex.com. Between those readings the fill is a straight line.
  tanks      The tank outlines on that panel, scaled by the 9 m hull. On both stages the methane tank stands over the
             oxygen tank, and the methane runs down a pipe through the oxygen.
The colours of the propellants (oxygen blue, methane amber) are ours, to tell them apart: both are nearly clear.
"""
from __future__ import annotations

import math

try:                                  # importable without Blender, for the overlay and the tests
    import bmesh
    import bpy

    import starship_scene as ss
    from flight16_sky import _G
except ImportError:                   # pragma: no cover - outside Blender
    bmesh = bpy = ss = _G = None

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
HEADERS = [(45.6, 1.55), (48.6, 1.15)]     # the two small tanks in the ship's nose: height of the centre, radius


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


# --- Materials ------------------------------------------------------------------------------------------------------------
def _simple(name, color, rough, metallic=0.0, glow=0.0):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1.0)
    b.inputs["Roughness"].default_value, b.inputs["Metallic"].default_value = rough, metallic
    b.inputs["Emission Color"].default_value = (*color, 1.0)
    b.inputs["Emission Strength"].default_value = glow
    return m


LOX, CH4 = (0.008, 0.075, 0.40), (0.60, 0.105, 0.004)


def _liquid_mat(name, color):
    """The propellant on the cut: a deep colour that rolls slowly, with streams of fine bubbles, as it boils off."""
    m = _simple(name, color, 0.18, 0.0, 0.10)
    if "rolls" in m:
        return m
    m["rolls"] = True
    g = _G(m.node_tree)
    b = m.node_tree.nodes["Principled BSDF"]
    co = g.node("ShaderNodeTexCoord").outputs["Object"]
    roll = g.noise(g.vmath("MULTIPLY", co, (0.5, 0.5, 0.16)), 0.8, 5.0, 0.6)
    fizz = g.smooth(g.noise(g.vmath("MULTIPLY", co, (3.0, 3.0, 0.9)), 1.6, 3.0, 0.6), 0.60, 0.74)
    k = g.math("ADD", g.math("MULTIPLY", g.smooth(roll, 0.3, 0.7), 0.75), 0.45)
    col = g.mix(g.math("MULTIPLY", fizz, 0.22), g.scale_rgb(color, k), (0.75, 0.85, 0.95))
    g.put(b.inputs["Base Color"], col)
    g.put(b.inputs["Emission Color"], col)
    return m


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


def see_through(objs, facing, reach=9.6):
    """Make the half of these objects that faces `facing` (a unit x, y direction) clear, between two heights that the film
    moves (set_window). The smooth hull keeps a faint edge, like glass, so its outline still reads."""
    mats = {s.material for o in objs if o.type == "MESH" for s in o.material_slots if s.material}
    for m in mats:
        if m.name.startswith(("RaptorBell", "LitBell")) or m.get("window") or not m.use_nodes:
            continue
        nt = m.node_tree
        out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
        if not out or not out.inputs["Surface"].links:
            continue
        solid = out.inputs["Surface"].links[0].from_socket
        g = _G(nt)
        pos = g.node("ShaderNodeNewGeometry").outputs["Position"]
        s = g.node("ShaderNodeSeparateXYZ", Vector=pos)
        x, y, z = (s.outputs[k] for k in "XYZ")
        d = g.math("ADD", g.math("MULTIPLY", x, facing[0]), g.math("MULTIPLY", y, facing[1]))
        r = g.math("SQRT", g.math("ADD", g.math("MULTIPLY", x, x), g.math("MULTIPLY", y, y)))
        lo, hi = g.node("ShaderNodeValue"), g.node("ShaderNodeValue")
        lo.name, hi.name = "WindowLow", "WindowHigh"
        k = g.math("MULTIPLY", g.math("GREATER_THAN", d, 0.06), g.math("LESS_THAN", r, reach))
        k = g.math("MULTIPLY", k, g.math("MULTIPLY", g.math("GREATER_THAN", z, lo.outputs[0]),
                                         g.math("LESS_THAN", z, hi.outputs[0])))
        clear = g.node("ShaderNodeBsdfTransparent").outputs[0]
        if m.name.startswith(("Stainless", "Frost", "Heatshield")) and not m.name.startswith("HeatshieldTile"):
            edge = g.node("ShaderNodeLayerWeight", Blend=0.18).outputs["Facing"]
            glass = g.node("ShaderNodeMixShader")
            g.put(glass.inputs[0], g.math("MULTIPLY", g.math("POWER", edge, 2.2), 0.45))
            shine = g.node("ShaderNodeEmission", Color=(0.80, 0.90, 1.0, 1.0), Strength=0.8)
            nt.links.new(clear, glass.inputs[1])
            nt.links.new(shine.outputs[0], glass.inputs[2])
            clear = glass.outputs[0]
        mix = g.node("ShaderNodeMixShader")
        g.put(mix.inputs[0], k)
        nt.links.new(solid, mix.inputs[1])
        nt.links.new(clear, mix.inputs[2])
        nt.links.new(mix.outputs[0], out.inputs["Surface"])
        m["window"] = True


def set_window(z_low, z_high):
    for m in bpy.data.materials:
        if m.get("window"):
            m.node_tree.nodes["WindowLow"].outputs[0].default_value = z_low
            m.node_tree.nodes["WindowHigh"].outputs[0].default_value = z_high


# --- Tanks -----------------------------------------------------------------------------------------------------------------
def _half_lathe(bm, prof, a0, segs=40):
    """The half of a revolved profile behind the cut, from angle a0 round to a0 + 180 degrees."""
    rings = [[bm.verts.new((r * math.cos(a0 + math.pi * i / segs), r * math.sin(a0 + math.pi * i / segs), z))
              for i in range(segs + 1)] for r, z in prof]
    for a, b in zip(rings, rings[1:]):
        for i in range(segs):
            bm.faces.new((a[i], a[i + 1], b[i + 1], b[i]))


class Tanks:
    """The tanks of both stages cut open on the side that faces the camera, with the propellant standing in them."""

    def __init__(self, parent, bases, facing):
        self.a0 = math.atan2(facing[1], facing[0]) + math.pi / 2
        self.parent, self.bases, self.objs = parent, bases, {}
        self.side = (math.cos(self.a0), math.sin(self.a0))         # along the cut
        steel = _simple("TankSteel", (0.55, 0.56, 0.58), 0.42, 0.75, 0.05)
        for name, (outer, inner) in TANKS.items():
            bm = bmesh.new()
            _half_lathe(bm, [(r + 0.03, z) for r, z in outer], self.a0)
            self._add(name + "_shell", bm, steel, name)
        for stage, (lo, hi) in (("booster_lox", (3.4, 42.1)), ("ship_lox", (4.0, 20.4))):
            bm = bmesh.new()
            ss.lathe(bm, [(PIPE_R, lo), (PIPE_R, hi)], (0, 0, 0), 24)
            self._add(stage + "_pipe", bm, _simple("PipeSteel", (0.62, 0.62, 0.62), 0.35, 0.6, 0.05), stage)
        for z, r in HEADERS:
            bm = bmesh.new()
            bmesh.ops.create_uvsphere(bm, u_segments=28, v_segments=16, radius=r)
            bmesh.ops.translate(bm, vec=(0, 0, z), verts=bm.verts[:])
            self._add(f"header{z}", bm, steel, "ship_lox")
        # A white line along the cut, so the hull's outline reads against the sky.
        rim = bmesh.new()
        for s in (-1, 1):
            for a, b in ((bases["booster"] + 1.3, bases["booster"] + 69.0), (bases["ship"] + 0.9, bases["ship"] + 35.0)):
                x, y = s * 4.52 * self.side[0], s * 4.52 * self.side[1]
                ss.beam(rim, (x, y, a), (x, y, b), 0.14)
        self.rim = ss.new_obj("CutEdge", rim, ss.mat_emit("CutEdge", (0.85, 0.93, 1.0), 1.1), False)
        self.rim.parent = parent
        self.keep = list(self.objs.values()) + [self.rim]
        self.liquid = []

    def _add(self, key, bm, mat, tank, smooth=True):
        ob = ss.new_obj(key, bm, mat, smooth)
        ob.parent = self.parent
        ob.location.z = self.bases[tank.split("_")[0]]
        self.objs[key] = ob
        return ob

    def _liquid(self, name, frac):
        outer, inner = TANKS[name]
        z0, z1 = outer[0][1], level(name, frac)
        n = max(3, int((z1 - z0) / 0.6))
        zs = sorted({z0 + (z1 - z0) * i / n for i in range(n + 1)} | {z for _, z in outer if z < z1})
        prof = [(max(0.02, radius_at(outer, z) - 0.04), z) for z in zs]
        bm = bmesh.new()
        _half_lathe(bm, prof, self.a0)
        c, s = self.side
        for sgn in (-1, 1):                                        # the flat face on the cut
            col = [((radius_at(inner, z) if inner else 0.0), r, z) for r, z in prof]
            vs = [(bm.verts.new((sgn * a * c, sgn * a * s, z)), bm.verts.new((sgn * b * c, sgn * b * s, z))) for a, b, z in col]
            for (a, b), (d, e) in zip(vs, vs[1:]):
                bm.faces.new((a, b, e, d) if sgn > 0 else (d, e, b, a))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        lox = name.endswith("lox")
        ob = self._add(name + "_liquid", bm, _liquid_mat("LoxBody" if lox else "Ch4Body", LOX if lox else CH4), name, False)
        top = bmesh.new()                                          # its surface, a lighter tone, just above the body
        segs = 40
        ro, ri = prof[-1][0], (radius_at(inner, z1) if inner else 0.0)
        ring = [(math.cos(self.a0 + math.pi * i / segs), math.sin(self.a0 + math.pi * i / segs)) for i in range(segs + 1)]
        a = [top.verts.new((ri * x, ri * y, z1 + 0.02)) for x, y in ring]
        b = [top.verts.new((ro * x, ro * y, z1 + 0.02)) for x, y in ring]
        for i in range(segs):
            if ri > 0.01:
                top.faces.new((a[i], b[i], b[i + 1], a[i + 1]))
            else:
                top.faces.new((a[0], b[i], b[i + 1]))
        ss.box(top, (0.0, 0.0, z1 + 0.02), (0.01, 0.01, 0.01))
        tint = tuple(0.45 + 0.55 * v for v in (LOX if lox else CH4))
        surf = self._add(name + "_surface", top, _simple("LoxTop" if lox else "Ch4Top", tint, 0.3, 0.0, 0.4), name, False)
        return [ob, surf]

    def set(self, t):
        for o in self.liquid:
            me = o.data
            bpy.data.objects.remove(o, do_unlink=True)
            bpy.data.meshes.remove(me)
        self.liquid = []
        for name, v in fill(t).items():
            if v > 0.004:
                self.liquid += self._liquid(name, v)

    def show(self, on):
        for o in self.keep + self.liquid:
            o.hide_render = not on
