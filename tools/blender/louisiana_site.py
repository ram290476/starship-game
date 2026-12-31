"""Starbase Louisiana for the Flight 92 film: five launch complexes along the Gulf, each with two black launch towers and
their pads, a tank farm and a propellant plant, the coast road, the marsh and shoreline, the assembly building and the new
transporter (Ram's ask, Dec 29, 2026).

Nothing is built there yet. Everything follows SpaceX's Starbase Louisiana video (X, Aug 25, 2026), measured with cameras
fitted to five of its frames and scaled on a 144.5 m tower. SpaceX has published no pad plan and no distances, so every
position and size here is an estimate. Two pads per complex, with room on either side for more (Ram's choice).

World metres: +x runs east along the shore toward the assembly building, +y inland, the Gulf is at -y. The origin is the
launch mount of the first complex's eastern pad, the one Flight 92 leaves from.
"""
from __future__ import annotations

import math
import random
import sys
from pathlib import Path

try:                                  # importable without Blender so the tests can check the layout
    import bmesh
    import bpy
    from mathutils import Matrix, Vector
except ImportError:                   # pragma: no cover - outside Blender
    bmesh = bpy = Matrix = Vector = None

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import louisiana_sky as lsky  # noqa: E402

if bpy:
    import starship_scene as ss
    ss.VEHICLE.update(booster_h=80.5)                              # Starship V4; louisiana_v4 lengthens the ship
    import louisiana_v4 as v4  # noqa: F401
    import flight16_site as site
    import starbase_site as sb
    from flight16_sky import _G
    put, tube, bar, rails, empty = site.put, site.tube, site.bar, site.rails, site.empty

# --- Layout -------------------------------------------------------------------------------------------------------------
COMPLEXES = 5
SPACING = 3200.0               # between complexes
PAIR = 680.0                   # between the two towers of a complex
TOWER_IN = -625.0              # the tower row, measured inland from the middle of the tank farms
REACH = 27.0                   # tower centre to mount centre, toward the sea
COAST_ROAD = -225.0
PLANT_IN = 2420.0              # the propellant plants' row
FARM = (620.0, 270.0)          # a tank farm: along the shore, and inland
ASSEMBLY = (16900.0, 800.0)    # the assembly building's middle
BEND = 14400.0                 # where the coast road turns inland for it
SHORE = ((-1342, -1763), (-290, -1686), (886, -1573), (2694, -1401), (5240, -1233), (7759, -1242), (9762, -1448),
         (13001, -1227), (18388, -1096))

APRON = 2.0                    # the pads' concrete, above the marsh
SEA = -1.8
DECK = 20.0                    # top of the mount (18 m above its apron), the same height as flight16_film's
TOWER_W, TOWER_H = 13.0, 144.5 + APRON
CROWN_H = 8.6
BASE_H = 12.0                  # the tower's concrete foot
ARM_TOP = 125.5                # the chopsticks' upper chord
SHIP_ARM = 103.0               # the ship arm's walkway
TANK = "Louisiana"


def at(along, inland):
    """A layout point in world metres."""
    return along - PAIR / 2.0, inland - TOWER_IN + REACH


def pads():
    """World (x, y) of the ten launch mounts, west to east. The second one is the origin."""
    return [at(c * SPACING + s * PAIR / 2.0, TOWER_IN - REACH) for c in range(COMPLEXES) for s in (-1, 1)]


HERO = 1                       # the pad at the origin


def shore_points(seed=7, step=60.0, reach=60000.0):
    """The waterline from west to east in world metres: the measured points, joined smoothly, with small bays and points."""
    rnd = random.Random(seed)
    waves = [(rnd.uniform(0, 6.28), 6.2832 / L, a) for L, a in ((2300, 38), (900, 22), (430, 7), (210, 3))]
    pts, n = [], int(2 * reach / step)
    for i in range(n + 1):
        x = -reach + i * step
        if x <= SHORE[0][0]:
            y = SHORE[0][1] + 0.05 * (x - SHORE[0][0])
        elif x >= SHORE[-1][0]:
            y = SHORE[-1][1] - 0.02 * (x - SHORE[-1][0])
        else:
            k = next(j for j in range(len(SHORE) - 1) if SHORE[j + 1][0] >= x)
            (x0, y0), (x1, y1) = SHORE[k], SHORE[k + 1]
            f = (x - x0) / (x1 - x0)
            y = y0 + (y1 - y0) * f * f * (3 - 2 * f)
        y += sum(a * math.sin(w * x + p) for p, w, a in waves)
        pts.append(at(x, y))
    return pts


# --- Materials ----------------------------------------------------------------------------------------------------------
def _mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.node_tree.nodes.clear()
    return m, _G(m.node_tree)


def _out(m, g, shader):
    g.nt.links.new(shader, g.node("ShaderNodeOutputMaterial").inputs["Surface"])
    return m


def _bsdf(g, color, rough, spec=0.3, metal=0.0):
    b = g.node("ShaderNodeBsdfPrincipled")
    g.put(b.inputs["Base Color"], (*color, 1.0) if isinstance(color, tuple) else color)
    g.put(b.inputs["Roughness"], rough)
    g.put(b.inputs["Metallic"], metal)
    g.put(b.inputs["Specular IOR Level"], spec)
    return b


def steel(name="LaBlackSteel", c=(0.016, 0.016, 0.018), rough=0.5):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m, g = _mat(name)
    p = g.node("ShaderNodeNewGeometry").outputs["Position"]
    k = g.smooth(g.noise(p, 0.6, 6.0, 0.6), 0.35, 0.7, 0.75, 1.5)
    return _out(m, g, _bsdf(g, g.scale_rgb(c, k), rough, 0.4, 0.2).outputs[0])


def matt(name, c, rough=0.95):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m, g = _mat(name)
    k = g.smooth(g.noise(g.node("ShaderNodeNewGeometry").outputs["Position"], 0.09, 6.0, 0.65), 0.3, 0.7, 0.6, 1.4)
    return _out(m, g, _bsdf(g, g.scale_rgb(c, k), rough, 0.05).outputs[0])


def concrete(name="LaConcrete", c=(0.50, 0.48, 0.44)):
    return site.weathered(name, c, stain=(0.20, 0.17, 0.14), amount=0.45, scale=0.22)


def glow(name, c, k):
    return bpy.data.materials.get(name) or ss.mat_emit(name, c, k)


def white_light():
    return glow("LaWhite", (1.0, 0.97, 0.92), 14.0)


def orange_light():
    return glow("LaOrange", (1.0, 0.28, 0.03), 9.0)


def mat_land():
    """Dark marsh grass in long streaks, brown and olive, breaking up into open water further inland."""
    m, g = _mat("LaMarsh")
    p = g.node("ShaderNodeNewGeometry").outputs["Position"]
    xyz = g.node("ShaderNodeSeparateXYZ", Vector=p)
    y = xyz.outputs["Y"]
    streak = g.node("ShaderNodeMapping", Vector=p, Scale=(0.0045, 0.030, 1.0)).outputs[0]
    broad = g.node("ShaderNodeMapping", Vector=p, Scale=(0.0009, 0.0022, 1.0)).outputs[0]
    fine = g.node("ShaderNodeMapping", Vector=p, Scale=(0.020, 0.110, 1.0)).outputs[0]
    a, b = g.noise(streak, 1.0, 9.0, 0.68, 0.4), g.noise(broad, 1.0, 7.0, 0.6, 0.5)
    c, tuft = g.noise(fine, 1.0, 8.0, 0.70, 0.3), g.noise(p, 0.35, 5.0, 0.7)
    a = g.math("ADD", g.math("MULTIPLY", a, 0.55), g.math("MULTIPLY", c, 0.45))
    col = g.mix(g.smooth(a, 0.45, 0.555), (0.010, 0.011, 0.007), (0.130, 0.115, 0.052))
    col = g.mix(g.smooth(b, 0.44, 0.58, 0.0, 0.8), col, g.mix(g.smooth(a, 0.45, 0.56), (0.009, 0.016, 0.007), (0.085, 0.112, 0.030)))
    col = g.scale_rgb(col, g.smooth(tuft, 0.25, 0.75, 0.55, 1.45))
    shade = g.node("ShaderNodeTexImage")
    shade.image = picture("louisiana_shadow.jpg", True)
    shade.extension = "EXTEND"
    uv = g.node("ShaderNodeMapping", Vector=p, Location=(0.5, 0.5, 0.0), Scale=(1 / lsky.SPAN, 1 / lsky.SPAN, 1.0))
    g.put(shade.inputs["Vector"], uv.outputs[0])
    col = g.scale_rgb(col, g.mixf(shade.outputs["Color"], 0.28, 1.65))
    # Open water between the grass, only well inland of the coast road.
    pool = g.node("ShaderNodeMapping", Vector=p, Scale=(0.00042, 0.00095, 1.0), Rotation=(0.0, 0.0, 0.12)).outputs[0]
    n = g.math("ADD", g.math("MULTIPLY", g.noise(pool, 1.0, 10.0, 0.62, 0.7), 1.0),
               g.smooth(y, 3000.0, 6500.0, -0.35, 0.035))
    wet = g.smooth(n, 0.535, 0.542)
    bsdf = _bsdf(g, g.mix(wet, col, (0.030, 0.034, 0.030)), g.mixf(wet, 0.95, 0.10), g.mixf(wet, 0.08, 0.5))
    bump = g.node("ShaderNodeBump", Strength=0.5, Distance=0.5)
    g.put(bump.inputs["Height"], g.math("MULTIPLY", tuft, g.math("SUBTRACT", 1.0, wet)))
    g.nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return _out(m, g, bsdf.outputs[0])


def mat_grass(name="LaGrass", c=(0.026, 0.036, 0.010), d=(0.055, 0.050, 0.020)):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m, g = _mat(name)
    p = g.node("ShaderNodeNewGeometry").outputs["Position"]
    k = g.smooth(g.noise(p, 0.04, 8.0, 0.65), 0.35, 0.68)
    col = g.scale_rgb(g.mix(k, c, d), g.smooth(g.noise(p, 1.4, 4.0, 0.7), 0.25, 0.75, 0.6, 1.4))
    return _out(m, g, _bsdf(g, col, 0.95, 0.08).outputs[0])


def mat_sea(still=False):
    """The Gulf at first light: long low swell and ripples; ponds and canals lie nearly flat and pale."""
    m, g = _mat("LaPond" if still else "LaGulf")
    p = g.node("ShaderNodeNewGeometry").outputs["Position"]
    if still:
        b = _bsdf(g, (0.12, 0.10, 0.065), 0.16, 0.5)
        h, s, d = g.noise(p, 0.25, 4.0, 0.6), 0.06, 0.10
    else:
        tone = g.noise(g.node("ShaderNodeMapping", Vector=p, Scale=(0.0006, 0.0018, 1.0)).outputs[0], 1.0, 6.0, 0.6, 0.8)
        b = _bsdf(g, g.mix(g.smooth(tone, 0.35, 0.65), (0.012, 0.020, 0.024), (0.024, 0.036, 0.038)), 0.07, 0.5)
        w = g.node("ShaderNodeTexNoise")
        w.noise_dimensions, w.name = "4D", "Swell"
        m["swell_node"] = "Swell"
        for k, v in (("Scale", 1.0), ("Detail", 9.0), ("Roughness", 0.62), ("Distortion", 0.25)):
            w.inputs[k].default_value = v
        g.put(w.inputs["Vector"], g.node("ShaderNodeMapping", Vector=p, Scale=(0.022, 0.060, 1.0)).outputs[0])
        b.inputs["Specular Tint"].default_value = (0.52, 0.72, 0.86, 1.0)          # cooler than the land, as in the video
        h, s, d = w.outputs["Fac"], 1.0, 5.0
    bump = g.node("ShaderNodeBump", Strength=s, Distance=d)
    g.put(bump.inputs["Height"], h)
    g.nt.links.new(bump.outputs["Normal"], b.inputs["Normal"])
    return _out(m, g, b.outputs[0])


def mat_pool():
    """A floodlight's patch of light on the ground: brightest at its middle, gone at the edge."""
    m = bpy.data.materials.get("LaPool")
    if m:
        return m
    m, g = _mat("LaPool")
    uv = g.node("ShaderNodeTexCoord").outputs["UV"]
    d = g.vmath("LENGTH", g.vmath("SUBTRACT", uv, (0.5, 0.5, 0.0)))
    k = g.math("POWER", g.smooth(d, 0.0, 0.5, 1.0, 0.0), 2.4)
    em = g.node("ShaderNodeEmission", Color=(1.0, 0.95, 0.86, 1.0))
    g.put(em.inputs["Strength"], g.math("MULTIPLY", k, 1.1))
    add = g.node("ShaderNodeAddShader")
    g.nt.links.new(em.outputs[0], add.inputs[0])
    g.nt.links.new(g.node("ShaderNodeBsdfTransparent").outputs[0], add.inputs[1])
    m["no_haze"] = True
    return _out(m, g, add.outputs[0])


HAZE = (0.27, 0.225, 0.195)


def haze_all(length=36000.0):
    """Fade everything into the horizon's colour with distance, warmer and brighter toward the sun."""
    s = lsky.sun_dir()
    for m in list(bpy.data.materials):
        if not m.use_nodes or m.get("no_haze") or m.get("hazed") or m.get("exhaust"):
            continue
        out = next((n for n in m.node_tree.nodes if n.type == "OUTPUT_MATERIAL" and n.inputs["Surface"].is_linked), None)
        if not out or out.inputs["Volume"].is_linked or any(n.type == "BSDF_TRANSPARENT" for n in m.node_tree.nodes):
            continue
        g = _G(m.node_tree)
        src = out.inputs["Surface"].links[0].from_socket
        lp = g.node("ShaderNodeLightPath")
        view = g.node("ShaderNodeNewGeometry").outputs["Incoming"]
        cs = g.math("MULTIPLY", g.vmath("DOT_PRODUCT", view, s), -1.0)
        near = g.math("EXPONENT", g.math("DIVIDE", g.math("SUBTRACT", cs, 1.0), 0.22))
        em = g.node("ShaderNodeEmission")
        g.put(em.inputs["Color"], g.add_rgb((*HAZE, 1.0), g.scale_rgb((0.46, 0.27, 0.10), near)))
        veil = g.math("SUBTRACT", 1.0, g.math("EXPONENT", g.math("DIVIDE", lp.outputs["Ray Length"], -length)))
        mix = g.node("ShaderNodeMixShader")
        g.put(mix.inputs[0], g.math("MULTIPLY", veil, lp.outputs["Is Camera Ray"]))
        g.nt.links.new(src, mix.inputs[1])
        g.nt.links.new(em.outputs[0], mix.inputs[2])
        g.nt.links.new(mix.outputs[0], out.inputs["Surface"])
        m["hazed"] = True


SKY_DIRS = (HERE / "louisiana", Path("/tmp/sky"))


def picture(name, data=False):
    for d in SKY_DIRS:
        if (d / name).exists():
            im = bpy.data.images.load(str(d / name), check_existing=True)
            im.colorspace_settings.name = "Non-Color"
            return im
    raise SystemExit(f"{name} is missing: run python3 tools/blender/louisiana_sky.py tools/blender/louisiana")


def world(strength=1.0, sun=3.6):
    """The baked sky, and a sun lamp where its sun stands."""
    w = bpy.data.worlds.new("LouisianaSky")
    bpy.context.scene.world = w
    w.use_nodes = True
    w.node_tree.nodes.clear()
    g = _G(w.node_tree)
    d = g.node("ShaderNodeSeparateXYZ", Vector=g.node("ShaderNodeTexCoord").outputs["Generated"])
    x, y, z = d.outputs["X"], d.outputs["Y"], d.outputs["Z"]
    u = g.math("ADD", g.math("DIVIDE", g.math("ARCTAN2", y, x), 2 * math.pi), 0.5)
    el = g.math("DIVIDE", g.math("ARCSINE", g.math("MAXIMUM", z, 0.0)), math.radians(lsky.UP_MAX))
    v = g.math("SQRT", g.math("MAXIMUM", el, 2e-6))
    t = g.node("ShaderNodeTexImage")
    t.image, t.extension = picture("louisiana_sky.jpg"), "EXTEND"
    g.put(t.inputs["Vector"], g.node("ShaderNodeCombineXYZ", X=u, Y=v).outputs[0])
    sq = g.vmath("MULTIPLY", t.outputs["Color"], t.outputs["Color"])
    bg = g.node("ShaderNodeBackground")
    g.put(bg.inputs["Color"], g.scale_rgb(sq, 4.0))
    bg.inputs["Strength"].default_value = strength
    g.nt.links.new(bg.outputs[0], g.node("ShaderNodeOutputWorld").inputs["Surface"])
    lamp = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
    lamp.data.angle, lamp.data.energy, lamp.data.color = math.radians(1.2), sun, (1.0, 0.80, 0.57)
    lamp.rotation_euler = Vector(lsky.sun_dir()).to_track_quat("Z", "Y").to_euler()
    bpy.context.collection.objects.link(lamp)
    return lamp


# --- Shapes -------------------------------------------------------------------------------------------------------------
def sweep(name, path, profile, mat, close=False):
    """Carry a cross-section, points (offset to the left, height), along a line on the ground."""
    bm, prev = bmesh.new(), None
    p = [Vector((*q[:2], 0.0)) for q in path]
    for i, q in enumerate(p):
        d = (p[min(i + 1, len(p) - 1)] - p[max(i - 1, 0)]).normalized()
        left = Vector((-d.y, d.x, 0.0))
        k = 1.0
        if 0 < i < len(p) - 1:
            k = 1.0 / max(0.5, left.dot(Vector((-(q - p[i - 1]).normalized().y, (q - p[i - 1]).normalized().x, 0.0))))
        ring = [bm.verts.new(q + left * (o * k) + Vector((0, 0, z))) for o, z in profile]
        if prev:
            for a in range(len(ring) - 1):
                bm.faces.new((prev[a + 1], prev[a], ring[a], ring[a + 1]))
        prev = ring
    return put(name, bm, mat)


def curve(pts, n=8):
    """The same line with its corners rounded."""
    out = [Vector(pts[0])]
    for a, b, c in zip(pts, pts[1:], pts[2:]):
        a, b, c = Vector(a), Vector(b), Vector(c)
        r = min((b - a).length, (c - b).length) * 0.45
        s, e = b + (a - b).normalized() * r, b + (c - b).normalized() * r
        out += [(1 - k / n) ** 2 * s + 2 * (k / n) * (1 - k / n) * b + (k / n) ** 2 * e for k in range(n + 1)]
    return out + [Vector(pts[-1])]


def pools(name, spots):
    """Patches of floodlight on the ground: (x, y, z, half length, half width, heading)."""
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    for x, y, z, a, b, h in spots:
        c, s = math.cos(h), math.sin(h)
        vs = [bm.verts.new((x + u * a * c - v * b * s, y + u * a * s + v * b * c, z)) for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        f = bm.faces.new(vs)
        for lp, q in zip(f.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
            lp[uv].uv = q
    ob = ss.new_obj(name, bm, mat_pool(), smooth=False)
    ob.visible_shadow = False
    return ob


def slab(bm, x0, x1, y0, y1, z0, z1, lean=0.0):
    """A block whose sides lean in by `lean` at the top."""
    lo = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)]
    hi = [(x0 + lean, y0 + lean, z1), (x1 - lean, y0 + lean, z1), (x1 - lean, y1 - lean, z1), (x0 + lean, y1 - lean, z1)]
    ss.prism(bm, [lo, hi])


def side_prism(bm, outline, x0, x1):
    """An outline in (y, z) carried from x0 to x1."""
    ss.prism(bm, [[(x0, y, z) for y, z in outline], [(x1, y, z) for y, z in outline]])


# --- Pad ----------------------------------------------------------------------------------------------------------------
def build_tower():
    """The black launch tower: a square lattice with V bracing, clad low down, on a white concrete foot, under a slab of
    a crown that slopes up from underneath on the land side. Its middle stands REACH inland of the mount."""
    y0, h, z0, z1 = REACH, TOWER_W / 2, APRON + BASE_H, TOWER_H - CROWN_H
    bm, thin, clad = bmesh.new(), bmesh.new(), bmesh.new()
    c = h - 1.1
    for sx in (-1, 1):
        for sy in (-1, 1):
            ss.box(bm, (sx * c, y0 + sy * c, (z0 + z1) / 2), (2.2, 2.2, z1 - z0))
    n = 23
    step = (z1 - z0) / n
    for i in range(n + 1):
        z = z0 + i * step
        for s in (-1, 1):
            ss.box(bm, (0, y0 + s * c, z), (2 * c, 0.75, 0.7))
            ss.box(bm, (s * c, y0, z), (0.75, 2 * c, 0.7))
        if i == n:
            break
        for s in (-1, 1):                                   # a V in every bay, its point on the beam below
            for t in (-1, 1):
                bar(bm, (t * (c - 1.0), y0 + s * c, z + step - 0.3), (0, y0 + s * c, z + 0.3), 0.6, 0.6)
                bar(bm, (s * c, y0 + t * (c - 1.0), z + step - 0.3), (s * c, y0, z + 0.3), 0.6, 0.6)
        if i % 3 == 2:                                      # a floor with a handrail every third bay
            ss.box(thin, (0, y0, z + 0.45), (2 * c - 2, 2 * c - 2, 0.12))
            q = c + 2.0
            for s in (-1, 1):
                ss.box(thin, (s * (c + 1.6), y0, z + 0.4), (1.0, 2 * c + 2.2, 0.15))
                rails(thin, [(s * q, y0 - q, z + 0.5), (s * q, y0 + q, z + 0.5)], w=0.07)
    # Lift shaft, stairs, risers and hoist cables inside and down the land side.
    ss.box(thin, (2.2, y0 + 1.4, (z0 + z1) / 2), (2.6, 2.6, z1 - z0))
    for i in range(n * 2):
        z = z0 + i * step / 2
        s = 1 if i % 2 else -1
        bar(thin, (-2.6, y0 - 2.4 * s, z), (-2.6, y0 + 2.4 * s, z + step / 2), 1.1, 0.16)
    for k in range(5):
        tube(thin, (-c + 1.9 + 0.55 * k, y0 + c - 1.5, z0), (-c + 1.9 + 0.55 * k, y0 + c - 1.5, 96.0 + 4 * k), 0.17, 8)
    for x in (-1.2, -0.5, 0.5, 1.2):
        tube(thin, (x, y0 - h - 0.7, ARM_TOP), (x, y0 - h - 0.7, z1), 0.06, 6)
        tube(thin, (x, y0 + h + 1.6, APRON), (x, y0 + h + 1.6, z1), 0.05, 6)
    # Dark cladding low down, higher on the sea side.
    ss.box(clad, (0, y0, z0 + 14.0), (2 * c - 0.6, 2 * c - 0.6, 28.0))
    ss.box(clad, (1.6, y0 - 1.5, z0 + 21.0), (2 * c - 4.0, 2 * c - 3.6, 42.0))
    # The crown.
    roof = bmesh.new()
    top, low = TOWER_H, TOWER_H - CROWN_H
    side_prism(roof, [(y0 - 11.6, top), (y0 - 11.6, low), (y0 + 4.2, low + 0.4), (y0 + 11.8, top - 3.3), (y0 + 11.8, top)], -8.6, 8.6)
    for x in (-8.68, 8.68):
        for k in range(12):
            ss.box(roof, (x, y0 - 10.8 + 1.9 * k, top - 2.0), (0.14, 0.12, 3.4))
    rails(thin, [(-8.4, y0 - 11.4, top), (8.4, y0 - 11.4, top), (8.4, y0 + 11.6, top), (-8.4, y0 + 11.6, top), (-8.4, y0 - 11.4, top)], w=0.07)
    ss.box(thin, (3.0, y0 + 3.0, top + 0.9), (4.0, 3.0, 1.8))
    tube(thin, (-6.5, y0 - 9, top), (-6.5, y0 - 9, top + 7), 0.09, 6)
    lamps = bmesh.new()
    bar(lamps, (-7.4, y0 + 6.0, low + 1.5), (-7.4, y0 + 10.4, top - 4.05), 0.7, 0.5)
    bar(lamps, (7.4, y0 + 6.0, low + 1.5), (7.4, y0 + 10.4, top - 4.05), 0.7, 0.5)
    for y in (-3.4, 3.4):
        ss.box(lamps, (0, y0 + y, low - 0.12), (9.0, 0.5, 0.2))
    for x in (-8.0, 8.0):
        ss.box(lamps, (x, y0 - 1.0, low - 0.12), (0.4, 7.5, 0.2))
    # Concrete foot: corner piers, a band between them, and a sloped shoulder up to the steel.
    foot, b = bmesh.new(), 10.0
    for sx in (-1, 1):
        for sy in (-1, 1):
            ss.box(foot, (sx * (b - 1.2), y0 + sy * (b - 1.2), APRON + 3.9), (2.4, 2.4, 7.8))
    ss.box(foot, (0, y0, APRON + 1.9), (2 * b - 2.2, 2 * b - 2.2, 3.8))
    ss.box(clad, (0, y0, APRON + 4.0), (2 * b - 4.2, 2 * b - 4.2, 7.6))
    ss.box(foot, (0, y0, APRON + 6.4), (2 * b - 1.6, 2 * b - 1.6, 1.5))
    slab(foot, -b, b, y0 - b, y0 + b, APRON + 7.8, APRON + BASE_H + 0.2, 2.6)
    return [put("TowerSteel", bm, steel()), put("TowerFit", thin, steel("LaFit", (0.035, 0.034, 0.033), 0.6)),
            put("TowerClad", clad, steel("LaClad", (0.012, 0.012, 0.013), 0.42)), put("TowerCrown", roof, steel("LaCrown", (0.020, 0.020, 0.022), 0.45)),
            put("TowerLamps", lamps, white_light()), put("TowerFoot", foot, concrete())]


def build_arm(side):
    """One chopstick, about its hinge on the tower's sea face: level top chord, a shallow truss at the vehicle, and a long
    strut down to the foot of the carriage."""
    bm = bmesh.new()
    top, y1 = 0.0, -29.5
    for x in (-0.9, 0.9):
        ss.box(bm, (x, y1 / 2, top - 0.35), (0.55, -y1, 0.7))
        ss.box(bm, (x, (-14.4 + y1 + 3.0) / 2, top - 6.4), (0.5, -(y1 + 3.0) - 14.4, 0.6))
        bar(bm, (x, -0.4, top - 15.0), (x, -14.6, top - 6.4), 0.65, 0.65)
        zig = [(-1.0, -15.0), (-4.2, -0.4), (-9.2, -9.7), (-6.0, -0.4), (-9.2, -9.7), (-10.4, -0.4), (-14.6, -6.4), (-14.6, -0.4), (-19.2, -6.4),
               (-19.2, -0.4), (-23.4, -6.4), (-23.4, -0.4), (-26.4, -6.4), (-26.4, -0.4)]
        for (a, za), (b, zb) in zip(zig, zig[1:]):
            bar(bm, (x, a, top + za), (x, b, top + zb), 0.42, 0.42)
    for y in (-2, -6, -10.4, -14.6, -19.2, -23.4, -26.4, -29.3):
        ss.box(bm, (0, y, top - 0.35), (1.8, 0.4, 0.4))
        if y < -14:
            ss.box(bm, (0, max(y, -26.4), top - 6.4), (1.8, 0.4, 0.4))
    ss.box(bm, (-side * 0.75, -20.5, top + 0.45), (0.75, 17.0, 0.7))            # the catch rail, on the vehicle's side
    ss.box(bm, (0, y1 / 2, top + 0.05), (2.4, -y1, 0.1))
    rails(bm, [(side * 1.15, 0, top + 0.1), (side * 1.15, y1, top + 0.1)], w=0.06)
    ss.box(bm, (side * 0.6, -26.9, top - 8.5), (0.3, 0.3, 4.4))
    return put("Arm", bm, steel())


def build_carriage():
    """The frame that carries the chopsticks up and down the tower's sea face, in tower-top chord heights."""
    bm, y = bmesh.new(), REACH - TOWER_W / 2
    for sx in (-1, 1):
        ss.box(bm, (sx * 6.2, y - 0.9, ARM_TOP - 7.8), (1.2, 1.3, 17.6))
        ss.box(bm, (sx * 7.3, REACH, ARM_TOP - 0.7), (1.1, TOWER_W + 3.4, 1.3))
        ss.box(bm, (sx * 7.3, REACH, ARM_TOP - 15.6), (1.1, TOWER_W + 3.4, 1.1))
        bar(bm, (sx * 5.6, y - 0.9, ARM_TOP - 1), (-sx * 5.6, y - 0.9, ARM_TOP - 15.0), 0.6, 0.6)
    for z in (-0.6, -8.0, -15.6):
        ss.box(bm, (0, y - 0.9, ARM_TOP + z), (13.4, 1.2, 1.0))
        ss.box(bm, (0, REACH + TOWER_W / 2 + 1.1, ARM_TOP + (z if z != -8.0 else -0.6)), (15.6, 1.0, 1.0))
    ss.box(bm, (3.5, y - 1.6, ARM_TOP + 2.0), (2.6, 2.0, 3.4))
    return put("Carriage", bm, steel())


def build_ship_arm():
    """The ship's arm, about its hinge at the tower's corner, pointing down -y: an open walkway on a solid bracket."""
    bm, L = bmesh.new(), 14.0
    for x in (-1.5, 1.5):
        ss.box(bm, (x, -L / 2, 0.0), (0.4, L, 0.5))
        ss.box(bm, (x, -L / 2, 2.6), (0.3, L, 0.3))
        for k in range(7):
            ss.beam(bm, (x, -2.0 * k, 0), (x, -2.0 * k - (2.0 if k % 2 else 0), 2.6), 0.22)
            ss.beam(bm, (x, -2.0 * k, 2.6), (x, -2.0 * k - 2.0, 0), 0.16)
    ss.box(bm, (0, -L / 2, 0.1), (3.0, L, 0.15))
    side_prism(bm, [(0.2, -0.2), (0.2, -6.4), (-1.4, -6.4), (-7.2, -1.6), (-7.2, -0.2)], -0.8, 0.8)
    rails(bm, [(-1.6, 0, 2.7), (-1.6, -L, 2.7)], w=0.06)
    rails(bm, [(1.6, 0, 2.7), (1.6, -L, 2.7)], w=0.06)
    ss.box(bm, (0, -L - 0.2, 0.9), (2.4, 1.0, 2.4))                               # the head with the connectors
    for k in range(5):
        tube(bm, (-1.0 + 0.5 * k, 0, 0.45), (-1.0 + 0.5 * k, -L, 0.45), 0.16, 8)
    return put("ShipArm", bm, steel())


def build_mount():
    """The launch mount: a pale concrete box, open on both sides along the shore for the fire to leave by, with a curved
    wall banked against its sea side and a steel ring on top."""
    bm, z0, w = bmesh.new(), APRON, 10.8
    deck = DECK - 0.4
    for sx in (-1, 1):
        for sy in (-1, 1):
            ss.box(bm, (sx * (w - 1.7), sy * (w - 1.7), (z0 + deck) / 2), (3.4, 3.4, deck - z0))
    for s in (-1, 1):
        ss.box(bm, (0, s * (w - 1.2), (z0 + deck) / 2), (2 * w - 4, 2.0, deck - z0))      # shut toward the tower and the sea
        ss.box(bm, (s * (w - 1.3), 0, deck - 3.8), (2.2, 2 * w - 4, 7.6))                   # a deep lintel over each opening
    # The deck, as a square plate with a round hole.
    n, hole = 64, 6.4
    rings = []
    for z in (deck - 1.6, deck):
        inner = [bm.verts.new((hole * math.cos(2 * math.pi * i / n), hole * math.sin(2 * math.pi * i / n), z)) for i in range(n)]
        outer = []
        for i in range(n):
            c, s = math.cos(2 * math.pi * i / n), math.sin(2 * math.pi * i / n)
            k = (w + 0.7) / max(abs(c), abs(s))
            outer.append(bm.verts.new((c * k, s * k, z)))
        rings.append((inner, outer))
    for i in range(n):
        j = (i + 1) % n
        (a, b), (c, d) = rings
        bm.faces.new((c[i], d[i], d[j], c[j]))
        bm.faces.new((a[j], b[j], b[i], a[i]))
        bm.faces.new((b[i], b[j], d[j], d[i]))
        bm.faces.new((a[j], a[i], c[i], c[j]))
    out = [put("MountBox", bm, concrete())]
    wall = bmesh.new()                                                                   # the curved wall on the sea side
    side_prism(wall, [(-9.4, z0), (-9.4, DECK + 3.6), (-12.6, DECK + 3.4), (-16.0, DECK + 1.4), (-17.6, DECK - 1.6), (-17.9, 12.5),
                      (-19.4, 9.0), (-21.6, 6.0), (-22.4, 3.6), (-23.4, z0)], -8.0, 8.0)
    out.append(put("MountWall", wall, concrete("LaConcreteDark", (0.40, 0.39, 0.37))))
    ring = bmesh.new()
    ss.lathe(ring, [(5.3, DECK - 1.4), (5.3, DECK + 0.25), (6.9, DECK + 0.25), (7.2, DECK - 0.3), (7.2, DECK - 0.5)], (0, 0, 0), 64)
    for i in range(20):                                                                  # hold-down clamps
        a = 2 * math.pi * (i + 0.5) / 20
        ss.box(ring, (5.3 * math.cos(a), 5.3 * math.sin(a), DECK + 0.5), (1.1, 0.7, 0.9), Matrix.Rotation(a, 3, "Z"))
    for s in (-1, 1):                                                                    # pipes and a gantry in the openings
        for z, r in ((4.2, 0.25), (6.6, 0.32)):
            tube(ring, (s * 9.6, -7.2, APRON + z), (s * 9.6, 7.2, APRON + z), r, 10)
    ss.box(ring, (6.6, 6.6, DECK + 1.2), (2.2, 2.2, 2.6))
    rails(ring, [(-w, -w, DECK - 0.4), (-w, w, DECK - 0.4), (w, w, DECK - 0.4), (w, -w, DECK - 0.4)], w=0.07)
    out.append(put("MountSteel", ring, steel("LaMountSteel", (0.055, 0.05, 0.045), 0.5)))
    wedge = bmesh.new()                                                                   # the ridge that splits the fire
    prof = [(-9.5, 0.3), (-6.0, 1.2), (-3.0, 3.4), (-0.6, 7.6), (0.6, 7.6), (3.0, 3.4), (6.0, 1.2), (9.5, 0.3), (9.5, 0.0), (-9.5, 0.0)]
    ss.prism(wedge, [[(x, y, APRON + z) for x, z in prof] for y in (-8.0, 8.0)])
    out.append(put("Wedge", wedge, steel("LaWedge", (0.07, 0.065, 0.06), 0.45)))
    lamps = bmesh.new()
    for s in (-1, 1):
        ss.box(lamps, (s * (w - 2.6), 0, deck - 7.75), (0.3, 11.0, 0.16))
    out.append(put("MountLamps", lamps, white_light()))
    return out


def mat_apron():
    m = bpy.data.materials.get("LaApron")
    if m:
        return m
    m, g = _mat("LaApron")
    p = g.node("ShaderNodeTexCoord").outputs["Object"]
    r = g.vmath("LENGTH", p)
    xyz = g.node("ShaderNodeSeparateXYZ", Vector=p)
    n = g.noise(p, 0.12, 8.0, 0.65)
    jx = g.math("PINGPONG", xyz.outputs["X"], 3.8)
    jy = g.math("PINGPONG", xyz.outputs["Y"], 3.8)
    joint = g.smooth(g.math("MINIMUM", jx, jy), 0.05, 0.11, 0.55, 1.0)
    col = g.scale_rgb(g.mix(g.smooth(n, 0.35, 0.7), (0.25, 0.24, 0.22), (0.17, 0.16, 0.145)), joint)
    burn = g.math("MULTIPLY", g.math("EXPONENT", g.math("DIVIDE", r, -26.0)), g.smooth(n, 0.2, 0.7, 0.5, 1.1))
    col = g.mix(burn, col, (0.045, 0.038, 0.032))
    wet = g.smooth(g.noise(p, 0.05, 5.0, 0.6), 0.50, 0.60)
    return _out(m, g, _bsdf(g, col, g.mixf(wet, 0.75, 0.22), 0.4).outputs[0])


APRON_R = 58.0


def build_apron():
    bm = bmesh.new()
    ss.lathe(bm, [(0.02, APRON), (APRON_R, APRON), (APRON_R + 0.1, APRON - 0.4)], (0, 0, 0), 96)
    out = [put("Apron", bm, mat_apron())]
    bm = bmesh.new()                                      # the grass mound, a ditch round it, and a second low bank
    ss.lathe(bm, [(APRON_R, APRON - 0.15), (APRON_R + 6, APRON - 0.2), (APRON_R + 20, 0.5), (APRON_R + 27, 0.12), (APRON_R + 34, 0.2),
                  (APRON_R + 44, 1.1), (APRON_R + 50, 1.0), (APRON_R + 66, 0.06)], (0, 0, 0), 120)
    out.append(put("Mound", bm, mat_grass()))
    bm, spots = bmesh.new(), []
    for i in range(10):                                   # floodlights at the apron's edge, shining along the ground
        a = 2 * math.pi * (i + 0.5) / 10
        c, s = math.cos(a), math.sin(a)
        ss.box(bm, ((APRON_R - 2) * c, (APRON_R - 2) * s, APRON + 0.8), (0.5, 2.4, 0.5), Matrix.Rotation(a, 3, "Z"))
        spots.append(((APRON_R - 15) * c, (APRON_R - 15) * s, APRON + 0.06, 21, 9, a))
    out.append(put("PadLamps", bm, white_light()))
    out.append(pools("PadPools", spots))
    return out


ARM_HINGE = 6.2


class Pad:
    """A pad with its own moving parts. Others share its meshes."""

    def __init__(self, xy=(0.0, 0.0), like=None):
        self.root = empty("Pad", (*xy, 0.0))
        if like is None:
            self.fixed = build_tower() + [build_carriage()] + build_mount() + build_apron()
            self.arms = [build_arm(s) for s in (-1, 1)]
            self.ship_arm = build_ship_arm()
        else:
            self.fixed, self.arms = [_copy(o) for o in like.fixed], [_copy(o) for o in like.arms]
            self.ship_arm = _copy(like.ship_arm)
        self.carriage = next(o for o in self.fixed if "arriage" in o.name)
        for o in self.fixed + self.arms + [self.ship_arm]:
            o.parent = self.root
        y = REACH - TOWER_W / 2 - 1.2
        for s, o in zip((-1, 1), self.arms):
            o.location = (s * ARM_HINGE, y, ARM_TOP)
        self.ship_arm.location = (-4.4, y + 0.6, SHIP_ARM)
        self.pose()

    def pose(self, opened=0.0, swung=0.0):
        """opened: the chopsticks, 0 round the vehicle to 1 wide apart. swung: the ship arm, 0 at the ship to 1 clear."""
        for s, o in zip((-1, 1), self.arms):
            o.rotation_euler.z = s * math.radians(38.0) * opened
        self.ship_arm.rotation_euler.z = math.radians(16.0) - math.radians(100.0) * swung

    def raise_arms(self, dz):
        """The chopsticks and their carriage, dz metres above their place in the catch (below it: negative)."""
        self.carriage.location.z = dz
        for o in self.arms:
            o.location.z = ARM_TOP + dz


def _copy(o):
    c = bpy.data.objects.new(o.name, o.data)
    c.location, c.rotation_euler, c.scale = o.location, o.rotation_euler, o.scale
    c.visible_shadow = o.visible_shadow
    bpy.context.collection.objects.link(c)
    return c


# --- Tank farms and plants ----------------------------------------------------------------------------------------------
def _dish(bm, x, y, z, r, axis, half):
    """A tank with domed ends, lying along x or y, or standing on z."""
    m = Matrix.Translation((x, y, z)) @ {"x": Matrix.Rotation(math.pi / 2, 4, "Y"), "y": Matrix.Rotation(math.pi / 2, 4, "X"), "z": Matrix()}[axis]
    b2 = bmesh.new()
    prof = [(0.02, -half)] + [(r * math.sin(a), -half + r * 0.5 * (1 - math.cos(a))) for a in (0.5, 1.0, 1.57)]
    prof += [(p, -z) for p, z in reversed(prof)]
    ss.lathe(b2, prof, (0, 0, 0), 20)
    bmesh.ops.transform(b2, matrix=m, verts=b2.verts[:])
    me = bpy.data.meshes.new("t")
    b2.to_mesh(me)
    b2.free()
    bm.from_mesh(me)
    bpy.data.meshes.remove(me)


def build_farm():
    """One tank farm about its middle: two broad low slabs, lit along their edges, joined by a lane of tanks and pipes."""
    L, D = FARM
    deck, lamps, tanks, frame_ = bmesh.new(), bmesh.new(), bmesh.new(), bmesh.new()
    x0 = L / 2 - 205.0
    for s in (-1, 1):
        a, b = sorted((s * x0, s * L / 2))
        slab(deck, a, b, -D / 2, D / 2, 0.0, 5.0, 7.0)
        slab(deck, a + 14, b - 14, -D / 2 + 16, D / 2 - 40, 5.0, 7.2, 3.0)
        ss.box(lamps, ((a + b) / 2, -D / 2 + 4.2, 3.6), (178, 0.8, 1.6))          # toward the sea
        for y, l in ((-D / 4 - 10, 96), (D / 4 + 6, 86)):                          # and on the faces along the lane
            ss.box(lamps, (s * (x0 + 4.0), y, 3.6), (0.8, l, 1.4))
        ss.box(lamps, (s * (x0 + 46), 0, 7.6), (74, 2.2, 0.9))
    rnd = random.Random(30)
    for i in range(15):                                                          # tanks lying across the lane, in two ranks
        x = -98.0 + i * 14.0
        for y in (-24.0, 24.0):
            if rnd.random() < 0.9:
                _dish(tanks, x, y + rnd.uniform(-1, 1), 5.0, 3.1, "y", 14.0)
                for q in (-8, 8):
                    ss.box(frame_, (x, y + q, 1.4), (4.6, 1.0, 2.8))
    for i in range(12):                                                          # upright ones outside them
        x = -92.0 + i * 17.0
        for y in (-52.0, 52.0):
            if rnd.random() < 0.72:
                h = rnd.choice((8.0, 10.5, 13.0))
                _dish(tanks, x, y, h, rnd.choice((2.6, 3.4, 4.6)), "z", h)
    for i in range(5):
        x, y, r = -80 + i * 40 + rnd.uniform(-8, 8), rnd.choice((-72, 72)), rnd.uniform(5, 7)
        bmesh.ops.create_uvsphere(tanks, u_segments=20, v_segments=12, radius=r, matrix=Matrix.Translation((x, y, r + 2)))
        for k in range(6):
            a = k * math.pi / 3
            tube(frame_, (x + r * .8 * math.cos(a), y + r * .8 * math.sin(a), 0), (x + r * .9 * math.cos(a), y + r * .9 * math.sin(a), r + 2), 0.2, 6)
    for y in (-5.5, 5.5):                                                         # pipe racks down the middle
        for lev in (4.5, 7.0):
            for k in range(4):
                tube(frame_, (-x0 - 60, y - 1.8 + 1.2 * k, lev + 0.4), (x0 + 60, y - 1.8 + 1.2 * k, lev + 0.4), 0.32, 8)
        for i in range(38):
            x = -x0 - 55 + i * 8.7
            ss.box(frame_, (x, y, 7.0), (0.35, 5.0, 0.35))
            for s in (-2.4, 2.4):
                ss.box(frame_, (x, y + s, 3.6), (0.35, 0.35, 7.2))
    for i in range(26):
        x, y = rnd.uniform(-x0 + 5, x0 - 5), rnd.choice((-1, 1)) * rnd.uniform(62, 96)
        ss.box(frame_, (x, y, 2.0), (rnd.uniform(4, 11), rnd.uniform(3, 8), 4.0))
        ss.box(lamps, (x, y, 7.0), (0.5, 0.5, 0.4))
        tube(frame_, (x, y, 4), (x, y, 7), 0.1, 6)
    ground = bmesh.new()
    ss.box(ground, (0, 0, 0.2), (2 * x0 + 30, D - 60, 0.3))
    spots = [(rnd.uniform(-x0, x0), rnd.uniform(-90, 90), 0.42, rnd.uniform(16, 34), rnd.uniform(12, 24), 0.0) for _ in range(14)]
    spots += [(s * (L / 2 - 102), -D / 2 - 5, 0.3, 110, 16, 0.0) for s in (-1, 1)]
    return [put("FarmSlab", deck, steel("LaSlab", (0.085, 0.092, 0.105), 0.5)), put("FarmLamps", lamps, white_light()),
            put("FarmTanks", tanks, site.paint("LaTank", (0.72, 0.71, 0.69), 0.38, 0.1), smooth=True),
            put("FarmFrames", frame_, site.paint("LaPipe", (0.33, 0.33, 0.33), 0.5, 0.4)),
            put("FarmGround", ground, concrete("LaYard", (0.22, 0.21, 0.19))), pools("FarmPools", spots)]


def build_plant():
    """One propellant plant about its middle: blocks of cold boxes, columns, tanks and sheds between lit service roads."""
    rnd = random.Random(8)
    white, grey, lamps, yard, spots = bmesh.new(), bmesh.new(), bmesh.new(), bmesh.new(), []
    slab(yard, -350, 350, -250, 250, 0.0, 1.2, 4.0)
    for i in range(7):
        for j in range(5):
            cx, cy = -300 + i * 100, -200 + j * 100
            kind = rnd.choice("abccdde")
            if kind == "a":                                                        # cold boxes and columns
                for k in range(3):
                    h = rnd.uniform(28, 58)
                    ss.box(white, (cx - 26 + 24 * k, cy, h / 2), (11, 11, h))
                    tube(white, (cx - 16 + 24 * k, cy + 14, 0), (cx - 16 + 24 * k, cy + 14, h * 0.8), 2.2, 14)
            elif kind == "b":
                for k in range(2):
                    r = rnd.uniform(13, 17)
                    tube(white, (cx - 20 + 40 * k, cy, 0), (cx - 20 + 40 * k, cy, 20), r, 32)
            elif kind == "c":
                for k in range(6):
                    _dish(white, cx - 30 + 12 * k, cy + 10, 5.0, 3.4, "y", 19.0)
            elif kind == "d":
                ss.box(grey, (cx, cy + 8, 7), (64, 34, 14))
                for k in range(5):
                    tube(grey, (cx - 24 + 12 * k, cy + 8, 14), (cx - 24 + 12 * k, cy + 8, 17), 4.0, 16)
            else:
                for k in range(3):
                    r = 9.0
                    bmesh.ops.create_uvsphere(white, u_segments=20, v_segments=12, radius=r, matrix=Matrix.Translation((cx - 26 + 26 * k, cy, r + 3)))
            for y in (-33, 36):
                for k in range(3):
                    tube(grey, (cx - 48, cy + y + 1.4 * k, 6 + k % 2), (cx + 48, cy + y + 1.4 * k, 6 + k % 2), 0.5, 6)
            for k in range(4):
                x, y = cx + rnd.uniform(-45, 45), cy + rnd.uniform(-45, 45)
                tube(grey, (x, y, 0), (x, y, 11), 0.25, 6)
                ss.box(lamps, (x, y, 11.2), (1.2, 1.2, 0.6))
                spots.append((x, y, 1.4, 30, 24, 0.0))
    return [put("PlantWhite", white, site.paint("LaTank", (0.72, 0.71, 0.69), 0.38, 0.1), smooth=True),
            put("PlantGrey", grey, site.paint("LaPipe", (0.33, 0.33, 0.33), 0.5, 0.4)), put("PlantLamps", lamps, white_light()),
            put("PlantYard", yard, concrete("LaYard", (0.22, 0.21, 0.19))), pools("PlantPools", spots)]


# --- Assembly building --------------------------------------------------------------------------------------------------
HALL = (318.0, 170.0, 118.0)      # its front, facing the pads, then depth and height


def build_assembly():
    """The assembly building: a Gigabay with three doors (the one at Starbase in Texas has two). Read off close views of
    SpaceX's video: a flat dark front 2.8 times as wide as it is high, three tall narrow openings a third of the way
    apart and five sixths of its height, each a full-height bright wall on the left and stacked work floors on the right,
    lamps along the roof's edge, a curved line of light across the front, a pale roof, and long low sheds behind."""
    x, y = at(*ASSEMBLY)
    W, D, H = HALL
    dark, lit, inner, low, floor, roof, steel_ = (bmesh.new() for _ in range(7))

    def across(f):                                                   # share of the front, from the inland (left) corner
        return y + W / 2 - f * W
    doors, w, h = (0.227, 0.494, 0.763), 35.0, 98.0
    edges = [y + W / 2] + [across(d) + s * w / 2 for d in doors for s in (1, -1)] + [y - W / 2]
    for a, b in zip(edges[::2], edges[1::2]):
        ss.box(dark, (x + 2, (a + b) / 2, H / 2), (4, a - b, H))
        n = max(1, round((a - b) / 9.0))                            # flat panels with dark joints
        for k in range(1, n):
            ss.box(steel_, (x - 0.15, b + (a - b) * k / n, H / 2), (0.3, 0.35, H - 2))
    for q in range(1, 9):
        for a, b in zip(edges[::2], edges[1::2]):
            ss.box(steel_, (x - 0.15, (a + b) / 2, q * H / 9), (0.3, a - b, 0.3))
    for d in doors:
        c = across(d)
        ss.box(dark, (x + 2, c, (H + h) / 2), (4, w, H - h))
        for s in (-1, 1):
            ss.box(steel_, (x - 0.5, c + s * (w / 2 + 0.7), h / 2), (1.4, 1.4, h))          # the door's frame
            ss.box(inner, (x + 38, c + s * (w / 2 + 0.6), h / 2), (68, 1, h))
        ss.box(steel_, (x - 0.5, c, h + 0.7), (1.4, w + 2.8, 1.4))
        ss.box(inner, (x + 72, c, h / 2), (2, w, h))
        ss.box(steel_, (x - 1.4, c, h + 5.5), (2.0, w + 3, 8.0))                             # the raised door, folded up
        for q in range(4):
            ss.box(dark, (x - 2.45, c, h + 2.7 + 1.9 * q), (0.2, w + 2, 1.5))
        for lev in range(11):                                       # left: a bright wall of lit panels the whole way up
            z = 5.0 + lev * 8.6
            for k in range(4):
                ss.box(lit, (x + 9 + 15 * k, c + w / 2 - 1.0, z + 3.0), (11, 0.6, 5.2))
            ss.box(inner, (x + 34, c + w / 2 - 4.0, z - 0.6), (58, 7.0, 0.6))
            rails(steel_, [(x + 6, c + w / 2 - 7.5, z - 0.3), (x + 62, c + w / 2 - 7.5, z - 0.3)], every=6.0, w=0.12)
        for lev in range(6):                                        # right: work floors round a vehicle, lit underneath
            z = 16.0 + lev * 14.0
            ss.box(inner, (x + 34, c - w / 2 + 6.5, z), (56, 12.0, 1.0))
            ss.box(lit, (x + 34, c - w / 2 + 6.5, z - 0.75), (52, 9.0, 0.3))
            rails(steel_, [(x + 6, c - w / 2 + 12.3, z + 0.5), (x + 62, c - w / 2 + 12.3, z + 0.5)], every=6.0, w=0.12)
            for q in (7, 34, 61):
                ss.box(steel_, (x + q, c - w / 2 + 12.0, z - 7), (0.7, 0.7, 14))
            if lev > 2:
                for k in range(4):
                    ss.box(lit, (x + 9 + 15 * k, c - w / 2 + 1.0, z + 5.5), (11, 0.6, 5.0))
        ss.box(steel_, (x + 34, c, h - 3.5), (3.0, w, 3.0))                                  # the overhead crane
        ss.box(steel_, (x + 34, c - 1, h - 8), (0.3, 0.3, 8))
        ss.box(floor, (x - 45, c, 0.5), (230, w, 0.6))
    for f0, f1 in ((0.0, 0.085), (0.19, 0.205), (0.25, 0.28), (0.455, 0.485), (0.50, 0.53), (0.715, 0.745)):    # roof-edge lamps
        ss.box(lit, (x - 0.9, across((f0 + f1) / 2), H - 4.2), (1.0, (f1 - f0) * W, 2.2))
    for f0, f1 in ((0.0, 0.165), (0.585, 0.79)):                       # floodlights along the ground, warm and wide
        ss.box(lit, (x - 26, across((f0 + f1) / 2), 2.2), (1.4, (f1 - f0) * W, 2.4))
    line = [(0.285, 0.275), (0.33, 0.297), (0.38, 0.312)], [(0.683, 0.318), (0.70, 0.313)], [(0.823, 0.288), (0.865, 0.255), (0.925, 0.192)]
    for part in line:
        for (f0, z0), (f1, z1) in zip(part, part[1:]):
            bar(lit, (x - 0.6, across(f0), H * (1 - z0)), (x - 0.6, across(f1), H * (1 - z1)), 1.9, 0.6)
    for s in (-1, 1):
        ss.box(dark if s > 0 else low, (x + D / 2 + 2, y + s * (W / 2 - 2), H / 2), (D - 4, 4, H))
    ss.box(dark, (x + D - 2, y, H / 2), (4, W, H))
    ss.box(roof, (x + D / 2, y, H + 0.5), (D + 1, W + 1, 2.4))
    for k in range(6):
        ss.box(steel_, (x + 40 + 18 * k, y - 110 + 44 * k, H + 3.4), (9, 14, 3.6))
    for bx, by, sx, sy, sz in ((250, -W / 2 - 62, 420, 95, 26), (330, 40, 250, 120, 30), (640, -W / 2 - 30, 220, 150, 24), (90, W / 2 + 150, 60, 130, 16)):
        ss.box(low, (x + bx, y + by, sz / 2), (sx, sy, sz))
        ss.box(roof, (x + bx, y + by, sz + 0.5), (sx + 2, sy + 2, 1.2))
        ss.box(lit, (x + bx - sx / 2 - 0.3, y + by, sz * 0.62), (0.5, sy * 0.25, 1.6))
    ss.box(floor, (x - 40, y, 0.35), (150, W + 60, 0.4))
    # A booster waiting outside between the first two doors, on a transporter.
    carrier = Transporter((x - 30, across(0.39)), 0.0, 0.5)
    del carrier
    waiting = bmesh.new()
    tube(waiting, (x - 30, across(0.39), 6.7), (x - 30, across(0.39), 6.7 + 80.5), 4.5, 48)
    spots = [(x - 62, across(d), 0.95, 90, 26, 0.0) for d in doors] + [(x - 45, across(0.36), 0.96, 40, 45, 0.0)]
    put("WaitingBooster", waiting, steel("LaHallSteel", (0.060, 0.060, 0.064), 0.45), smooth=True)
    pale = site.paint("LaRoof", (0.44, 0.42, 0.38), 0.7, 0.0)
    return [put("HallDark", dark, steel("LaHall", (0.030, 0.030, 0.036), 0.38)), put("HallLit", lit, glow("LaHallLight", (1.0, 0.94, 0.88), 6.0)),
            put("HallInner", inner, site.paint("LaInner", (0.62, 0.60, 0.57), 0.6)), put("HallLow", low, site.paint("LaShed", (0.24, 0.23, 0.21), 0.6, 0.0)),
            put("HallRoof", roof, pale), put("HallSteel", steel_, steel("LaHallSteel", (0.060, 0.060, 0.064), 0.45), smooth=True),
            put("HallFloor", floor, concrete("LaYard", (0.22, 0.21, 0.19))), pools("HallPools", spots)]


# --- Transporter --------------------------------------------------------------------------------------------------------
class Transporter:
    """The new transporter: a white body flaring from a round collar out to four dark crawler units, carrying the vehicle
    upright in a black cradle with four tall fingers. About 21 m wide."""
    SEAT = 6.2                       # where the vehicle's base (its engines' exits) rides, above the road

    def __init__(self, xy=(0.0, 0.0), heading=0.0, z=0.0, like=None):
        self.root = empty("Transporter", (*xy, z))
        self.root.rotation_euler.z = heading
        self.parts = self._build() if like is None else [_copy(o) for o in like.parts]
        for o in self.parts:
            o.parent = self.root

    @staticmethod
    def _build():
        n = 96
        body, black, dark, white, orange = (bmesh.new() for _ in range(5))

        def outline(f):                                              # round at the collar, a rounded square at the hem
            e = 2.0 + 5.0 * f ** 1.5
            r = 6.25 + 4.25 * f ** 2.1
            out = []
            for i in range(n):
                a = 2 * math.pi * i / n
                c, s = abs(math.cos(a)), abs(math.sin(a))
                k = r / (c ** e + s ** e) ** (1 / e)
                out.append((k * math.cos(a), k * math.sin(a)))
            return out
        rows = []
        for i in range(17):
            f = i / 16
            z = 5.4 - 3.1 * (1 - (1 - f) ** 1.55)
            rows.append([body.verts.new((x, y, z)) for x, y in outline(f)])
        rows.append([body.verts.new((v.co.x * 0.985, v.co.y * 0.985, 1.95)) for v in rows[-1]])
        for a, b in zip(rows, rows[1:]):
            for i in range(n):
                j = (i + 1) % n
                body.faces.new((b[i], b[j], a[j], a[i]))
        # The cradle: two black rings, and a wall whose top edge rises into four rounded fingers.
        ss.lathe(black, [(5.2, 5.3), (6.15, 5.3), (6.2, 5.45), (6.2, 6.05), (6.1, 6.15), (6.1, 6.3), (6.2, 6.4), (6.2, 7.0), (5.9, 7.25), (5.2, 7.25)],
                 (0, 0, 0), n)
        m, wall = 240, []
        for i in range(m):
            a = 2 * math.pi * i / m
            off = abs(((a - math.pi / 4) % (math.pi / 2)) - math.pi / 4)      # 0 between fingers, pi/4 at a finger's middle
            k = max(0.0, min(1.0, (off - 0.32) / 0.20))
            k = k * k * (3 - 2 * k)
            round_ = 1.0 - 0.035 * max(0.0, (math.pi / 4 - off - 0.12) / 0.1) ** 2
            top = 8.4 + 6.9 * k * round_
            col = []
            for r in (4.72, 5.12):
                col.append([black.verts.new(((r + 0.1 * (1 - q)) * math.cos(a), (r + 0.1 * (1 - q)) * math.sin(a), 7.0 + (top - 7.0) * q)) for q in (0.0, 0.35, 0.7, 1.0)])
            wall.append(col)
        for i in range(m):
            p, q = wall[i], wall[(i + 1) % m]
            for k in range(3):
                black.faces.new((p[1][k], q[1][k], q[1][k + 1], p[1][k + 1]))
                black.faces.new((q[0][k], p[0][k], p[0][k + 1], q[0][k + 1]))
            black.faces.new((p[1][3], q[1][3], q[0][3], p[0][3]))
        for sx in (-1, 1):
            for sy in (-1, 1):
                cx, cy = sx * 5.7, sy * 5.7
                site.hull(dark, [(cx + a * (4.75 - i), cy + b * (4.75 - i), z) for a in (-1, 1) for b in (-1, 1)
                                 for z, i in ((0.95, 0.35), (1.35, 0.0), (1.95, 0.0), (2.15, 0.3))])
                for t in (-2.9, 0.0, 2.9):                             # three pairs of crawler tracks under each unit
                    site.hull(dark, [(cx + a * u, cy + t + b * 0.95, z) for a in (-1, 1) for b in (-1, 1) for u, z in ((3.7, 0.0), (4.5, 0.55), (3.9, 1.1))])
                    for k in range(17):
                        ss.box(dark, (cx - 4.0 + 0.5 * k, cy + t, 0.06), (0.16, 2.02, 0.14))
                # a thin white light along each outer face
                for along_x in (True, False):
                    if along_x:
                        ss.box(white, (sx * 10.52, cy, 2.0), (0.08, 5.0, 0.07))
                    else:
                        ss.box(white, (cx, sy * 10.52, 2.0), (5.0, 0.08, 0.07))
        for i in range(4):
            for k in range(12):
                a = math.pi / 2 * i + 0.30 + 0.075 * k
                ss.box(orange, (6.2 * math.cos(a + 0.0375), 6.2 * math.sin(a + 0.0375), 6.22), (0.06, 0.48, 0.09), Matrix.Rotation(a + 0.0375, 3, "Z"))
        return [put("CarrierBody", body, site.paint("LaCarrierWhite", (0.78, 0.77, 0.76), 0.28, 0.0), smooth=True),
                put("CarrierCradle", black, steel("LaCradle", (0.012, 0.012, 0.012), 0.42), smooth=True),
                put("CarrierUnits", dark, steel("LaUnits", (0.018, 0.018, 0.019), 0.5)),
                put("CarrierWhite", white, white_light()), put("CarrierOrange", orange, orange_light())]


# --- Ground -------------------------------------------------------------------------------------------------------------
def road_lines():
    """Centre lines of the roads: the coast road to the assembly building, the inland road, and each complex's own."""
    coast = [at(-9000, COAST_ROAD), at(BEND, COAST_ROAD), at(ASSEMBLY[0] - 260, ASSEMBLY[1] - 200), at(ASSEMBLY[0] - 60, ASSEMBLY[1] - 100)]
    inland = [at(-9000, PLANT_IN + 330), at(BEND + 900, PLANT_IN + 330), at(ASSEMBLY[0] + 100, ASSEMBLY[1] + 420)]
    own = []
    for c in range(COMPLEXES):
        a = c * SPACING
        own.append([at(a, PLANT_IN + 330), at(a, FARM[1] / 2 + 5)])
        own.append([at(a, -FARM[1] / 2 + 40), at(a, COAST_ROAD - 95)])
        for s in (-1, 1):
            own.append([at(a, COAST_ROAD - 60), at(a, COAST_ROAD - 140), at(a + s * 120, COAST_ROAD - 235), at(a + s * 215, TOWER_IN - REACH),
                        at(a + s * (PAIR / 2 - 24), TOWER_IN - REACH)])
    return coast, inland, own


def build_ground():
    shore = shore_points()
    bm = bmesh.new()
    a = [bm.verts.new((x, y, 0.0)) for x, y in shore]
    b = [bm.verts.new((x, max(y + 900.0, 0.0), 0.0)) for x, y in shore]
    c = [bm.verts.new((x, 75000.0, 0.0)) for x, y in shore]
    for p, q in ((a, b), (b, c)):
        for i in range(len(p) - 1):
            bm.faces.new((p[i], p[i + 1], q[i + 1], q[i]))
    put("Land", bm, mat_land())
    red = site.weathered("LaBank", (0.150, 0.066, 0.034), stain=(0.06, 0.035, 0.02), amount=0.6, scale=0.02)
    sweep("Bank", shore, [(26, 0.05), (10, 0.45), (0, 0.1), (-5, -1.2), (-24, -2.6)], red)
    sea = bmesh.new()
    sea.faces.new([sea.verts.new(v) for v in ((-75000, -75000, SEA), (75000, -75000, SEA), (75000, 3000, SEA), (-75000, 3000, SEA))])
    put("Gulf", sea, mat_sea())
    foam = bmesh.new()                                                # a broken pale line where the swell meets the bank
    rnd = random.Random(3)
    for (x0, y0), (x1, y1) in zip(shore, shore[1:]):
        if abs(x0) < 22000 and rnd.random() < 0.8:
            o, w = rnd.uniform(11, 19), rnd.uniform(1.0, 3.5)
            foam.faces.new([foam.verts.new(v) for v in ((x0, y0 - o - w, SEA + .05), (x1, y1 - o - w, SEA + .05), (x1, y1 - o, SEA + .05), (x0, y0 - o, SEA + .05))])
    put("Foam", foam, site.paint("LaFoam", (0.42, 0.40, 0.37), 0.8, 0.0))

    coast, inland, own = road_lines()
    asphalt = matt("LaRoad", (0.036, 0.034, 0.033), 0.85)
    grass, ditch = mat_grass("LaBerm", (0.020, 0.024, 0.008), (0.042, 0.034, 0.016)), matt("LaDitch", (0.012, 0.010, 0.006))
    for name, path, w, h in [("Coast", coast, 15.0, 1.8), ("Inland", inland, 13.0, 1.4)] + [(f"Own{i}", p, 11.0, 0.5) for i, p in enumerate(own)]:
        path = curve(path)
        if w > 11.0:
            sweep(name + "Ditch", path, [(w + 34, 0.07), (w + 15, 0.07)], ditch)
            sweep(name + "Ditch2", path, [(-w - 15, 0.07), (-w - 34, 0.07)], ditch)
        sweep(name + "Berm", path, [(w + 16, 0.05), (w + 1, h - 0.1), (-w - 1, h - 0.1), (-w - 16, 0.05)], grass)
        sweep(name + "Road", path, [(w, h - 0.05), (0, h + 0.05), (-w, h - 0.05)], asphalt)
    lamps, posts, spots = bmesh.new(), bmesh.new(), []
    for path, w, h, every in [(coast, 15.0, 1.8, 62.0)] + [(p, 11.0, 0.5, 48.0) for p in own if len(p) > 2 or True]:
        for i, (p, d) in enumerate(_walk(curve(path), every)):
            for s in ((-1, 1) if w > 11 else ((-1) ** i,)):
                q = p + Vector((-d.y, d.x)) * (s * (w + 1.2))
                tube(posts, (*q, 0), (*q, h + 4.6), 0.10, 5)
                ss.box(lamps, (*q, h + 4.7), (0.9, 0.9, 0.28))
                spots.append((*(p + Vector((-d.y, d.x)) * (s * w * 0.6)), h + 0.14, 13.0, 9.0, math.atan2(d.y, d.x)))
    put("RoadLamps", lamps, glow("LaRoadLamp", (1.0, 0.93, 0.82), 8.0))
    put("RoadPosts", posts, steel())
    pools("RoadPools", spots)

    water, wall = mat_sea(True), matt("LaPondBank", (0.022, 0.017, 0.009))
    shape = [(0.03, -30), (0.10, -72), (0.66, -58), (0.75, 34), (0.93, 52), (0.985, 150), (0.90, 176), (0.70, 150), (0.60, 34), (0.12, 10)]
    for c in range(COMPLEXES):                                          # a long pond east of every farm, bent at its far end
        a0, span = c * SPACING + 470.0, 1990.0 if c < COMPLEXES - 1 else 1500.0
        _pond("Pond", [at(a0 + u * span, v) for u, v in shape], water, wall)
        _pond("PlantPond", [at(a0 - 40 + u * span * 0.8, PLANT_IN + v * 1.5) for u, v in shape], water, wall)
    rnd = random.Random(14)                                              # straight old canals through the marsh
    for i in range(30):
        x, y, a = rnd.uniform(-6000, 24000), rnd.uniform(3600, 15000) if i > 5 else rnd.uniform(700, 1900), rnd.choice((0.02, -0.08, 0.5, 0.95, 1.5, 2.2))
        if i <= 5:
            a = rnd.choice((0.0, 0.03, -0.03))
        l, w = rnd.uniform(1500, 6000) * (0.35 if i <= 5 else 1.0), rnd.uniform(9, 26)
        d = Vector((math.cos(a), math.sin(a))) * l / 2
        path = [at(x - d.x, y - d.y), at(x + d.x, y + d.y)]
        if i <= 5:                                                       # keep the near ones between the complexes' roads
            c = i % COMPLEXES
            path = [at(c * SPACING + 300, y), at(c * SPACING + 300 + l * 1.4, y + 60)]
        sweep("CanalBank", path, [(w + 9, 0.05), (-w - 9, 0.05)], wall)
        sweep("Canal", path, [(w, 0.09), (-w, 0.09)], water)


def _walk(path, every):
    left = every / 2
    for a, b in zip(path, path[1:]):
        a, b = Vector(a[:2]), Vector(b[:2])
        L = (b - a).length
        if L < 1e-6:
            continue
        d = (b - a) / L
        while left < L:
            yield a + d * left, d
            left += every
        left -= L


def _pond(name, pts, water, wall):
    n = 10                                                                # round its corners
    pts = curve(pts + pts[:2], n)[1:-1]
    mid = Vector((sum(p.x for p in pts) / len(pts), sum(p.y for p in pts) / len(pts)))
    sweep(name + "Bank", pts + [pts[0]], [(26, 0.05), (14, 0.7), (-14, 0.7), (-26, 0.05)], wall)
    bm = bmesh.new()
    f = bm.faces.new([bm.verts.new((*p[:2], 0.30)) for p in pts])
    bmesh.ops.triangulate(bm, faces=[f])
    del mid
    return put(name, bm, water)


def build_trawler(xy, heading=0.0):
    """A Gulf shrimp boat at anchor, its outriggers raised, about 24 m long. It rides at sea level."""
    bm, dark = bmesh.new(), steel("LaBoat", (0.030, 0.028, 0.027), 0.6)
    root = empty("Trawler", (*xy, SEA))
    root.rotation_euler.z = heading
    secs = []
    for x, w, k, d in ((-11.5, 2.7, -0.3, 1.7), (-9, 3.1, -1.1, 1.5), (-2, 3.3, -1.3, 1.5), (5, 3.0, -1.3, 2.1), (9.5, 1.7, -0.9, 3.0), (12.6, 0.12, 0.6, 3.9)):
        secs.append([(x, -w, d), (x, -w * 0.8, 0.0), (x, 0.0, k), (x, w * 0.8, 0.0), (x, w, d)])
    ss.prism(bm, secs)
    for s in (-1, 1):
        for (x0, w0, _, d0), (x1, w1, _, d1) in zip(((-11.5, 2.7, 0, 1.7), (-2, 3.3, 0, 1.5), (5, 3.0, 0, 2.1), (9.5, 1.7, 0, 3.0)), ((-2, 3.3, 0, 1.5), (5, 3.0, 0, 2.1), (9.5, 1.7, 0, 3.0), (12.6, 0.1, 0, 3.9))):
            bar(bm, (x0, s * w0, d0 + 0.35), (x1, s * w1, d1 + 0.35), 0.14, 0.7)
    slab(bm, 1.6, 7.6, -2.1, 2.1, 1.6, 4.2, 0.1)                       # the cabin and the wheelhouse on it
    slab(bm, 3.4, 7.2, -1.8, 1.8, 4.2, 6.2, 0.25)
    ss.box(bm, (5.2, 0, 6.35), (4.6, 4.2, 0.16))
    ss.box(bm, (-1.5, 0, 2.2), (2.2, 2.6, 1.5))                        # winch
    for a, b, r in (((0.6, 0, 1.5), (0.6, 0, 13.5), 0.17), ((-10.2, 0, 1.5), (-10.2, 0, 8.0), 0.13), ((0.6, 0, 8.5), (-10.2, 0, 7.6), 0.11)):
        tube(bm, a, b, r, 8)
    for s in (-1, 1):                                                  # latticed outriggers, swung up
        foot, tip = Vector((0.4, s * 2.9, 1.8)), Vector((-1.2, s * 8.6, 17.6))
        for o in (Vector((0.28, 0, 0)), Vector((-0.28, 0, 0)), Vector((0, 0, 0.5))):
            tube(bm, foot + o, tip + o * 0.3, 0.07, 6)
        for k in range(22):
            p, q = foot.lerp(tip, k / 22), foot.lerp(tip, (k + 1) / 22)
            ss.beam(bm, p + Vector((0.28 if k % 2 else -0.28, 0, 0)), q + Vector((-0.28 if k % 2 else 0.28, 0, 0)), 0.05)
        for h, u in ((13.2, 1.0), (13.2, 0.75), (11.0, 0.5)):
            tube(bm, (0.6, 0, h), foot.lerp(tip, u), 0.03, 5)
        tube(bm, tip, (-10.2, s * 0.6, 8.0), 0.03, 5)
        net = foot.lerp(tip, 0.8)                                      # a net hung up to dry
        for k in range(7):
            tube(bm, net + Vector((-0.2 * k, 0, 0)), (-2.6 - 0.35 * k, s * 2.6, 3.0), 0.035, 5)
    tube(bm, (0.6, 0, 13.3), (12.4, 0, 4.2), 0.03, 5)
    tube(bm, (0.6, 0, 13.3), (-11.4, 0, 2.0), 0.03, 5)
    ob = put("Trawler", bm, dark)
    ob.parent = root
    light = bmesh.new()
    ss.box(light, (0.6, 0, 13.7), (0.25, 0.25, 0.25))
    ss.box(light, (7.0, 0, 5.2), (0.05, 2.4, 0.5))
    ob = put("TrawlerLight", light, glow("LaRoadLamp", (1.0, 0.93, 0.82), 8.0))
    ob.parent = root
    return root


def grow_grass(centre, radius, n, z=0.0, tall=0.75, seed=2, keep=lambda x, y: True, tuft=1.0):
    """Tufts of marsh grass near a camera."""
    rnd = random.Random(seed)
    mats = [mat_grass("LaBlade", (0.070, 0.095, 0.022), (0.150, 0.125, 0.050))]
    kinds = [sb.grass_mesh(s, tall=tall) for s in range(4)]
    for me in kinds:
        me = getattr(me, "data", me)
        me.materials.clear()
        me.materials.append(mats[0])
    for _ in range(n):
        r, a = radius * math.sqrt(rnd.random()), rnd.uniform(0, 6.283)
        x, y = centre[0] + r * math.cos(a), centre[1] + r * math.sin(a)
        if not keep(x, y):
            continue
        k = rnd.choice(kinds)
        ob = bpy.data.objects.new("Tuft", getattr(k, "data", k))
        ob.location, ob.rotation_euler.z = (x, y, z(x, y) if callable(z) else z), rnd.uniform(0, 6.283)
        ob.scale = [tuft * rnd.uniform(0.7, 1.4)] * 3
        bpy.context.collection.objects.link(ob)


def build_site(far=True):
    """Everything but the vehicles. Returns the pads, west to east; pads()[HERO] is the one at the origin."""
    world()
    build_ground()
    hero = Pad((0.0, 0.0))
    out = [hero if i == HERO else Pad(xy, like=hero) for i, xy in enumerate(pads())]
    farm = build_farm()
    plant = build_plant()
    for c in range(COMPLEXES):
        for kit, inland in ((farm, 0.0), (plant, PLANT_IN)):
            for o in kit:
                q = o if c == 0 else _copy(o)
                q.location = (*at(c * SPACING, inland), 0.0)
    if far:
        build_assembly()
    return out
