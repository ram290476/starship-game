"""Starbase's production site for the rollout film: the two Megabays, the Gigabay, Starfactory and its glass offices, the
yard and rocket garden, Boca Chica Village and Highway 4, with the booster and ship transporters and their escort.

Footprints, roads and most heights are OpenStreetMap's (starbase_map.json, cut by build_starbase_map.py), and the ground
is the USGS/NAIP aerial tile from tools/terrain/build_terrain.py. What the buildings and transporters look like was read
off SpaceX's own pictures: the Flight 16 booster rollout photos on X (Dec 18, 2026), the May 2026 rollout photos, and
"Critical Path" (988 s bay door, 1045 s and 1066 s booster stand, 1207-1270 s ship rollout, 1251 s ship stand, 1475 s
the site by day). Sizes not on the map are estimates scaled from the 9 m hulls in those pictures.

Frame: metres, x east, y north, z up from the yard, origin at the Gigabay's centre.
"""
from __future__ import annotations

import json
import math
import os
import random
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.geometry import tessellate_polygon

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import flight16_site as site  # noqa: E402
import flight16_sky as sky  # noqa: E402
import starship_scene as ss  # noqa: E402

TERRAIN = Path(os.environ.get("STARBASE_TERRAIN", "/Volumes/backuphome/starship/terrain-out"))
MAP = json.loads((HERE / "starbase_map.json").read_text())
WAYS = {w["id"]: w for w in MAP["ways"]}
NAMED = {w["name"]: w for w in MAP["ways"] if w["name"] in ("gigabay", "megabay1", "megabay2", "starfactory")}
TOWER2, TOWER1 = (2926.0, 1300.9), (3260.8, 1203.6)      # the two launch towers (OSM), for the view down the highway

U = Vector((0.7317, -0.6816, 0.0))                       # along the site, toward the highway (south-east)
N = Vector((0.6816, 0.7317, 0.0))                        # across it, toward the village (north-east)
GIRT = 9.6                                               # a ring of outside bracing about every 9.6 m up the Megabays
DOOR = (17.2, 80.0)                                      # the Megabay doors: a booster on its stand just clears them
OFFICE_H, FACTORY_H = 24.0, 16.3
DOOR1 = Vector((-75.8, 88.1, 0.0))                       # Megabay 1's door, in the middle of its north-east face
DOOR2 = Vector((-103.6, 157.6, 0.0))                     # Megabay 2's door, in the middle of its south-east face

HIGHWAY = [tuple(p) for i in (140641138, 1436120304, 1436120303, 1488562833, 697324661) for p in WAYS[i]["pts"]]
HIGHWAY = [p for i, p in enumerate(HIGHWAY) if i == 0 or p != HIGHWAY[i - 1]]
JOIN = (-8.0, -157.5)                                    # where the yard road meets the highway

BOOSTER_ON, SHIP_ON = 3.0, 3.19                          # the vehicles' bell exits above the road, on their stands
WHEEL_R = 0.52


# --- Paths ------------------------------------------------------------------------------------------------------------
class Path2:
    """A polyline walked by distance, its corners eased so a transporter turns rather than snaps."""

    def __init__(self, pts, ease=9.0):
        self.p = [Vector((x, y, 0.0)) for x, y in pts]
        self.s = [0.0]
        for a, b in zip(self.p, self.p[1:]):
            self.s.append(self.s[-1] + (b - a).length)
        self.length, self.ease = self.s[-1], ease

    def raw(self, s):
        s = min(max(s, 0.0), self.length)
        for i in range(len(self.p) - 1):
            if s <= self.s[i + 1] or i == len(self.p) - 2:
                return self.p[i].lerp(self.p[i + 1], (s - self.s[i]) / max(1e-6, self.s[i + 1] - self.s[i]))

    def at(self, s, side=0.0):
        """Position and heading (radians from +x) at distance s, `side` metres to the left."""
        k = 7
        q = [self.raw(s + self.ease * (2 * i / (k - 1) - 1)) for i in range(k)]
        pos = sum(q, Vector()) / k
        d = (q[-1] - q[0]).normalized()
        return pos + Vector((-d.y, d.x, 0.0)) * side, math.atan2(d.y, d.x)

    def near(self, x, y):
        """The distance along the path closest to a point."""
        best = min((((self.raw(i * 2.0) - Vector((x, y, 0))).length), i * 2.0) for i in range(int(self.length / 2) + 1))
        return best[1]


def _onto_highway():
    i = next(k for k, p in enumerate(HIGHWAY) if p[0] > JOIN[0] and p[1] > JOIN[1])
    return HIGHWAY[i:]


YARD_OUT = [(-150.0, 95.0), (-205.0, 62.0), (-212.0, 40.0), (-165.0, -10.0), (-112.0, -62.0), JOIN]
_in1, _out1 = DOOR1 - N * 20.0, DOOR1 + N * 24.0
_in2, _out2 = DOOR2 - U * 19.0, DOOR2 + U * 24.0
BOOSTER_PATH = Path2([_in1[:2], DOOR1[:2], _out1[:2], (-104.0, 124.0)] + YARD_OUT + _onto_highway())
SHIP_PATH = Path2([_in2[:2], DOOR2[:2], _out2[:2], (-104.0, 124.0)] + YARD_OUT + _onto_highway())
ROAD = Path2(HIGHWAY, 14.0)


# --- Materials ----------------------------------------------------------------------------------------------------------
def _mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.node_tree.nodes.clear()
    return m, sky._G(m.node_tree)


def _out(g, shader):
    g.nt.links.new(shader.outputs[0], g.node("ShaderNodeOutputMaterial").inputs["Surface"])


def _spec(b, v):
    s = b.inputs.get("Specular IOR Level") or b.inputs.get("Specular")
    if hasattr(v, "node"):
        b.id_data.links.new(v, s)
    else:
        s.default_value = v


def plain(name, c, rough=0.7, metal=0.0, glow=0.0):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m, g = _mat(name)
    b = g.node("ShaderNodeBsdfPrincipled", Roughness=rough, Metallic=metal)
    b.inputs["Base Color"].default_value = (*c, 1.0)
    if glow:
        e = b.inputs.get("Emission Color") or b.inputs.get("Emission")
        e.default_value = (*c, 1.0)
        b.inputs["Emission Strength"].default_value = glow
    _out(g, b)
    return m


def _along(g):
    """Distance along whichever wall is being shaded, and height: ribs and windows follow it."""
    geo = g.node("ShaderNodeNewGeometry")
    n = g.node("ShaderNodeSeparateXYZ", Vector=geo.outputs["True Normal"])
    p = g.node("ShaderNodeSeparateXYZ", Vector=geo.outputs["Position"])
    s = g.math("SUBTRACT", g.math("MULTIPLY", p.outputs["Y"], n.outputs["X"]),
               g.math("MULTIPLY", p.outputs["X"], n.outputs["Y"]))
    return s, p.outputs["Z"], geo.outputs["Position"]


def mat_clad(name, c, rough=0.45, rib=0.45, seam=9.6, depth=0.05, tint=0.12):
    """Ribbed metal cladding: vertical ribs every `rib` metres, a seam every `seam` metres up, sheets a shade apart."""
    m = bpy.data.materials.get(name)
    if m:
        return m
    m, g = _mat(name)
    s, z, pos = _along(g)
    ribs = g.math("SINE", g.math("MULTIPLY", s, 2 * math.pi / rib))
    line = g.smooth(g.math("ABSOLUTE", g.math("SUBTRACT", g.math("FRACT", g.math("DIVIDE", z, seam)), 0.5)), 0.488, 0.497)
    cell = g.node("ShaderNodeCombineXYZ", X=g.math("FLOOR", g.math("DIVIDE", s, 5.0)), Y=g.math("FLOOR", g.math("DIVIDE", z, seam)))
    wn = g.node("ShaderNodeTexWhiteNoise", Vector=cell.outputs[0])
    tone = g.mixf(wn.outputs["Value"], 1.0 - tint, 1.0 + tint)
    dirt = g.smooth(g.noise(pos, 0.07, 6.0, 0.6), 0.3, 0.75, 0.9, 1.08)
    base = g.scale_rgb(g.mix(g.math("MULTIPLY", line, 0.6), c, tuple(v * 0.35 for v in c)), g.math("MULTIPLY", tone, dirt))
    b = g.node("ShaderNodeBsdfPrincipled", Roughness=rough, Metallic=0.25)
    g.put(b.inputs["Base Color"], base)
    bump = g.node("ShaderNodeBump", Strength=0.6, Distance=depth)
    g.put(bump.inputs["Height"], ribs)
    g.nt.links.new(bump.outputs["Normal"], b.inputs["Normal"])
    _out(g, b)
    return m


def mat_glass(name, floor, pane, z0, lit, warm=(1.0, 0.93, 0.82), share=0.85, tint=(0.018, 0.022, 0.026)):
    """A glazed wall. By day a dark mirror; at night (lit > 0) lit floors behind it, room by room, slabs showing dark."""
    m = bpy.data.materials.get(name)
    if m:
        return m
    m, g = _mat(name)
    s, z, _ = _along(g)
    fz = g.math("DIVIDE", g.math("SUBTRACT", z, z0), floor)
    fs = g.math("DIVIDE", s, pane)
    slab = g.smooth(g.math("FRACT", fz), 0.10, 0.14)
    head = g.smooth(g.math("FRACT", fz), 0.94, 0.90)
    mull = g.smooth(g.math("ABSOLUTE", g.math("SUBTRACT", g.math("FRACT", fs), 0.5)), 0.485, 0.465)
    room = g.node("ShaderNodeCombineXYZ", X=g.math("FLOOR", g.math("DIVIDE", fs, 2.0)), Y=g.math("FLOOR", fz))
    wn = g.node("ShaderNodeTexWhiteNoise", Vector=room.outputs[0])
    on = g.smooth(wn.outputs["Value"], 1.0 - share - 0.02, 1.0 - share + 0.02, 0.06, 1.0)
    inside = g.node("ShaderNodeCombineXYZ", X=g.math("MULTIPLY", s, 0.9), Y=g.math("MULTIPLY", z, 0.8))
    desks = g.smooth(g.noise(inside.outputs[0], 1.0, 4.0, 0.6), 0.34, 0.62, 0.05, 1.0)
    ceil = g.smooth(g.math("FRACT", fz), 0.72, 0.88, 1.0, 2.6)
    k = g.math("MULTIPLY", g.math("MULTIPLY", slab, head), g.math("MULTIPLY", mull, on))
    k = g.math("MULTIPLY", g.math("MULTIPLY", k, desks), g.math("MULTIPLY", ceil, lit))
    b = g.node("ShaderNodeBsdfPrincipled", Roughness=0.04)
    g.put(b.inputs["Base Color"], g.mix(mull, (0.01, 0.01, 0.01), tint))
    _spec(b, 0.8)
    e = b.inputs.get("Emission Color") or b.inputs.get("Emission")
    e.default_value = (*warm, 1.0)
    g.put(b.inputs["Emission Strength"], k)
    _out(g, b)
    return m


def _tile_uv(g, pos, bbox):
    ox, oy = MAP["origin_utm14n"]
    x0, y0, x1, y1 = bbox
    xyz = g.node("ShaderNodeSeparateXYZ", Vector=pos)
    return g.node("ShaderNodeCombineXYZ", X=g.math("DIVIDE", g.math("ADD", xyz.outputs["X"], ox - x0), x1 - x0),
                  Y=g.math("DIVIDE", g.math("ADD", xyz.outputs["Y"], oy - y0), y1 - y0)).outputs[0]


def mat_ground(name, night):
    """The aerial photo as ground colour, with finer grass, sand and shell grit laid through it for the low cameras.
    The lidar height says what is water: the lagoons lie under about 0.2 m."""
    m = bpy.data.materials.get("Ground_" + name)
    if m:
        return m
    d = TERRAIN / name
    if not (d / "color.jpg").exists():
        raise SystemExit(f"no aerial tile at {d}: run tools/terrain/build_terrain.py, or set STARBASE_TERRAIN")
    info = json.loads((d / "landscape.json").read_text())
    m, g = _mat("Ground_" + name)
    pos = g.node("ShaderNodeNewGeometry").outputs["Position"]
    uv = _tile_uv(g, pos, info["bbox_utm"])
    img = g.node("ShaderNodeTexImage", Vector=uv)
    img.image = bpy.data.images.load(str(d / "color.jpg"), check_existing=True)
    img.extension = "EXTEND"
    hi = g.node("ShaderNodeTexImage", Vector=uv)
    hi.image = bpy.data.images.load(str(d / "heightmap.png"), check_existing=True)
    hi.image.colorspace_settings.name = "Non-Color"
    hi.extension = "EXTEND"
    lo, up = info["mapped_range_m"]
    el = g.math("ADD", g.math("MULTIPLY", hi.outputs["Color"], up - lo), lo)
    rgb = g.node("ShaderNodeSeparateColor", Color=img.outputs["Color"])
    green = g.smooth(g.math("SUBTRACT", rgb.outputs["Green"], g.math("MAXIMUM", rgb.outputs["Red"], rgb.outputs["Blue"])),
                     -0.004, 0.018)
    water = g.math("MULTIPLY", g.smooth(el, 0.20, 0.06), g.math("SUBTRACT", 1.0, green))
    fine = g.noise(pos, 1.7, 8.0, 0.68)
    clump = g.noise(pos, 0.35, 6.0, 0.6)
    tone = g.math("MULTIPLY", g.smooth(fine, 0.3, 0.7, 0.72, 1.28), g.smooth(clump, 0.3, 0.7, 0.82, 1.18))
    photo = g.mix(0.35, img.outputs["Color"], (0.30, 0.265, 0.21))                   # the aerial photo is bleached
    land = g.scale_rgb(photo, g.math("MULTIPLY", g.mixf(water, tone, 1.0), 0.62))
    grass = g.mix(g.smooth(clump, 0.35, 0.65), (0.060, 0.105, 0.022), (0.14, 0.17, 0.055))
    land = g.mix(g.math("MULTIPLY", green, 0.6), land, g.scale_rgb(grass, tone))
    land = g.mix(g.math("MULTIPLY", water, 0.55), land, (0.17, 0.185, 0.165))       # grey-green, as filmed
    b = g.node("ShaderNodeBsdfPrincipled")
    g.put(b.inputs["Base Color"], land)
    g.put(b.inputs["Roughness"], g.mixf(water, 0.92, 0.12))
    _spec(b, g.mixf(water, 0.2, 0.5))
    bump = g.node("ShaderNodeBump", Strength=0.35, Distance=0.12)
    g.put(bump.inputs["Height"], g.mixf(water, g.math("MULTIPLY", fine, g.mixf(green, 0.4, 1.6)),
                                        g.math("MULTIPLY", g.noise(pos, 0.7, 5.0, 0.6), 0.25)))
    g.nt.links.new(bump.outputs["Normal"], b.inputs["Normal"])
    _haze(g, b, night)
    return m


def _haze(g, b, night, far=11000.0):
    """Sea haze over the distance, so the flats melt into the sky's own horizon colour."""
    ray = g.node("ShaderNodeLightPath").outputs["Ray Length"]
    veil = g.math("SUBTRACT", 1.0, g.math("EXPONENT", g.math("DIVIDE", ray, -far)))
    air = g.node("ShaderNodeEmission")
    air.inputs["Color"].default_value = (*(NIGHT_LOW if night else sky.SKY_HAZE), 1.0)
    mix = g.node("ShaderNodeMixShader")
    g.put(mix.inputs[0], veil)
    g.nt.links.new(b.outputs[0], mix.inputs[1])
    g.nt.links.new(air.outputs[0], mix.inputs[2])
    _out(g, mix)


def mat_far(night):
    m, g = _mat("FarFlats")
    pos = g.node("ShaderNodeNewGeometry").outputs["Position"]
    wet = g.smooth(g.noise(pos, 0.0006, 6.0, 0.6), 0.47, 0.53)
    b = g.node("ShaderNodeBsdfPrincipled")
    g.put(b.inputs["Base Color"], g.mix(wet, (0.30, 0.27, 0.22), (0.15, 0.16, 0.15)))
    g.put(b.inputs["Roughness"], g.mixf(wet, 0.9, 0.12))
    _haze(g, b, night)
    return m


def mat_road(name="Asphalt", c=(0.075, 0.074, 0.072)):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m, g = _mat(name)
    pos = g.node("ShaderNodeNewGeometry").outputs["Position"]
    fine, wide = g.noise(pos, 9.0, 5.0, 0.7), g.noise(pos, 0.12, 6.0, 0.6)
    b = g.node("ShaderNodeBsdfPrincipled")
    g.put(b.inputs["Base Color"], g.scale_rgb(c, g.math("MULTIPLY", g.smooth(fine, 0.3, 0.7, 0.8, 1.25),
                                                        g.smooth(wide, 0.3, 0.7, 0.8, 1.3))))
    g.put(b.inputs["Roughness"], g.smooth(wide, 0.3, 0.7, 0.62, 0.85))
    bump = g.node("ShaderNodeBump", Strength=0.25, Distance=0.02)
    g.put(bump.inputs["Height"], fine)
    g.nt.links.new(bump.outputs["Normal"], b.inputs["Normal"])
    _out(g, b)
    return m


# --- Sky at night ---------------------------------------------------------------------------------------------------------
NIGHT_LOW, NIGHT_HIGH = (0.0075, 0.0105, 0.0125), (0.0012, 0.0020, 0.0042)


def night_world(moon=0.035, strength=1.0):
    """A dark coastal night: town glow along the horizon, thin cloud lit from below, a little moonlight."""
    w = bpy.data.worlds.new("Night")
    bpy.context.scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    g = sky._G(nt)
    d = g.node("ShaderNodeTexCoord").outputs["Generated"]
    xyz = g.node("ShaderNodeSeparateXYZ", Vector=d)
    up = g.math("MAXIMUM", xyz.outputs["Z"], 0.0)
    col = g.mix(g.math("EXPONENT", g.math("DIVIDE", up, -0.16)), NIGHT_HIGH, NIGHT_LOW)
    inv = g.math("DIVIDE", 1.0, g.math("ADD", up, 0.10))
    q = g.node("ShaderNodeCombineXYZ", X=g.math("MULTIPLY", xyz.outputs["X"], inv), Y=g.math("MULTIPLY", xyz.outputs["Y"], inv))
    cl = g.smooth(g.noise(q.outputs[0], 1.1, 7.0, 0.6, 0.4), 0.45, 0.72)
    col = g.mix(g.math("MULTIPLY", cl, 0.75), col, (0.0088, 0.0092, 0.0098))
    bg = g.node("ShaderNodeBackground")
    g.put(bg.inputs["Color"], col)
    bg.inputs["Strength"].default_value = strength
    nt.links.new(bg.outputs[0], g.node("ShaderNodeOutputWorld").inputs[0])
    so = sky.sun_lamp((-0.4, -0.5, 0.75), moon)
    so.data.color, so.data.angle = (0.72, 0.84, 1.0), 0.02
    return so


def day_world(sun=(38.0, 205.0), clouds=0.55):
    so = sky.pad_world(*sun, clouds=clouds)
    so.data.energy = 4.2
    return so


# --- Small geometry helpers -------------------------------------------------------------------------------------------------
def poly_ccw(pts):
    pts = [tuple(p[:2]) for p in pts]
    if pts[0] == pts[-1]:
        pts = pts[:-1]
    a = sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]))
    return pts if a > 0 else pts[::-1]


def flat(name, pts, z, mat):
    bm = bmesh.new()
    lid(bm, pts, z)
    return ss.new_obj(name, bm, mat, smooth=False)


def walls(bm, pts, z0, z1, skip=()):
    pts = poly_ccw(pts)
    for i, (a, b) in enumerate(zip(pts, pts[1:] + pts[:1])):
        if i not in skip:
            bm.faces.new([bm.verts.new(v) for v in ((*a, z0), (*b, z0), (*b, z1), (*a, z1))])


def lid(bm, pts, z):
    """A flat face over any outline, facing up. Notched outlines too, which one big face would fill wrongly."""
    pts = poly_ccw(pts)
    v = [bm.verts.new((x, y, z)) for x, y in pts]
    for a, b, c in tessellate_polygon([[Vector((x, y, 0)) for x, y in pts]]):
        turn = (pts[b][0] - pts[a][0]) * (pts[c][1] - pts[a][1]) - (pts[b][1] - pts[a][1]) * (pts[c][0] - pts[a][0])
        if abs(turn) > 1e-6:
            bm.faces.new((v[a], v[b], v[c]) if turn > 0 else (v[a], v[c], v[b]))


def quad(bm, *v):
    return bm.faces.new([bm.verts.new(p) for p in v])


def obox(bm, c, along, size):
    """A box centred at c, its x along the horizontal direction `along`."""
    ss.box(bm, c, size, Matrix.Rotation(math.atan2(along[1], along[0]), 3, "Z"))


def link(ob_data, name, loc=(0, 0, 0), rz=0.0, scale=1.0, parent=None):
    o = bpy.data.objects.new(name, ob_data)
    o.location, o.rotation_euler = loc, (0, 0, rz)
    o.scale = (scale,) * 3 if isinstance(scale, (int, float)) else scale
    bpy.context.collection.objects.link(o)
    o.parent = parent
    return o


def lamp(kind, at, power, color=(1.0, 0.96, 0.90), toward=None, size=0.6, cone=100.0):
    li = bpy.data.lights.new("Lamp", kind)
    li.energy, li.color = power, color
    if kind == "SPOT":
        li.spot_size, li.spot_blend, li.shadow_soft_size = math.radians(cone), 0.6, size
    elif kind == "AREA":
        li.size = size
    else:
        li.shadow_soft_size = size
    o = link(li, "Lamp", at)
    if toward is not None:
        o.rotation_euler = (Vector(toward) - Vector(at)).to_track_quat("-Z", "Y").to_euler()
    ss.setp(o, "visible_camera", False)
    return o


def ribbon(name, pts, width, z, mat, ease=0.0, side=0.0, dash=None):
    """A strip along a polyline: roads, kerbs and painted lines (dash: (on, off) metres)."""
    path = Path2(pts, max(ease, 0.5))
    bm = bmesh.new()
    if dash:
        s = 0.0
        while s < path.length - dash[0]:
            a, b = path.at(s, side)[0], path.at(s + dash[0], side)[0]
            d = (b - a).normalized()
            n = Vector((-d.y, d.x, 0)) * width / 2
            quad(bm, a - n + Vector((0, 0, z)), b - n + Vector((0, 0, z)), b + n + Vector((0, 0, z)), a + n + Vector((0, 0, z)))
            s += sum(dash)
    else:
        k = max(2, int(path.length / 6.0))
        row = []
        for i in range(k + 1):
            s = path.length * i / k
            row.append([bm.verts.new((*path.at(s, side + e * width / 2)[0][:2], z)) for e in (-1, 1)])
        for a, b in zip(row, row[1:]):
            bm.faces.new((a[0], b[0], b[1], a[1]))
    return ss.new_obj(name, bm, mat, smooth=False)


# --- Ground, roads and lawns --------------------------------------------------------------------------------------------------
def build_ground(night, east=False):
    """The production site's aerial tile, the launch site's to its east when a shot looks that way, and flats beyond."""
    ox, oy = MAP["origin_utm14n"]
    def rect(t):
        x0, y0, x1, y1 = json.loads((TERRAIN / t / "landscape.json").read_text())["bbox_utm"]
        return x0 - ox, y0 - oy, x1 - ox, y1 - oy
    x0, y0, x1, y1 = rect("starbase_production")
    flat("GroundWest", [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], -0.02, mat_ground("starbase_production", night))
    if east:
        a0, b0, a1, b1 = rect("starbase")
        flat("GroundEast", [(x1, b0), (a1, b0), (a1, b1), (x1, b1)], -0.02, mat_ground("starbase", night))
    flat("FarFlats", [(-40000, -40000), (40000, -40000), (40000, 40000), (-40000, 40000)], -0.6, mat_far(night))
    white, yellow = plain("LineWhite", (0.62, 0.62, 0.60), 0.6), plain("LineYellow", (0.62, 0.40, 0.04), 0.6)
    ribbon("HighwayShoulder", HIGHWAY, 14.5, 0.015, plain("Shell", (0.36, 0.33, 0.28), 0.95), 14.0)
    ribbon("Highway", HIGHWAY, 11.6, 0.04, mat_road(), 14.0)
    for e in (-5.2, 5.2):
        ribbon("EdgeLine", HIGHWAY, 0.14, 0.055, white, 14.0, e)
    near = [p for p in HIGHWAY if -900 < p[0] < 3200]
    for e in (-0.95, 0.95):
        ribbon("CentreLine", near, 0.13, 0.055, yellow, 14.0, e)
        ribbon("CentreDash", near, 0.13, 0.055, yellow, 14.0, e * 0.62, (3.0, 9.0))
    conc = mat_road("YardConcrete", (0.33, 0.32, 0.30))
    ribbon("YardRoad", [_out1[:2], (-104.0, 124.0)] + YARD_OUT, 17.0, 0.03, conc, 12.0)
    flat("Yard", [DOOR1[:2], (-121, 80), (-160, 80), (-160, 160), (-122, 138), (-85, 177), (-3, 101), (-56, 70)], 0.02, conc)


def lawn_edge():
    """The road side of the lawn in front of Starfactory."""
    s0, s1 = ROAD.near(128.0, -20.0), ROAD.near(418.0, 338.0)
    n = 24
    return [ROAD.at(s0 + (s1 - s0) * i / n, 8.0)[0] for i in range(n + 1)]


def build_lawn():
    m = bpy.data.materials.get("Lawn")
    if not m:
        m, g = _mat("Lawn")
        pos = g.node("ShaderNodeNewGeometry").outputs["Position"]
        b = g.node("ShaderNodeBsdfPrincipled", Roughness=0.85)
        g.put(b.inputs["Base Color"], g.scale_rgb((0.075, 0.19, 0.022), g.math("MULTIPLY",
              g.smooth(g.noise(pos, 5.0, 6.0, 0.7), 0.3, 0.7, 0.7, 1.3), g.smooth(g.noise(pos, 0.08, 4.0, 0.6), 0.3, 0.7, 0.85, 1.15))))
        bump = g.node("ShaderNodeBump", Strength=0.6, Distance=0.05)
        g.put(bump.inputs["Height"], g.noise(pos, 14.0, 4.0, 0.7))
        g.nt.links.new(bump.outputs["Normal"], b.inputs["Normal"])
        _out(g, b)
    inner = [(118.6, 16.9), (276.6, 189.4), (297.6, 215.2), (309.6, 231.6), (370.8, 320.8), (366.0, 345.0)]
    flat("Lawn", inner + [tuple(p[:2]) for p in reversed(lawn_edge())], 0.03, m)
    flat("Plaza", [(312.6, 254.2), (360.8, 325.3), (326.6, 392.4), (337.9, 397.9), (350.6, 403.9), (362.5, 354.8),
                   (370.8, 320.8), (309.6, 231.6)], 0.045, plain("Paving", (0.42, 0.41, 0.39), 0.8))
    return m


# --- The bays --------------------------------------------------------------------------------------------------------------------
def girts(bm, a, b, z, n, depth=3.6, drop=7.2):
    """One level of the Megabays' outside bracing on the wall from a to b: a chord held off the wall by a flat zigzag,
    with struts running down to the wall below."""
    a, b, n = Vector((*a[:2], z)), Vector((*b[:2], z)), Vector(n)
    L = (b - a).length
    k = max(2, round(L / 5.0))
    oa, ob = a + n * depth, b + n * depth
    ss.beam(bm, oa, ob, 0.42)
    for i in range(k):
        p, q = a.lerp(b, i / k), a.lerp(b, (i + 1) / k)
        mid = oa.lerp(ob, (i + 0.5) / k)
        ss.beam(bm, p, mid, 0.24)
        ss.beam(bm, mid, q, 0.24)
    for i in range(max(2, round(L / 9.0)) + 1):
        f = i / max(2, round(L / 9.0))
        ss.beam(bm, oa.lerp(ob, f), a.lerp(b, f) - Vector((0, 0, drop)), 0.26)


def build_megabay(name, night, lit_top, door_open=1.0):
    """One Megabay: dark ribbed walls, ten rings of outside bracing, a window band under the roof, and the tall door
    with the bright white hall behind it."""
    pts = poly_ccw([p for p in NAMED[name]["pts"]])
    H = NAMED[name]["h"]
    door, inward = (DOOR1, -N) if name == "megabay1" else (DOOR2, -U)
    t = Vector((-inward.y, inward.x, 0.0))
    # the four true corners, dropping the points in the middle of a side
    c = [p for i, p in enumerate(pts) if abs((Vector(p) - Vector(pts[i - 1])).normalized().cross(
        (Vector(pts[(i + 1) % len(pts)]) - Vector(p)).normalized())) > 0.5]
    clad, frame, hall, glass, roof = (bmesh.new() for _ in range(5))
    zb = (H - 11.0, H - 5.0)                                                 # the window band
    for a, b in zip(c, c[1:] + c[:1]):
        va, vb = Vector((*a, 0)), Vector((*b, 0))
        d = (vb - va).normalized()
        n = Vector((d.y, -d.x, 0.0))
        up = lambda p, z: (p.x, p.y, z)                                      # noqa: E731
        has_door = n.dot(-inward) > 0.9
        spans = [(va, vb)]
        if has_door:
            mid = va + d * (door - va).dot(d)
            l, r = mid - d * DOOR[0] / 2, mid + d * DOOR[0] / 2
            spans = [(va, l), (r, vb)]
            quad(clad, up(l, DOOR[1]), up(r, DOOR[1]), up(r, zb[0]), up(l, zb[0]))
            for p in (l, r):
                ss.beam(frame, p + n * 0.2, p + n * 0.2 + Vector((0, 0, DOOR[1])), 0.7)
            ss.beam(frame, l + n * 0.2 + Vector((0, 0, DOOR[1])), r + n * 0.2 + Vector((0, 0, DOOR[1])), 0.8)
        for p, q in spans:
            quad(clad, up(p, 0), up(q, 0), up(q, zb[0]), up(p, zb[0]))
        quad(clad, up(va, zb[1]), up(vb, zb[1]), up(vb, H), up(va, H))
        gi = 0.25
        quad(glass, up(va - n * gi, zb[0]), up(vb - n * gi, zb[0]), up(vb - n * gi, zb[1]), up(va - n * gi, zb[1]))
        if not (name == "megabay2" and n.dot(N) > 0.9):                      # its village side is bare in the photos
            for lv in range(1, 10):
                z = lv * GIRT - 1.0
                if z > zb[0] - 1:
                    break
                for p, q in (spans if z < DOOR[1] + 2 else [(va, vb)]):
                    girts(frame, p, q, z, n)
    lid(roof, c, H)
    # The hall behind the door: white walls and floor, work platforms round the vehicle, strip lights up the back wall.
    depth, half = 34.0, 15.0
    o = door + inward * 0.4
    e = [o - t * half, o + t * half, o + t * half + inward * depth, o - t * half + inward * depth]
    walls(hall, [p[:2] for p in e], 0.02, DOOR[1] + 5)
    doomed = [f for f in hall.faces if abs((f.calc_center_median() - door).dot(inward) - 0.4) < 0.2]
    bmesh.ops.delete(hall, geom=doomed, context="FACES")
    lid(hall, [p[:2] for p in e], 0.05)
    lid(hall, [p[:2] for p in e], DOOR[1] + 5)
    steel, tubes = bmesh.new(), bmesh.new()
    for lv in range(1, 9):
        z = lv * 9.6
        for s in (-1, 1):
            obox(steel, door + inward * 19 + t * s * 10.0 + Vector((0, 0, z)), t, (6.5, 22.0, 0.5))
            site.rails(steel, [door + inward * u + t * s * 6.8 + Vector((0, 0, z + 0.25)) for u in (8.5, 29.5)], every=3.0)
            for u in (9.0, 18.5, 29.0):
                ss.beam(steel, door + inward * u + t * s * 12.8 + Vector((0, 0, z)),
                        door + inward * u + t * s * 7.0 + Vector((0, 0, z - 4.5)), 0.3)
        for s in (-0.72, 0.0, 0.72):
            obox(tubes, door + inward * 33.6 + t * s * 14 + Vector((0, 0, z + 3.5)), t, (6.0, 0.15, 0.3))
        for s in (-1, 1):
            obox(tubes, door + inward * 14 + t * s * 14.7 + Vector((0, 0, z + 3.5)), inward, (14.0, 0.15, 0.3))
    ss.new_obj(name + "_Clad", clad, mat_clad("BayCladding", (0.062, 0.076, 0.078)), False)
    ss.new_obj(name + "_Girts", frame, site.paint("BaySteel", (0.19, 0.20, 0.215), 0.5, 0.35), False)
    ss.new_obj(name + "_Hall", hall, mat_clad("HallWhite", (0.66, 0.68, 0.70), 0.5, 0.9, 4.8, 0.04, 0.03), False)
    ss.new_obj(name + "_Platforms", steel, plain("PlatformWhite", (0.58, 0.60, 0.62), 0.5), False)
    ss.new_obj(name + "_Strips", tubes, plain("StripLight", (1.0, 0.98, 0.94), 0.5, 0.0, 8.0 if night else 6.0), False)
    ss.new_obj(name + "_Roof", roof, plain("RoofDark", (0.05, 0.05, 0.052), 0.9), False)
    ss.new_obj(name + "_Windows", glass, mat_glass(name + "Glass", 3.0, 2.4, zb[0], (lit_top if night else 0.0),
                                                   (0.86, 0.95, 1.0), 0.9), False)
    if door_open < 1.0:
        shut = bmesh.new()
        h = DOOR[1] * (1 - door_open)
        obox(shut, door + Vector((0, 0, DOOR[1] - h / 2)), t, (DOOR[0], 0.3, h))
        ss.new_obj(name + "_Door", shut, mat_clad("DoorCladding", (0.10, 0.105, 0.11), 0.5, 0.45, 4.0), False)
    if night:
        for z, p in ((70.0, 9000.0), (45.0, 9000.0), (18.0, 9000.0)):
            lamp("AREA", door + inward * 26 + Vector((0, 0, z)), p, (0.96, 0.98, 1.0), door + inward * 12 + Vector((0, 0, z - 9)), 14.0)
        for s in (-1, 1):                                                    # the wall lamps either side of the door
            for u in (9.0,):
                p = door - inward * 4.5 + t * s * (DOOR[0] / 2 + u) + Vector((0, 0, 14.0))
                lamp("SPOT", p, 9000.0, (1.0, 0.80, 0.52), p + inward * 4 + Vector((0, 0, -12)), 0.2, 130)
        if name == "megabay2":                                              # red obstruction lights on the taller-lit bay
            red = bmesh.new()
            for p in c:
                bmesh.ops.create_icosphere(red, subdivisions=2, radius=0.7, matrix=Matrix.Translation((*p, H + 1.2)))
                lamp("POINT", (*p, H + 2.2), 3500.0, (1.0, 0.03, 0.02), size=0.5)
            ss.new_obj("Obstruction", red, plain("RedLamp", (1.0, 0.02, 0.01), 0.5, 0.0, 60.0))


def build_gigabay(night):
    """The Gigabay, closed in by December 2026: smooth dark walls 116 m tall, a thread of windows under the roof, open
    doors low on its end walls and the yellow-lit truss where it opens over Starfactory's roof."""
    c = [(-10.0, 87.3), (88.2, -3.7), (10.0, -87.3), (-88.2, 3.7)]
    H = NAMED["gigabay"]["h"]
    clad, glass, roof, opening, steel, trim = (bmesh.new() for _ in range(6))
    pts = poly_ccw(c)
    for a, b in zip(pts, pts[1:] + pts[:1]):
        va, vb = Vector((*a, 0)), Vector((*b, 0))
        d = (vb - va).normalized()
        n = Vector((d.y, -d.x, 0.0))
        L = (vb - va).length
        up = lambda p, z: (p.x, p.y, z)                                      # noqa: E731
        z0 = 0.0
        if n.dot(N) > 0.9:                                                   # over the factory roof
            z0 = 27.0
            quad(opening, up(va - n * 9, 0), up(vb - n * 9, 0), up(vb - n * 9, z0), up(va - n * 9, z0))
            k = 14
            for i in range(k + 1):
                p = va.lerp(vb, i / k)
                ss.beam(steel, up(p, FACTORY_H), up(p, z0), 0.7)
                if i < k:
                    q = va.lerp(vb, (i + 1) / k)
                    ss.beam(steel, up(p, FACTORY_H if i % 2 else z0), up(q, z0 if i % 2 else FACTORY_H), 0.4)
            ss.beam(steel, up(va, z0), up(vb, z0), 1.1)
        holes = []
        if abs(n.dot(U)) > 0.9:                                              # end walls: two doors each (OSM's nodes)
            holes = [(0.27 * L, 0.27 * L + 18.5), (0.73 * L - 18.5, 0.73 * L)]
        x = 0.0
        for h0, h1 in holes:
            p, q, r = va + d * x, va + d * h0, va + d * h1
            quad(clad, up(p, z0), up(q, z0), up(q, 105), up(p, 105))
            quad(clad, up(q, 17), up(r, 17), up(r, 105), up(q, 105))
            quad(opening, up(q - n * 6, 0), up(r - n * 6, 0), up(r - n * 6, 17), up(q - n * 6, 17))
            for s in (q, r):                                                 # the closed door's edges above the opening
                ss.beam(trim, up(s + n * 0.1, 0), up(s + n * 0.1, 82), 0.5)
            ss.beam(trim, up(q + n * 0.1, 82), up(r + n * 0.1, 82), 0.5)
            x = h1
        quad(clad, up(va + d * x, z0), up(vb, z0), up(vb, 105), up(va + d * x, 105))
        quad(clad, up(va, 107.2), up(vb, 107.2), up(vb, H), up(va, H))
        quad(glass, up(va - n * 0.2, 105), up(vb - n * 0.2, 105), up(vb - n * 0.2, 107.2), up(va - n * 0.2, 107.2))
    lid(roof, c, H - 1.2)
    rnd = random.Random(4)
    for _ in range(26):
        p = U * rnd.uniform(-55, 55) + N * rnd.uniform(-45, 45)
        obox(roof, p + Vector((0, 0, H - 0.2)), U, (rnd.uniform(3, 7), rnd.uniform(2, 4), 2.0))
    ss.new_obj("Gigabay_Clad", clad, mat_clad("GigaCladding", (0.040, 0.043, 0.047), 0.38, 1.1, 11.6, 0.02, 0.06), False)
    ss.new_obj("Gigabay_Trim", trim, plain("GigaTrim", (0.075, 0.08, 0.085), 0.5), False)
    ss.new_obj("Gigabay_Roof", roof, plain("RoofDark", (0.05, 0.05, 0.052), 0.9), False)
    ss.new_obj("Gigabay_Glass", glass, mat_glass("GigaGlass", 3.4, 2.0, 104.6, 0.4 if night else 0.0, (0.75, 0.93, 1.0), 0.6), False)
    ss.new_obj("Gigabay_Open", opening, plain("GigaInside", (0.95, 0.72, 0.36), 0.6, 0.0, 0.35 if night else 0.05), False)
    ss.new_obj("Gigabay_Steel", steel, plain("GigaTruss", (0.42, 0.30, 0.10), 0.5), False)
    if night:
        for s in (-30.0, 0.0, 30.0):                                          # wash up the south-west wall
            p = -N * 78 + U * s
            lamp("SPOT", p + Vector((0, 0, 17)), 60000.0, (1.0, 0.84, 0.62), -N * 57 + U * s + Vector((0, 0, 40)), 1.0, 95)
        for s in (-1, 1):
            p = U * -86 + N * s * 32
            lamp("SPOT", p + Vector((0, 0, 22)), 30000.0, (1.0, 0.93, 0.82), p + Vector((0, 0, 0)), 0.6, 140)


def build_starfactory(night):
    """Starfactory: a white-walled hall under one huge pale roof, the black wing with its glass strip along the highway,
    and the glass offices at the corner with the X on them."""
    pts = poly_ccw(NAMED["starfactory"]["pts"])
    wall, roof, units = bmesh.new(), bmesh.new(), bmesh.new()
    walls(wall, pts, 0.0, FACTORY_H)
    lid(roof, pts, FACTORY_H)
    rnd = random.Random(9)
    inside = lambda q: _in_poly(q, pts)                                      # noqa: E731
    for i in range(-3, 9):
        for j in range(2, 13):
            q = Vector((20, 40, 0)) + N * j * 26 + U * (i * 24 - 60) + Vector((rnd.uniform(-5, 5), rnd.uniform(-5, 5), 0))
            if all(inside((q + v)[:2]) for v in (U * 9, -U * 9, N * 9, -N * 9)):
                obox(units, q + Vector((0, 0, FACTORY_H + 1.2)), N, (rnd.choice((4.5, 6.0, 7.5)), 2.6, 2.4))
    # The black wing along the highway: dark panels over a glass strip on a white plinth.
    line = [(98.0, 6.9), (112.4, 22.6), (241.7, 163.3), (255.9, 179.3), (269.5, 195.4), (283.1, 212.6), (298.5, 233.9), (312.6, 254.2)]
    black, strip, plinth, slope = (bmesh.new() for _ in range(4))
    total = sum(math.dist(a, b) for a, b in zip(line, line[1:]))
    s, back = 0.0, []
    for a, b in zip(line, line[1:]):
        d = Vector((b[0] - a[0], b[1] - a[1], 0)).normalized()
        n = Vector((d.y, -d.x, 0.0))
        L = math.dist(a, b)
        A, B = Vector((*a, 0)) + n * 0.5, Vector((*b, 0)) + n * 0.5
        # The glass strip is 5 m tall and climbs to full height in the last 45 m before the offices.
        cuts = [0.0] + [k for k in (L * i / 6 for i in range(1, 6)) if s + L > total - 60] + [L]
        top = lambda u: 8.0 + max(0.0, (s + u - (total - 45.0)) / 45.0) * (OFFICE_H - 9.0)     # noqa: E731,B023
        for u0, u1 in zip(cuts, cuts[1:]):
            P, Q = A + d * u0, A + d * u1
            quad(plinth, (*P[:2], 0), (*Q[:2], 0), (*Q[:2], 2.8), (*P[:2], 2.8))
            quad(strip, (*P[:2], 2.8), (*Q[:2], 2.8), (*Q[:2], top(u1)), (*P[:2], top(u0)))
            quad(black, (*P[:2], top(u0)), (*Q[:2], top(u1)), (*Q[:2], OFFICE_H), (*P[:2], OFFICE_H))
        quad(slope, (*A[:2], OFFICE_H), (*B[:2], OFFICE_H), (*(B - n * 26)[:2], FACTORY_H + 0.1), (*(A - n * 26)[:2], FACTORY_H + 0.1))
        s += L
    end = Vector((*line[0], 0))
    quad(black, end, end - N.cross(Vector((0, 0, 1))) * 26, (*(end - U * 26)[:2], FACTORY_H), (*end[:2], OFFICE_H))
    # The offices.
    off = [(312.6, 254.2), (360.8, 325.3), (326.6, 392.4), (321.7, 386.4), (249.2, 390.8), (244.8, 337.2), (235.0, 326.8)]
    front, sides, oroof = bmesh.new(), bmesh.new(), bmesh.new()
    for a, b in zip(off, off[1:] + off[:1]):
        glassy = a in off[:2]
        bm = front if glassy else sides
        z1 = OFFICE_H if glassy or b == off[0] else FACTORY_H + 1.0
        quad(bm, (*a, 0), (*b, 0), (*b, z1), (*a, z1))
    tri = [off[0], off[1], off[2], (285.0, 372.0), (262.0, 300.0)]
    lid(oroof, tri, OFFICE_H)
    walls(sides, tri, FACTORY_H, OFFICE_H - 0.05, skip=())
    lid(oroof, off, FACTORY_H + 0.9)
    white = mat_clad("FactoryWhite", (0.50, 0.51, 0.52), 0.55, 0.6, 5.4, 0.03, 0.04)
    ss.new_obj("Factory_Walls", wall, white, False)
    ss.new_obj("Factory_Roof", roof, mat_road("FactoryRoof", (0.36, 0.34, 0.31)), False)
    ss.new_obj("Factory_Units", units, plain("RoofUnits", (0.55, 0.55, 0.53), 0.6), False)
    ss.new_obj("Wing_Black", black, mat_clad("WingBlack", (0.012, 0.0125, 0.014), 0.22, 3.0, 8.0, 0.006, 0.10), False)
    ss.new_obj("Wing_Slope", slope, plain("WingRoof", (0.03, 0.03, 0.032), 0.6), False)
    ss.new_obj("Wing_Glass", strip, mat_glass("WingGlass", 5.6, 1.5, 2.8, 0.4 if night else 0.0, (0.72, 0.95, 0.98), 0.98), False)
    ss.new_obj("Wing_Plinth", plinth, plain("Plinth", (0.62, 0.62, 0.60), 0.7), False)
    ss.new_obj("Office_Glass", front, mat_glass("OfficeGlass", 4.8, 1.6, 0.0, 0.42 if night else 0.0, share=0.8), False)
    ss.new_obj("Office_Sides", sides, white, False)
    ss.new_obj("Office_Roof", oroof, plain("OfficeRoof", (0.40, 0.38, 0.35), 0.9), False)
    # The X, white on the glass facing the village.
    a, b = Vector((*off[1], 0)), Vector((*off[2], 0))
    d = (b - a).normalized()
    n = Vector((d.y, -d.x, 0.0))
    logo = bmesh.new()
    at = a + d * 55.0 + n * 0.35 + Vector((0, 0, 14.8))
    draw_x(logo, at, d, 15.0)
    ss.new_obj("OfficeX", logo, plain("LogoWhite", (0.95, 0.96, 1.0), 0.4, 0.0, 3.0 if night else 0.35), False)
    if night:
        for f in (0.2, 0.5, 0.8):
            p = a.lerp(b, f) + n * 6 + Vector((0, 0, 6))
            lamp("AREA", p, 2500.0, (1.0, 0.9, 0.75), p + n * 8 - Vector((0, 0, 6)), 8.0)
        for f in (0.1, 0.3, 0.5, 0.7, 0.9):                                    # light spilling from the strip on the lawn
            q = Vector((*line[1], 0)).lerp(Vector((*line[4], 0)), f)
            lamp("AREA", q + U * 1.5 + Vector((0, 0, 5)), 2600.0, (0.72, 0.95, 1.0), q + U * 12, 7.0)
        for p, q in (((150, 385), (140, 372)), ((190, 348), (180, 335)), ((95, 398), (100, 385)), ((-30, 262), (-20, 250)), ((20, 316), (30, 305))):
            lamp("SPOT", (*p, 11.0), 16000.0, (1.0, 0.88, 0.70), (*q, 0.0), 0.4, 140)


def _in_poly(q, pts):
    x, y = q
    hit = False
    for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
        if (y0 > y) != (y1 > y) and x < (x1 - x0) * (y - y0) / (y1 - y0) + x0:
            hit = not hit
    return hit


def draw_x(bm, at, d, w):
    """The company's X: one straight stroke and one long swoosh, w wide, flat on the wall whose right is -d."""
    r, up = d * 1.0, Vector((0, 0, 1))
    def P(u, v):
        return at + r * u * w + up * v * w
    quad(bm, P(-0.50, 0.17), P(-0.36, 0.17), P(0.20, -0.17), P(0.06, -0.17))
    n = 16
    lo, hi = [], []
    for i in range(n + 1):
        f = i / n
        x = -0.50 + 1.12 * f
        y = -0.17 + 0.40 * f ** 0.62
        t = 0.060 * (1.0 - f) + 0.004
        lo.append(P(x + 0.03, y - t * 0.35))
        hi.append(P(x - 0.02, y + t))
    for i in range(n):
        quad(bm, lo[i], lo[i + 1], hi[i + 1], hi[i])


# --- The rest of the site ----------------------------------------------------------------------------------------------------------
BIG = {1413320503, 984432804, 1174313744, 793507091, 1252887571, 1174316205, 1265276294, 1270592420, 1487066435,
       1249367958, 1201582197, 1343347732, 1387372823, 1201581916}


def build_yard(night, garden=True):
    """Everything between the bays and the flats: the engine shop, the parking garage, the tent, tanks, sheds and
    containers (OSM's small footprints), and the rocket garden."""
    conc, white = plain("GarageConcrete", (0.45, 0.43, 0.39), 0.85), plain("TentWhite", (0.66, 0.66, 0.64), 0.6)
    b = bmesh.new()                                                          # the engine shop on Megabay 1's flank
    pts = WAYS[1265276294]["pts"]
    walls(b, pts, 0, 15.8)
    lid(b, pts, 15.8)
    ss.new_obj("EngineShop", b, mat_clad("ShopGrey", (0.16, 0.165, 0.17), 0.5), False)
    # The garage beside the Gigabay, its long side to the yard road and a mural on its corner.
    g, dark, mural = bmesh.new(), bmesh.new(), bmesh.new()
    gc = Vector((-60.0, -62.0, 0.0))
    for k in range(5):
        obox(g, gc + Vector((0, 0, 0.4 + 3.6 * k)), U, (86.0, 31.0, 0.5))
        for s in (-1, 1):
            obox(g, gc + N * s * 15.4 + Vector((0, 0, 1.2 + 3.6 * k)), U, (86.0, 0.3, 1.1))
            obox(g, gc + U * s * 42.9 + Vector((0, 0, 1.2 + 3.6 * k)), U, (0.3, 31.0, 1.1))
    obox(dark, gc + Vector((0, 0, 7.2)), U, (84.0, 29.0, 14.0))
    obox(mural, gc - N * 15.75 + U * 14.0 + Vector((0, 0, 7.6)), U, (56.0, 0.25, 15.0))
    ss.new_obj("Garage", g, conc, False)
    ss.new_obj("GarageInside", dark, plain("GarageDark", (0.10, 0.09, 0.08), 0.9, 0.0, 1.2 if night else 0.0), False)
    ss.new_obj("Mural", mural, _mural(), False)
    # The long fabric tent.
    t = bmesh.new()
    q = [Vector((*p, 0)) for p in poly_ccw(WAYS[1174316205]["pts"])]
    c = sum(q, Vector()) / 4
    n = 14
    for i in range(n):
        for s, (u0, u1) in enumerate(((i / n, (i + 1) / n),)):
            a0, a1 = math.pi * u0, math.pi * u1
            for v0, v1 in ((-60.0, 60.0),):
                f = lambda a, v: c + N * v + U * 18.0 * math.cos(a) + Vector((0, 0, 14.0 * math.sin(a) ** 0.8 if math.sin(a) > 0 else 0))  # noqa: E731
                quad(t, f(a0, v0), f(a0, v1), f(a1, v1), f(a1, v0))
    for v in (-60.0, 60.0):
        t.faces.new([t.verts.new(c + N * v + U * 18 * math.cos(math.pi * i / n) + Vector((0, 0, 14 * max(0.0, math.sin(math.pi * i / n)) ** 0.8))) for i in range(n + 1)])
    ss.new_obj("Tent", t, white, False)
    # Long shade roof beside the highway parking, a light strip along its edge.
    r, strip = bmesh.new(), bmesh.new()
    lid(r, WAYS[1201582197]["pts"], 4.2)
    ss.new_obj("ParkingRoof", r, plain("ShadeRoof", (0.08, 0.08, 0.085), 0.8), False)
    ss.beam(strip, (-282, -406, 4.1), (-69.5, -181.5, 4.1), 0.3)
    ss.new_obj("ParkingStrip", strip, plain("CoolStrip", (0.62, 0.85, 1.0), 0.5, 0.0, 16.0 if night else 0.3), False)
    # Tanks and every small footprint.
    tanks, boxes, vans = bmesh.new(), bmesh.new(), bmesh.new()
    for w in MAP["ways"]:
        if w["id"] in BIG or w["kind"] not in ("building", "man_made") or len(w["pts"]) < 4:
            continue
        p = poly_ccw(w["pts"])
        cx, cy = sum(x for x, _ in p) / len(p), sum(y for _, y in p) / len(p)
        if w["type"] == "storage_tank":
            rad = max(math.dist((cx, cy), v) for v in p)
            ss.lathe(tanks, [(rad, 0), (rad, (9.0 if rad > 4 else 11.0)), (rad * 0.7, 10.2 if rad > 4 else 12.2), (0.05, 10.8 if rad > 4 else 12.6)], (cx, cy, 0), 20)
        elif cy < 440 and w["type"] != "house":
            h = w["h"] if w["h"] and w["h"] < 20 else 3.2
            walls(boxes, p, 0, h)
            lid(boxes, p, h)
    rnd = random.Random(21)
    for _ in range(230):                                                      # stored steel, racks and containers
        q = Vector((-260, -120, 0)) + N * rnd.uniform(-150, 100) + U * rnd.uniform(-70, 75)
        if min((q - BOOSTER_PATH.raw(s)).length for s in range(100, 420, 12)) < 17 or abs((q - c).dot(U)) < 24 and abs((q - c).dot(N)) < 66:
            continue
        kind = rnd.random()
        size = (6.1, 2.4, 2.6) if kind < 0.45 else (rnd.uniform(3, 9), rnd.uniform(1.5, 3), rnd.uniform(0.6, 2.2))
        obox(vans if kind < 0.25 else boxes, q + Vector((0, 0, size[2] / 2)), U if rnd.random() < 0.6 else N, size)
    ss.new_obj("Tanks", tanks, plain("TankWhite", (0.62, 0.62, 0.60), 0.45))
    ss.new_obj("Sheds", boxes, plain("ShedGrey", (0.40, 0.40, 0.39), 0.7), False)
    ss.new_obj("Containers", vans, plain("BoxBlue", (0.09, 0.14, 0.24), 0.6), False)
    if garden:
        b12 = ss.build_booster("GardenBooster", (-293, -1, 1.5))
        s20 = ss.build_ship("GardenShip", (-268, 22, 1.5), 2.4)
        for o in s20.children:                                                # retired Ship 20 wears few tiles now
            if o.name.startswith(("GardenShip_Tiles",)):
                o.data.materials[0] = bpy.data.materials["Stainless"]
            if "HeatTiles" in o.name:
                o.hide_render = True
        st = bmesh.new()
        for x, y in ((-293, -1), (-268, 22)):
            ss.lathe(st, [(5.4, 0.0), (5.4, 2.9), (4.7, 2.9), (4.7, 0.0)], (x, y, 0), 24)
        ss.lathe(st, [(4.5 * math.sqrt(max(0.0, 1 - (z / 17) ** 1.7)), z) for z in range(0, 17)] + [(0.05, 17)], (-189, 51, 0), 40)
        ss.new_obj("GardenStands", st, plain("StandDark", (0.10, 0.10, 0.11), 0.5, 0.4))
        assert b12 and s20
    if night:
        for x, y, p in ((-230, 95, 5e4), (-150, 120, 5e4), (-40, 128, 5e4), (-275, -45, 6e4), (-190, -95, 6e4), (-300, 40, 5e4),
                        (-250, -150, 6e4), (-300, -230, 5e4), (-230, -260, 5e4), (-115, -45, 4e4), (-10, -120, 4e4), (-60, 215, 3e4),
                        (-190, 20, 5e4), (-160, -45, 5e4), (-240, -60, 6e4), (-330, -90, 6e4), (-340, -170, 6e4), (-215, -200, 6e4),
                        (-90, -130, 4e4), (-170, 175, 4e4), (-150, 215, 4e4), (-205, 105, 5e4), (-270, -110, 6e4), (-350, -270, 5e4)):
            lamp("SPOT", (x, y, 24.0), p * 1.15, (0.90, 0.96, 1.0) if (x + y) % 2 else (1.0, 0.93, 0.82), (x + 6, y - 6, 0), 0.5, 150)
        for k in (-28.0, 0.0, 28.0):
            lamp("SPOT", gc + U * k + Vector((0, 0, 28)), 24000.0, (1.0, 0.82, 0.46), gc + U * k, 0.6, 110)
        for x, y in ((-281, 10), (-255, 35), (-305, -20)):
            lamp("SPOT", (x + 16, y + 12, 1.5), 40000.0, (1.0, 0.95, 0.86), (x, y, 34), 0.5, 60)


def _mural():
    m, g = _mat("MarsMural")
    _, z, pos = _along(g)
    n = g.noise(pos, 0.05, 6.0, 0.6)
    rgb = g.mix(g.smooth(g.math("ADD", g.math("DIVIDE", z, 15.0), g.math("SUBTRACT", n, 0.5)), 0.35, 0.6), (0.30, 0.09, 0.04), (0.10, 0.20, 0.32))
    rgb = g.mix(g.smooth(g.noise(pos, 0.12, 5.0, 0.6), 0.55, 0.62), rgb, (0.42, 0.28, 0.19))
    b = g.node("ShaderNodeBsdfPrincipled", Roughness=0.7)
    g.put(b.inputs["Base Color"], rgb)
    _out(g, b)
    return m


# --- Plants, cars, people --------------------------------------------------------------------------------------------------------------
def mesh_of(ob):
    me = ob.data
    bpy.data.objects.remove(ob, do_unlink=True)
    return me


def palm_mesh(seed=1):
    rnd = random.Random(seed)
    bm = bmesh.new()
    for i in range(6):
        ss.lathe(bm, [(0.26 - 0.012 * i, i * 1.1), (0.23 - 0.012 * i, i * 1.1 + 1.1)], (0.03 * i * i * 0.4, 0, 0), 8)
    for f in bm.faces:
        f.material_index = 0
    top = Vector((0.4, 0, 6.6))
    for k in range(26):
        a, lift = rnd.uniform(0, 2 * math.pi), rnd.uniform(-0.2, 1.1)
        d, L = Vector((math.cos(a), math.sin(a), 0)), rnd.uniform(2.3, 3.2)
        side = Vector((-d.y, d.x, 0))
        prev = None
        for i in range(8):
            f = i / 7
            p = top + d * L * f * (1 - 0.18 * f) + Vector((0, 0, L * (lift * f - 1.15 * f * f)))
            w = 0.52 * math.sin(math.pi * min(1.0, 0.12 + f * 0.9)) + 0.02
            row = (bm.verts.new(p - side * w - Vector((0, 0, w * 0.7))), bm.verts.new(p), bm.verts.new(p + side * w - Vector((0, 0, w * 0.7))))
            if prev:
                for u in (0, 1):
                    bm.faces.new((prev[u], row[u], row[u + 1], prev[u + 1])).material_index = 1
            prev = row
    ob = ss.new_obj("Palm", bm, plain("PalmTrunk", (0.20, 0.15, 0.10), 0.9), False)
    ob.data.materials.append(_frond())
    return mesh_of(ob)


def _frond():
    """Palm fronds: solid along the rib, slit into leaflets toward the edges."""
    m, g = _mat("PalmFrond")
    pos = g.node("ShaderNodeTexCoord").outputs["Object"]
    b = g.node("ShaderNodeBsdfPrincipled", Roughness=0.6)
    g.put(b.inputs["Base Color"], g.mix(g.noise(pos, 1.5, 3.0, 0.5), (0.05, 0.10, 0.02), (0.13, 0.17, 0.05)))
    cut = g.node("ShaderNodeBsdfTransparent")
    mix = g.node("ShaderNodeMixShader")
    g.put(mix.inputs[0], g.smooth(g.noise(pos, 7.0, 2.0, 0.5), 0.40, 0.43))
    g.nt.links.new(cut.outputs[0], mix.inputs[1])
    g.nt.links.new(b.outputs[0], mix.inputs[2])
    _out(g, mix)
    return m


def tree_mesh(seed, r=3.2, h=5.5):
    """A leafy scrub tree or shrub: thousands of loose leaves in a lumpy crown."""
    rnd = random.Random(seed)
    bm = bmesh.new()
    ss.lathe(bm, [(0.16, 0.0), (0.10, h * 0.55)], (0, 0, 0), 6)
    blobs = [(Vector((rnd.gauss(0, r * 0.42), rnd.gauss(0, r * 0.42), h * rnd.uniform(0.45, 0.85))), r * rnd.uniform(0.35, 0.6)) for _ in range(9)]
    for _ in range(2600):
        c, rr = rnd.choice(blobs)
        v = Vector((rnd.gauss(0, 1), rnd.gauss(0, 1), rnd.gauss(0, 1))).normalized() * rr * rnd.uniform(0.7, 1.0)
        p = c + Vector((v.x, v.y, v.z * 0.75))
        a = Vector((rnd.gauss(0, 1), rnd.gauss(0, 1), rnd.gauss(0, 0.6))).normalized() * r * 0.055
        b = a.cross(v).normalized() * r * 0.035
        quad(bm, p - a, p - b, p + a, p + b).material_index = 1
    ob = ss.new_obj("Tree", bm, plain("PalmTrunk", (0.20, 0.15, 0.10), 0.9), False)
    ob.data.materials.append(plain("Leaves", (0.055, 0.085, 0.022), 0.7))
    return mesh_of(ob)


def grass_mesh(seed, n=260, spread=1.1, tall=0.75):
    rnd = random.Random(seed)
    bm = bmesh.new()
    for _ in range(n):
        p = Vector((rnd.gauss(0, spread * 0.5), rnd.gauss(0, spread * 0.5), 0))
        a = rnd.uniform(0, 2 * math.pi)
        lean = Vector((math.cos(a), math.sin(a), 0)) * rnd.uniform(0.05, 0.4) * tall
        w = Vector((-math.sin(a), math.cos(a), 0)) * 0.014
        h = tall * rnd.uniform(0.45, 1.1)
        m = p + lean * 0.35 + Vector((0, 0, h * 0.6))
        t = bm.verts.new(p + lean + Vector((0, 0, h)))
        r0, r1 = (bm.verts.new(p - w), bm.verts.new(p + w)), (bm.verts.new(m - w * 0.8), bm.verts.new(m + w * 0.8))
        bm.faces.new((r0[0], r0[1], r1[1], r1[0]))
        bm.faces.new((r1[0], r1[1], t))
    return mesh_of(ss.new_obj("Grass", bm, plain("GrassBlades", (0.13, 0.19, 0.045), 0.7), False))


def grow_verge(path, s0, s1, seed=5, near=8.0, far=26.0, per_m=2.2, sides=(-1, 1)):
    """Knee-high coastal grass along a stretch of road, for cameras near the ground."""
    rnd = random.Random(seed)
    kinds = [grass_mesh(k) for k in range(5)]
    for _ in range(int((s1 - s0) * per_m)):
        s, side = rnd.uniform(s0, s1), rnd.choice(sides)
        p, _h = path.at(s, side * (near + (far - near) * rnd.random() ** 1.5))
        link(rnd.choice(kinds), "Verge", p, rnd.uniform(0, 6.28), rnd.uniform(0.7, 1.5))


def build_plants(night):
    palms, trees = [palm_mesh(k) for k in range(3)], [tree_mesh(k) for k in range(4)]
    rnd = random.Random(12)
    spots = []
    for y0, y1, off in (((100.0, 449.0), (444.0, 416.0), 0.0),):                # San Martin Boulevard's median
        a, b = Vector((*y0, 0)), Vector((*y1, 0))
        for i in range(27):
            spots.append(a.lerp(b, i / 26))
    for i in range(9):                                                        # the lit avenue in the garden
        for s in (-7, 7):
            spots.append(Vector((-178, 38, 0)) + U * (i * 7.5) + N * s)
    for i in range(12):                                                       # in front of the offices
        spots.append(Vector((372, 338, 0)).lerp(Vector((345, 412, 0)), i / 11))
    for k, p in enumerate(spots):
        link(rnd.choice(palms), "Palm", p, rnd.uniform(0, 6.28), rnd.uniform(0.95, 1.35))
        if night and k % 2 == 0:
            lamp("SPOT", p + Vector((1.2, 0.8, 0.3)), 1500.0, (1.0, 0.72, 0.30), p + Vector((0, 0, 7)), 0.2, 80)
    for i in range(46):                                                       # low hedge along the wing
        p = Vector((118, 24, 0)).lerp(Vector((276, 199, 0)), i / 45) + U * 5
        link(rnd.choice(trees), "Hedge", p, rnd.uniform(0, 6.28), (0.35, 0.35, 0.22))
    s0, s1 = ROAD.near(-250, -410), ROAD.near(1500, 820)                      # scrub between the highway and the water
    for _ in range(420):
        p, _h = ROAD.at(rnd.uniform(s0, s1), -rnd.uniform(14, 36))
        link(rnd.choice(trees), "Scrub", p, rnd.uniform(0, 6.28), rnd.uniform(0.25, 0.55))
    return trees, palms


def car_mesh(name, c, truck=False):
    bm = bmesh.new()
    prof = [(-2.3, 0.35), (2.3, 0.35), (2.35, 0.8), (1.4, 1.0), (0.7, 1.5), (-1.3, 1.5), (-2.2, 1.05), (-2.35, 0.8)]
    if truck:
        prof = [(-2.85, 0.45), (2.85, 0.45), (2.9, 1.0), (0.45, 1.92), (-2.85, 1.38)]             # wedge pickup
    L = [bm.verts.new((x, -0.95, z)) for x, z in prof]
    R = [bm.verts.new((x, 0.95, z)) for x, z in prof]
    bm.faces.new(L)
    bm.faces.new(R[::-1])
    k = len(prof)
    for i in range(k):
        f = bm.faces.new((L[i], R[i], R[(i + 1) % k], L[(i + 1) % k]))
        if (not truck and i in (3, 5)) or (truck and i == 2):
            f.material_index = 1
    win = [(1.25, 1.12), (0.62, 1.42), (-1.2, 1.42), (-1.9, 1.12)] if not truck else [(1.75, 1.32), (0.45, 1.78), (-1.15, 1.58), (-1.3, 1.36)]
    for s in (-1, 1):
        f = bm.faces.new([bm.verts.new((x, s * 0.956, z)) for x, z in (win if s > 0 else win[::-1])])
        f.material_index = 1
        for x in ((-1.45, 1.45) if not truck else (-1.75, 1.8)):
            n = len(bm.faces)
            site.tube(bm, (x, s * 0.72, 0.36 if not truck else 0.44), (x, s * 0.98, 0.36 if not truck else 0.44), 0.36 if not truck else 0.44, 18)
            bm.faces.ensure_lookup_table()
            for f in bm.faces[n:]:
                f.material_index = 2
    x0, x1, zf, zr = (2.36, -2.36, 0.72, 0.85) if not truck else (2.89, -2.87, 0.97, 1.27)
    for s in (-0.65, 0.65):
        f = quad(bm, (x0, s - 0.22, zf - 0.07), (x0, s + 0.22, zf - 0.07), (x0, s + 0.22, zf + 0.07), (x0, s - 0.22, zf + 0.07))
        f.material_index = 3
    f = quad(bm, (x1, -0.85, zr - 0.05), (x1, -0.85, zr + 0.05), (x1, 0.85, zr + 0.05), (x1, 0.85, zr - 0.05))
    f.material_index = 4
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    ob = ss.new_obj(name, bm, plain(name + "Body", c, 0.3 if not truck else 0.32, 0.0 if not truck else 0.9), False)
    for m in (plain("CarGlass", (0.01, 0.01, 0.012), 0.05), plain("Tyre", (0.02, 0.02, 0.02), 0.9),
              plain("Headlight", (1.0, 0.97, 0.9), 0.3, 0.0, 40.0 if bpy.context.scene.get("night") else 1.0),
              plain("Taillight", (1.0, 0.02, 0.01), 0.3, 0.0, 14.0 if bpy.context.scene.get("night") else 0.4)):
        ob.data.materials.append(m)
    return mesh_of(ob)


def build_parking():
    kinds = [car_mesh(f"Car{i}", c) for i, c in enumerate(((0.55, 0.55, 0.55), (0.03, 0.03, 0.035), (0.25, 0.26, 0.28), (0.62, 0.62, 0.60), (0.20, 0.03, 0.03), (0.05, 0.09, 0.18)))]
    dark = [m for m in kinds]
    for me in dark:                                                          # parked: lights off
        me.materials[3] = me.materials[4] = plain("LampOff", (0.4, 0.4, 0.4), 0.3)
    rnd = random.Random(8)
    s0, s1 = ROAD.near(-300, -455), ROAD.near(-70, -215)
    s = s0
    while s < s1:
        p, h = ROAD.at(s, 14.0)
        if rnd.random() < 0.85:
            link(rnd.choice(kinds), "Parked", p, h + 1.15)
        s += 2.9
    for i in range(6):                                                       # the lot across San Martin Boulevard
        for j in range(26):
            if rnd.random() < 0.8:
                q = Vector((478.0, 440.0, 0)) + Vector((0.565, 0.825, 0)) * (j * 2.8 - 20) + Vector((-0.825, 0.565, 0)) * (i * 8.5 + 6)
                link(rnd.choice(kinds), "Parked", q, 2.54 + (0 if i % 2 else math.pi))
    return kinds


# --- Boca Chica Village --------------------------------------------------------------------------------------------------------------------
def _obb(pts):
    """Centre, long axis, half-length and half-width of a footprint's best-fitting rectangle."""
    pts = [Vector((*p, 0)) for p in poly_ccw(pts)]
    best = None
    for a, b in zip(pts, pts[1:] + pts[:1]):
        if (b - a).length < 0.2:
            continue
        d = (b - a).normalized()
        n = Vector((-d.y, d.x, 0))
        u, v = [p.dot(d) for p in pts], [p.dot(n) for p in pts]
        area = (max(u) - min(u)) * (max(v) - min(v))
        if best is None or area < best[0]:
            best = (area, d * (max(u) + min(u)) / 2 + n * (max(v) + min(v)) / 2, d, n, (max(u) - min(u)) / 2, (max(v) - min(v)) / 2)
    _, c, d, n, hu, hv = best
    return (c, d, n, hu, hv) if hu >= hv else (c, n, -d, hv, hu)


def build_village(night, trees, palms):
    """Boca Chica Village: every house OpenStreetMap has, low walls under hipped roofs, lamps along Memes Street,
    trailers by the park, the two rows of white-gabled town houses by the highway, and trees between."""
    rnd = random.Random(77)
    tones = [(0.60, 0.58, 0.53), (0.46, 0.45, 0.42), (0.66, 0.66, 0.64), (0.30, 0.31, 0.32), (0.52, 0.44, 0.36)]
    body, roof, win, trim, van = [bmesh.new() for _ in tones], bmesh.new(), bmesh.new(), bmesh.new(), bmesh.new()
    homes = []
    for w in MAP["ways"]:
        if w["kind"] != "building" or w["id"] in BIG or len(w["pts"]) < 4:
            continue
        c, d, n, hu, hv = _obb(w["pts"])
        if c.y < 440 or not (-50 < c.x < 1000):
            continue
        if w["type"] == "static_caravan" or hu < 4.5 and hv < 2.4:
            obox(van, c + Vector((0, 0, 1.5)), d, (2 * hu, 2 * hv, 2.2))
            continue
        home = w["type"] in ("house", "yes") and hu < 20 and not w["h"]
        if not home:
            h = w["h"] or 6.0
            walls(body[2], w["pts"], 0, h)
            lid(body[2], w["pts"], h)
            continue
        homes.append((c, d, n, hu, hv))
        h, b, eave = 3.1, body[rnd.randrange(len(tones))], 0.6
        obox(b, c + Vector((0, 0, h / 2)), d, (2 * hu, 2 * hv, h))
        e = [c + d * (hu + eave) * s + n * (hv + eave) * t + Vector((0, 0, h)) for s, t in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        ridge = max(0.8, hu - hv * (0.85 if rnd.random() < 0.6 else 0.05))
        a0, a1 = c - d * ridge + Vector((0, 0, h + 0.42 * hv)), c + d * ridge + Vector((0, 0, h + 0.42 * hv))
        for f in ((e[0], e[1], a1, a0), (e[2], e[3], a0, a1), (e[1], e[2], a1), (e[3], e[0], a0), (e[3], e[2], e[1], e[0])):
            roof.faces.new([roof.verts.new(v) for v in f])
        for s in (-1, 1):
            for k in range(max(1, int(hu / 2.6))):
                p = c + d * ((k + 0.5) / max(1, int(hu / 2.6)) * 2 - 1) * hu * 0.85 + n * s * (hv + 0.03) + Vector((0, 0, 1.75))
                if rnd.random() < 0.75:
                    obox(win if rnd.random() < 0.55 else trim, p, d, (1.5, 0.06, 1.2))
    _townhouses(body[2], roof, win, trim)
    for i, (b, c) in enumerate(zip(body, tones)):
        ss.new_obj(f"Homes{i}", b, plain(f"Home{i}", c, 0.8), False)
    ss.new_obj("HomeRoofs", roof, mat_road("Shingle", (0.085, 0.080, 0.078)), False)
    ss.new_obj("HomeWindows", win, plain("WindowLit", (1.0, 0.78, 0.48), 0.2, 0.0, 3.2) if night else plain("CarGlass", (0.01, 0.01, 0.012), 0.05), False)
    ss.new_obj("HomeTrim", trim, plain("CarGlass", (0.01, 0.01, 0.012), 0.05), False)
    ss.new_obj("Trailers", van, plain("TrailerSilver", (0.62, 0.63, 0.64), 0.3, 0.6), False)
    for i, wid in enumerate((342343923, 20763619, 460952425, 1247896681, 1180994092, 20763618, 1230331495)):
        w = WAYS.get(wid)
        if w and w["pts"][0][1] > 380:
            ribbon("Street", w["pts"], 7.0, 0.03 + 0.006 * i, mat_road("Street", (0.13, 0.125, 0.12)), 4.0)
    for wid in (460952426, 460955672, 460952430, 1309488126):
        ribbon("Boulevard", WAYS[wid]["pts"], 7.0, 0.035, mat_road(), 4.0)
    for c, d, n, hu, hv in homes:
        for _ in range(3):
            p = c + d * rnd.uniform(-1.5, 1.5) * hu + n * rnd.choice((-1, 1)) * (hv + rnd.uniform(3, 7))
            if all(abs((p - q[0]).dot(q[1])) > q[3] + 1.5 or abs((p - q[0]).dot(q[2])) > q[4] + 1.5 for q in homes):
                if rnd.random() < 0.7:
                    link(rnd.choice(trees), "YardTree", p, rnd.uniform(0, 6.28), rnd.uniform(0.6, 1.15))
                else:
                    link(rnd.choice(palms), "YardPalm", p, rnd.uniform(0, 6.28), rnd.uniform(0.7, 1.1))
    if night:
        for i, (c, d, n, hu, hv) in enumerate(homes):                          # porch and garden lights at most homes
            if i % 3:
                q = c + n * (1 if i % 2 else -1) * (hv + 2.2) + d * rnd.uniform(-0.5, 0.5) * hu
                lamp("POINT", q + Vector((0, 0, 2.7)), rnd.uniform(250, 700), (1.0, 0.76, 0.42), size=0.15)
        for wid, k in ((1343347732, 7), (1387372823, 5)):                      # and along the town houses' fronts
            c, d, n, hu, hv = _obb(WAYS[wid]["pts"])
            n = -n if n.x > 0 else n
            for i in range(k):
                lamp("SPOT", c + d * ((i + 0.5) * 2 / k - 1) * hu + n * (hv + 5) + Vector((0, 0, 0.6)), 380.0, (0.85, 0.92, 1.0),
                     c + d * ((i + 0.5) * 2 / k - 1) * hu + Vector((0, 0, 5)), 0.2, 110)
        for wid in (342343923, 20763619, 1247896681):
            path = Path2(WAYS[wid]["pts"], 3.0)
            for i in range(int(path.length / 48)):
                p, _h = path.at(20 + i * 48, 4.5)
                lamp("SPOT", p + Vector((0, 0, 6.5)), 5000.0, (1.0, 0.70, 0.36), p, 0.2, 140)
    return homes


def _townhouses(body, roof, win, trim):
    """The two rows of white-gabled town houses between Esperson Street and the highway, gables to the village."""
    for wid, k in ((1343347732, 7), (1387372823, 5)):
        c, d, n, hu, hv = _obb(WAYS[wid]["pts"])
        if n.x > 0:                                                            # n faces the village, to the north-west
            n = -n
        hv = min(hv, 8.0)
        w = 2 * hu / k
        for i in range(k):
            o = c + d * ((i + 0.5) * w - hu)
            obox(body, o + Vector((0, 0, 2.9)), d, (w * 0.98, 2 * hv, 5.8))
            g = [(-0.5, 5.6), (0.5, 5.6), (0.0, 8.3)]
            f = lambda u, z, v: o + d * u * w + n * v + Vector((0, 0, z))        # noqa: E731,B023
            quad(roof, f(-0.52, 5.5, hv + 1.4), f(0.0, 8.5, hv + 1.4), f(0.0, 8.5, -hv), f(-0.52, 5.5, -hv))
            quad(roof, f(0.0, 8.5, hv + 1.4), f(0.52, 5.5, hv + 1.4), f(0.52, 5.5, -hv), f(0.0, 8.5, -hv))
            for v in (hv, -hv):
                body.faces.new([body.verts.new(f(u, z, v * 0.98)) for u, z in g])
            for a, b in (((-0.5, 0.0), (-0.5, 5.6)), ((-0.5, 5.6), (0.0, 8.35)), ((0.0, 8.35), (0.5, 5.6)), ((0.5, 5.6), (0.5, 0.0))):
                ss.beam(body, f(a[0], a[1], hv + 1.35), f(b[0], b[1], hv + 1.35), 0.32)                   # the white frame
            obox(trim, f(0.0, 4.5, hv + 0.05), d, (w * 0.55, 0.1, 2.0))
            obox(win if i % 3 == 0 else trim, f(0.22, 1.4, hv + 0.05), d, (w * 0.3, 0.1, 2.2))


def sign(body, size, at, facing, mat, parent=None, tilt=0.0):
    """Painted lettering on an upright face whose outward direction is `facing` (radians from +x), leaned back `tilt`."""
    cu = bpy.data.curves.new("Sign", "FONT")
    cu.body, cu.size, cu.align_x, cu.align_y, cu.extrude = body, size, "CENTER", "CENTER", 0.004
    cu.materials.append(mat)
    o = bpy.data.objects.new("Sign", cu)
    o.location, o.rotation_euler, o.parent = at, (math.pi / 2 - tilt, 0, facing + math.pi / 2), parent
    bpy.context.collection.objects.link(o)
    return o


def hose(bm, pts, r=0.03, n=10):
    """A slack hose through three points."""
    a, b, c = (Vector(p) for p in pts)
    row = [a * (1 - t) ** 2 + b * 2 * t * (1 - t) + c * t * t for t in (i / n for i in range(n + 1))]
    for p, q in zip(row, row[1:]):
        site.tube(bm, p, q, r, 6)


# --- Transporters -----------------------------------------------------------------------------------------------------------------------------
class Transporter:
    """Self-propelled modular transporters (SPMTs, by Scheuerle) under a vehicle's stand: two trains, each one 2.43 m
    module wide and 16 axle lines long, with a silver power pack hung on the back and black ballast blocks on the deck.
    Local +x is ahead. Read off SpaceX's own pictures and scaled from the 9 m hulls and the 2.43 m modules: the trains
    from "Critical Path" 1047 s (front), 1066 s (rear), 1079 s (wheels) and 1220 s (whole ship transporter), the layout
    from above from the May 2026 photo over Ship 39 and the Dec 2026 booster video on X (27 s)."""

    LINES, PITCH, TRACK = 16, 1.4, 4.25                       # axle lines, metres between them, each train's centre
    AHEAD = {"booster": 8.0, "ship": 11.2}                    # the booster stands near the front, the ship in the middle

    def __init__(self, kind):
        self.kind, self.night = kind, bool(bpy.context.scene.get("night"))
        self.root = site.empty(kind + "Transporter", (0, 0, 0))
        self.x1 = self.AHEAD[kind]
        self.x0 = self.x1 - self.LINES * self.PITCH
        self.wheels = []
        axle = self._axle()
        self.bm = {k: bmesh.new() for k in ("frame", "deck", "column", "gear", "dark", "steel", "amber", "white", "orange",
                                            "pack", "panel", "ballast", "bolt")}
        for s in (-1, 1):
            self._train(s, axle)
            self._pack(s)
        mats = {"frame": plain("SpmtFrame", (0.050, 0.053, 0.058), 0.5), "deck": plain("SpmtDeck", (0.27, 0.29, 0.31), 0.7),
                "column": site.paint("SpmtColumn", (0.20, 0.25, 0.30), 0.35, 0.35), "gear": plain("SpmtGear", (0.30, 0.30, 0.27), 0.6),
                "dark": plain("TrimBlack", (0.018, 0.018, 0.02), 0.6), "steel": site.paint("TrimSteel", (0.42, 0.43, 0.44), 0.35, 0.7),
                "amber": plain("AmberLamp", (1.0, 0.42, 0.04), 0.4, 0.0, 14.0),
                "white": plain("DeckLight", (0.92, 0.97, 1.0), 0.4, 0.0, 22.0 if self.night else 1.5),
                "orange": plain("BeaconOrange", (0.85, 0.17, 0.02), 0.5, 0.0, 0.4), "pack": plain("PackSilver", (0.52, 0.53, 0.53), 0.45),
                "panel": plain("PackPanel", (0.40, 0.41, 0.41), 0.5), "ballast": plain("Ballast", (0.018, 0.019, 0.021), 0.32),
                "bolt": plain("DeckEdge", (0.26, 0.20, 0.12), 0.7)}
        for k, bm in self.bm.items():
            ss.new_obj("Spmt_" + k, bm, mats[k], False).parent = self.root
        for o in self._booster_stand() if kind == "booster" else self._ship_stand():
            o.parent = self.root

    def _train(self, s, axle):
        b, y, x0, x1 = self.bm, s * self.TRACK, self.x0, self.x1
        mid, L = (x0 + x1) / 2, x1 - x0
        ss.box(b["frame"], (mid, y, 1.27), (L, 2.36, 0.42))
        ss.box(b["deck"], (mid, y, 1.49), (L, 2.43, 0.05))
        for i in range(self.LINES):
            x = x0 + (i + 0.5) * self.PITCH
            w = link(axle, "Axle", (x, y, WHEEL_R), parent=self.root)
            self.wheels.append(w)
            for e in (-0.62, 0.62):                                 # each pendulum axle: a steel-blue slewing column,
                t = 1 if e > 0 else -1                              # a triangular arm either side, and its lift ram
                site.tube(b["column"], (x + 0.12, y + e, 1.08), (x + 0.12, y + e, 0.80), 0.15, 16)
                site.tube(b["steel"], (x + 0.12, y + e, 0.82), (x + 0.04, y + e, 0.60), 0.09, 12)
                for q in (-0.13, 0.13):
                    f = b["column"].faces.new([b["column"].verts.new(v) for v in (
                        (x - 0.52, y + e + q, 1.06), (x - 0.12, y + e + q, 1.06), (x + 0.06, y + e + q, WHEEL_R - 0.03), (x - 0.10, y + e + q, WHEEL_R - 0.05))])
                    assert f
                site.tube(b["gear"], (x - 0.36, y + e, 0.98), (x - 0.08, y + e, 0.62), 0.05, 8)
                ss.box(b["gear"], (x - 0.32, y + e + t * 0.44, 0.90), (0.26, 0.06, 0.32))          # guard plates
                site.tube(b["gear"], (x + 0.28, y + e + t * 0.30, 0.45), (x + 0.28, y + e + t * 0.46, 0.45), 0.09, 12)
                hose(b["dark"], ((x + 0.2, y + e + t * 0.2, 1.0), (x + 0.34, y + e + t * 0.4, 0.72), (x + 0.22, y + e + t * 0.3, 0.50)), 0.02, 6)
        for e in (-1, 1):
            side = y + e * 1.185
            for i in range(self.LINES):
                x = x0 + (i + 0.5) * self.PITCH
                ss.box(b["frame"], (x + 0.7, side + e * 0.02, 1.27), (0.07, 0.05, 0.42))            # frame joints
                ss.box(b["white"], (x + 0.15, side, 1.045), (0.55, 0.05, 0.025))                    # the light strip under it
                if i % 2 == 0:
                    ss.box(b["amber"], (x - 0.45, side + e * 0.03, 1.08), (0.12, 0.05, 0.06))
                    site.tube(b["steel"], (x + 0.5, side - e * 0.12, 1.50), (x + 0.5, side - e * 0.12, 1.56), 0.06, 8)   # lashing rings
            for i in range(0, self.LINES, 2):
                x = x0 + (i + 1.5) * self.PITCH                                                     # between two frame joints
                name = sign("SCHEUERLE", 0.155, (x - e * 0.10, side + e * 0.012, 1.28), e * math.pi / 2, plain("PaintGrey", (0.42, 0.43, 0.44), 0.5), self.root)
                name.name = "Maker"
                site.tube(b["steel"], (x + e * 0.55, side, 1.28), (x + e * 0.55, side + e * 0.012, 1.28), 0.09, 16)
            if self.night:
                for f in (0.15, 0.38, 0.62, 0.85):                                                 # what the strips throw on the road
                    o = lamp("AREA", (x0 + L * f, side + e * 0.12, 1.0), 260.0, (0.92, 0.97, 1.0), (x0 + L * f, side + e * 0.7, 0), 1.0)
                    o.data.shape, o.data.size, o.data.size_y, o.parent = "RECTANGLE", 4.5, 0.08, self.root
        # The front end: a bolted coupling beam along the top edge, the maker's badge, reflectors, hoses, and a beacon pole.
        ss.box(b["bolt"], (x1 + 0.07, y, 1.44), (0.14, 2.43, 0.15))
        for k in range(8):
            site.tube(b["steel"], (x1 + 0.12, y - 1.05 + 0.3 * k, 1.44), (x1 + 0.18, y - 1.05 + 0.3 * k, 1.44), 0.045, 8)
        ss.box(b["frame"], (x1 + 0.04, y, 1.14), (0.08, 1.5, 0.45))
        site.tube(b["steel"], (x1 + 0.08, y, 1.16), (x1 + 0.10, y, 1.16), 0.15, 20)
        for e in (-1, 1):
            ss.box(b["steel"], (x1 + 0.09, y + e * 0.62, 1.25), (0.02, 0.16, 0.10))
            ss.box(b["amber"], (x1 + 0.15, y + e * 1.12, 1.27), (0.05, 0.12, 0.07))
            for k in range(3):
                hose(b["dark"], ((x1 + 0.05, y + e * (0.80 + 0.1 * k), 1.30), (x1 + 0.34, y + e * (0.9 + 0.1 * k), 0.92), (x1 + 0.02, y + e * (0.75 + 0.1 * k), 0.78)), 0.025)
        site.tube(b["orange"], (x1 - 0.2, y + s * 1.05, 1.5), (x1 - 0.2, y + s * 1.05, 2.85), 0.045, 10)
        for z in (2.45, 2.65):
            site.tube(b["steel"], (x1 - 0.2, y + s * 1.05, z), (x1 - 0.2, y + s * 1.05, z + 0.08), 0.048, 10)
        # Ballast. Behind the booster four stacks, five blocks high; on the ship's trains one block at each end.
        stacks = [(x0 + 0.75 + 1.18 * k, 5) for k in range(4)] if self.kind == "booster" else [(x0 + 1.05, 2), (x1 - 1.35, 2)]
        for x, n in stacks:
            wide = 1.12 if self.kind == "booster" else 1.7
            for k in range(n):
                z = 1.52 + 0.65 * (k + 0.5)
                ss.box(b["ballast"], (x, y, z), (wide, 2.36, 0.62))
                for e in (-1, 1):
                    ss.box(b["dark"], (x, y + e * 1.185, z + 0.10), (0.30, 0.02, 0.16))             # lifting pockets
                    for q in (-0.4, 0.4):
                        ss.box(b["steel"], (x + q * wide, y + e * 1.19, z - 0.2), (0.05, 0.02, 0.05))
            for e in (-1, 1):
                ss.beam(b["dark"], (x + 0.2, y + e * 1.2, 1.5), (x + 0.2, y + e * 1.2, 1.52 + 0.65 * n), 0.05)   # chains
        if self.kind == "ship":
            hose(b["orange"], ((x0 + 1.7, y - 0.6, 2.6), (x0 + 3.2, y, 1.7), (x0 + 5.0, y + 0.5, 1.55)), 0.03, 12)

    def _pack(self, s):
        """The power pack hung on the back of a train: 5.6 m long, level with the deck, louvred at its tail."""
        b, y, L = self.bm, s * self.TRACK, 5.6
        x = self.x0 - 0.25 - L / 2
        ss.box(b["pack"], (x, y, 1.18), (L, 2.40, 1.25))
        ss.box(b["frame"], (x, y, 0.50), (L + 0.2, 2.2, 0.14))
        ss.box(b["frame"], (self.x0 - 0.12, y, 1.2), (0.3, 1.6, 0.4))
        for e in (-1, 1):
            for k in range(5):                                                                     # doors down each side
                ss.box(b["panel"], (x - L / 2 + 0.62 + 1.09 * k, y + e * 1.205, 1.18), (1.0, 0.02, 1.05))
                ss.box(b["dark"], (x - L / 2 + 1.0 + 1.09 * k, y + e * 1.22, 1.18), (0.05, 0.02, 0.16))
            for k in (0, 2, 4):
                ss.box(b["amber"], (x - L / 2 + 0.3 + 1.1 * k, y + e * 1.225, 0.72), (0.12, 0.03, 0.06))
            ss.box(b["amber"], (x - L / 2 - 0.02, y + e * 1.08, 1.68), (0.04, 0.12, 0.08))
        ss.box(b["dark"], (x - L / 2 - 0.005, y, 1.18), (0.02, 1.7, 0.95))
        for k in range(12):
            ss.box(b["pack"], (x - L / 2 - 0.03, y, 0.76 + 0.077 * k), (0.05, 1.7, 0.035))
        for u in range(6):                                                                         # vents and hatches on the lid
            for v in (-0.7, 0.0, 0.7):
                ss.box(b["panel"], (x - 2.2 + 0.85 * u, y + v, 1.812), (0.62, 0.5, 0.02))
        for u in (-1.8, -1.6, -1.4, 1.2, 1.4, 1.6):
            ss.box(b["dark"], (x + u, y + 0.35, 1.826), (0.07, 0.9, 0.01))
        ss.box(b["pack"], (x - 1.9, y - s * 0.6, 2.06), (0.34, 0.72, 0.46))                          # the display box
        ss.box(b["dark"], (x - 2.08, y - s * 0.6, 2.08), (0.02, 0.58, 0.32))
        ss.box(b["orange"], (x - 1.7, y + s * 0.5, 1.88), (0.35, 0.55, 0.14))
        site.tube(b["dark"], (x + 0.9, y - s * 0.8, 1.8), (x + 0.9, y - s * 0.8, 2.15), 0.09, 12)
        for e in (-0.5, 0.5):
            hose(b["dark"], ((self.x0 - 0.3, y + e, 1.82), (self.x0 + 0.1, y + e, 2.1), (self.x0 + 0.5, y + e, 1.52)), 0.04)

    @staticmethod
    def _axle():
        """One axle line: four broad tyres with deep zigzag treads on grey hubs."""
        bm, r = bmesh.new(), WHEEL_R
        for e in (-0.62, 0.62):
            for d in (-0.235, 0.235):
                n = len(bm.faces)
                tmp = bmesh.new()
                ss.lathe(tmp, [(0.25, -0.15), (r - 0.09, -0.18), (r - 0.035, -0.165), (r - 0.025, 0.0), (r - 0.035, 0.165), (r - 0.09, 0.18), (0.25, 0.15)], segs=36)
                for k in range(18):                                                               # the zigzag lugs
                    a = 2 * math.pi * k / 18
                    zig = [(-0.175, 0.0), (-0.085, 0.075), (0.0, 0.0), (0.085, 0.075), (0.175, 0.0)]
                    for (u0, a0), (u1, a1) in zip(zig, zig[1:]):
                        v = [(math.cos(a + aa) * rr, math.sin(a + aa) * rr, u) for u, aa, rr in (
                            (u0, a0 - 0.10, r), (u1, a1 - 0.10, r), (u1, a1 + 0.10, r), (u0, a0 + 0.10, r),
                            (u0, a0 - 0.13, r - 0.04), (u1, a1 - 0.13, r - 0.04), (u1, a1 + 0.13, r - 0.04), (u0, a0 + 0.13, r - 0.04))]
                        w = [tmp.verts.new(q) for q in v]
                        for f in ((0, 1, 2, 3), (4, 5, 1, 0), (3, 2, 6, 7), (0, 3, 7, 4), (1, 5, 6, 2)):
                            tmp.faces.new([w[q] for q in f])
                bmesh.ops.transform(tmp, matrix=Matrix.Translation((0, e + d, 0)) @ Matrix.Rotation(math.pi / 2, 4, "X"), verts=tmp.verts[:])
                me = bpy.data.meshes.new("tmp")
                tmp.to_mesh(me)
                tmp.free()
                bm.from_mesh(me)
                bpy.data.meshes.remove(me)
                n = len(bm.faces)
                t = 1 if d > 0 else -1
                site.tube(bm, (0, e + d - 0.12, 0), (0, e + d + 0.12, 0), 0.255, 24)
                site.tube(bm, (0, e + d + t * 0.12, 0), (0, e + d + t * 0.15, 0), 0.11, 16)
                for k in range(10):
                    a = 2 * math.pi * k / 10
                    site.tube(bm, (0.18 * math.cos(a), e + d + t * 0.12, 0.18 * math.sin(a)), (0.18 * math.cos(a), e + d + t * 0.15, 0.18 * math.sin(a)), 0.02, 6)
                bm.faces.ensure_lookup_table()
                for f in bm.faces[n:]:
                    f.material_index = 1
            n = len(bm.faces)
            site.tube(bm, (0, e - 0.1, 0), (0, e + 0.1, 0), 0.10, 12)
            bm.faces.ensure_lookup_table()
            for f in bm.faces[n:]:
                f.material_index = 1
        ob = ss.new_obj("Axle", bm, plain("Tyre", (0.028, 0.027, 0.026), 0.92), False)
        ob.data.materials.append(site.paint("Hub", (0.24, 0.25, 0.26), 0.45, 0.4))
        return mesh_of(ob)

    @staticmethod
    def _leg(bm, x, y, z1, r=0.29):
        """A round steel leg hanging from a stand, a flange at its head and a pad just off the road."""
        site.tube(bm, (x, y, 0.36), (x, y, z1), r, 24)
        site.tube(bm, (x, y, 0.30), (x, y, 0.36), r + 0.12, 24)
        site.tube(bm, (x, y, z1 - 0.10), (x, y, z1), r + 0.16, 24)

    def _booster_stand(self):
        """The booster's stand: a black steel ring wall 12.2 m across and 3.5 m high on eight round legs, held off the
        decks by packing beams. Twenty numbered panels, each with a pale clamp plate and its black rod; tall slots with
        a ram inside between some of them; at the front the bare steel panel "11 -Z RINGWALL" with the ladder beside
        it; a silver railing in separate frames round the walkway on top ("Critical Path", 1047 s)."""
        r, z0, z1 = 6.1, 1.86, 5.38
        drum, rail, gear, pale, bare = (bmesh.new() for _ in range(5))
        white = plain("PaintWhite", (0.8, 0.8, 0.8), 0.5)
        ss.lathe(drum, [(4.75, z0), (r, z0), (r, z1), (6.32, z1), (6.32, z1 + 0.10), (4.75, z1 + 0.10), (4.75, z0)], segs=80)
        step = 2 * math.pi / 20
        for i in range(20):
            a = i * step                                                     # panel 11 faces ahead; numbers rise to the right as seen from the front
            num = (10 + i) % 20 + 1
            c, s, rot = math.cos(a), math.sin(a), Matrix.Rotation(a, 3, "Z")
            at = lambda rr, z, u=0.0: (c * rr - s * u, s * rr + c * u, z)     # noqa: E731,B023
            j = a + step / 2
            ss.box(drum, (math.cos(j) * (r + 0.02), math.sin(j) * (r + 0.02), (z0 + z1) / 2), (0.06, 0.05, z1 - z0), Matrix.Rotation(j, 3, "Z"))
            u = 0.0
            ss.box(gear, at(r + 0.03, z1 - 0.62, u), (0.07, 0.66, 0.84), rot)                      # the bolted clamp plate,
            ss.box(pale, at(r + 0.09, z1 - 0.52, u), (0.05, 0.42, 0.50), rot)                      # pale in the middle,
            site.tube(gear, at(r + 0.16, z1 - 0.55, u), at(r + 0.16, z1 - 1.08, u), 0.045, 8)      # and its rod
            for k in range(6):
                for e in (-0.28, 0.28):
                    ss.box(pale, at(r + 0.075, z1 - 0.28 - 0.14 * k, u + e), (0.03, 0.045, 0.045), rot)
            if i in (2, 5, 8, 12, 15, 18):                                                          # slots with a ram in them
                q = at(r + 0.012, (z0 + z1) / 2 - 0.05, 0.86)
                ss.box(gear, q, (0.05, 0.52, 2.2), rot)
                site.tube(pale, at(r + 0.08, z0 + 0.75, 0.86), at(r + 0.08, z1 - 0.85, 0.86), 0.07, 10)
            if i:
                sign(str(num), 0.26, at(r * 1.0 + 0.012, z0 + 0.62), a, white, self.root)
            # Inside: shoes that carry the booster's skirt, on ribs down the wall.
            ss.box(gear, at(4.50, 3.95), (0.5, 0.62, 0.56), rot)
            ss.box(pale, at(4.46, 4.26), (0.40, 0.50, 0.06), rot)
            ss.box(drum, at(4.64, 2.9), (0.22, 0.22, 1.7), rot)
            ss.box(gear, at(4.68, z1 - 0.3), (0.12, 0.34, 0.5), rot)
        ss.box(bare, (r + 0.03, 0, (z0 + z1) / 2 - 0.42), (0.06, 1.05, z1 - z0 - 0.86))
        ss.box(pale, (r + 0.09, 0.0, z0 + 1.15), (0.08, 0.46, 0.46))
        for t, h, z in (("11", 0.28, z0 + 0.72), ("-Z", 0.24, z0 + 0.42), ("RINGWALL", 0.15, z0 + 0.15)):
            sign(t, h, (r + 0.065, 0, z), 0.0, white, self.root)
        ss.lathe(drum, [(4.75, 2.0), (0.05, 2.0)], segs=48)
        for y in (-3.0, -1.5, 0.0, 1.5, 3.0):
            w = math.sqrt(4.6 ** 2 - y * y)
            ss.beam(gear, (-w, y, 2.08), (w, y, 2.08), 0.18)
            ss.beam(gear, (y, -w, 2.10), (y, w, 2.10), 0.14)
        ss.lathe(gear, [(4.75, z1 + 0.11), (6.3, z1 + 0.11)], segs=80)
        pt = lambda v, h: Vector((6.24 * math.cos(v), 6.24 * math.sin(v), z1 + 0.11 + h))         # noqa: E731
        lad = 1.12 / 6.1                                                                           # the ladder's bearing
        cuts = [lad + 0.075] + [lad + 0.075 + (2 * math.pi - 0.15) * k / 16 for k in range(1, 17)]
        for v0, v1 in zip(cuts, cuts[1:]):                                                         # railing frames, rounded corners
            a, b, q = v0 + 0.012, v1 - 0.012, 0.03
            n = 5
            loop = [pt(a, 0), pt(a, 1.0), pt(a + q, 1.18)] + [pt(a + (b - a) * k / n, 1.18) for k in range(1, n)] + [pt(b - q, 1.18), pt(b, 1.0), pt(b, 0)]
            for u, v in zip(loop, loop[1:]):
                site.tube(rail, u, v, 0.034, 8)
            for h in (0.62,):
                for k in range(n):
                    site.tube(rail, pt(a + (b - a) * k / n, h), pt(a + (b - a) * (k + 1) / n, h), 0.026, 6)
            site.tube(rail, pt((a + b) / 2, 0), pt((a + b) / 2, 1.18), 0.028, 8)
            for k in range(n):
                ss.beam(rail, pt(a + (b - a) * k / n, 0.07), pt(a + (b - a) * (k + 1) / n, 0.07), 0.11)
        la = lambda rr, u, z: (rr * math.cos(lad) - u * math.sin(lad), rr * math.sin(lad) + u * math.cos(lad), z)      # noqa: E731
        for u in (-0.36, 0.36):
            ss.beam(gear, la(r + 0.16, u, z0 + 0.35), la(r + 0.16, u, z1 + 1.2), 0.08)
        for k in range(17):
            ss.beam(gear, la(r + 0.16, -0.36, z0 + 0.5 + 0.24 * k), la(r + 0.16, 0.36, z0 + 0.5 + 0.24 * k), 0.06)
        for x in (-4.4, 4.4):                                                                      # eight legs, inside and outside
            for y in (-2.45, 2.45):                                                                # the trains
                self._leg(gear, x, y, z0)
        for x in (-2.0, 2.0):
            for y in (-5.85, 5.85):
                self._leg(gear, x, y, z0, 0.24)
        for s in (-1, 1):                                                                          # packing beams on the decks
            for x in (-4.0, -1.4, 1.4, 4.0):
                ss.box(gear, (x, s * self.TRACK, 1.69), (0.42, 2.3, 0.34))
        return [ss.new_obj("StandDrum", drum, plain("StandBlack", (0.0165, 0.017, 0.0185), 0.36), False),
                ss.new_obj("StandRail", rail, site.paint("RailSilver", (0.50, 0.51, 0.52), 0.35, 0.6), False),
                ss.new_obj("StandGear", gear, plain("StandGear", (0.028, 0.0285, 0.030), 0.45), False),
                ss.new_obj("StandPlates", pale, plain("StandCream", (0.42, 0.40, 0.34), 0.5), False),
                ss.new_obj("StandBare", bare, site.paint("BareSteel", (0.20, 0.205, 0.21), 0.4, 0.5), False)]

    def _ship_stand(self):
        """The ship's stand: a low twelve-sided platform, 12 m across its flat top and 13 m at its foot, 2 m deep, with
        eight folded wedges round it that taper down into legs, and rows of triangular braces where it bears on the
        decks. The front reads -Y STR1 ("Critical Path", 1220 s and 1251 s; from behind and above in the May 2026
        photos)."""
        z0, z1, r0, r1, n = 2.02, 4.02, 6.45, 6.05, 12
        body, wedge, legs, shoe, pad, red = (bmesh.new() for _ in range(6))
        ring = lambda r, z: [Vector((r / math.cos(math.pi / n) * math.cos(2 * math.pi * (i + 0.5) / n),       # noqa: E731
                                     r / math.cos(math.pi / n) * math.sin(2 * math.pi * (i + 0.5) / n), z)) for i in range(n)]
        F, A, C = ring(r0, z0), ring(r0 - 0.02, z0 + 0.22), ring(r1, z1)
        for i in range(n):
            j = (i + 1) % n
            quad(body, F[i], F[j], A[j], A[i])
            quad(body, A[i], A[j], C[j], C[i])
            ss.beam(body, F[i], C[i], 0.10)
            ss.beam(body, C[i], C[j], 0.10)
            ss.beam(body, F[i], F[j], 0.12)
        for i in range(48):                                                                        # the flat top, and its underside
            a, b = 2 * math.pi * i / 48, 2 * math.pi * (i + 1) / 48
            for z in (z1, z0):
                R = [(r1 if z == z1 else r0) * math.cos(0) / math.cos((v % (2 * math.pi / n)) - math.pi / n + 0.0) for v in (a + math.pi / n, b + math.pi / n)]
                quad(body, (4.72 * math.cos(a), 4.72 * math.sin(a), z), (R[0] * math.cos(a), R[0] * math.sin(a), z),
                     (R[1] * math.cos(b), R[1] * math.sin(b), z), (4.72 * math.cos(b), 4.72 * math.sin(b), z))
        ss.lathe(body, [(4.72, z0), (4.72, z1)], segs=64)
        for k in range(8):
            a = math.radians(22.5 + 45 * k)
            d, t = Vector((math.cos(a), math.sin(a), 0)), Vector((-math.sin(a), math.cos(a), 0))
            P = lambda rr, u, z: d * rr + t * u + Vector((0, 0, z))                                 # noqa: E731,B023
            zt, zb = z1 - 0.02, z0 - 0.15                                                           # a folded plate, wide above
            T = [P(6.0, -1.25, zt), P(6.85, -0.62, zt), P(6.85, 0.62, zt), P(6.0, 1.25, zt)]
            B = [P(6.35, -0.52, zb), P(6.92, -0.30, zb), P(6.92, 0.30, zb), P(6.35, 0.52, zb)]
            for q in range(3):
                quad(wedge, B[q], B[q + 1], T[q + 1], T[q])
            quad(wedge, *T)
            quad(wedge, *B)
            p = P(6.62, 0, 0)
            ss.box(legs, (p.x, p.y, (zb + 0.42) / 2), (0.52, 0.52, zb - 0.42), Matrix.Rotation(a, 3, "Z"))
            ss.box(legs, (p.x, p.y, 0.36), (0.8, 0.8, 0.12), Matrix.Rotation(a, 3, "Z"))
        for s in (-1, 1):
            for x in (-4.3, -1.5, 1.5, 4.3):                                                        # packing beams on the decks
                ss.box(legs, (x, s * self.TRACK, 1.77), (0.45, 2.35, 0.5))
            for f in (-1, 1):                                                                       # braces, fore and aft
                x = 5.05
                ss.box(body, (f * (x + 0.75), s * self.TRACK, z0 - 0.24), (2.4, 2.3, 0.10))
                for k in range(6):
                    y = s * self.TRACK - 0.95 + 0.38 * k
                    v = [(f * x, y, z0 - 0.2), (f * (x + 1.9), y, z0 - 0.2), (f * x, y, z0 + 1.05)]
                    for e in (-0.025, 0.025):
                        body.faces.new([body.verts.new((q[0], q[1] + e, q[2])) for q in v])
                    ss.beam(body, v[1], v[2], 0.06)
        for i in range(24):                                                                        # shoes under the ship's skirt
            a = 2 * math.pi * i / 24
            c, s_, rot = math.cos(a), math.sin(a), Matrix.Rotation(a, 3, "Z")
            ss.box(shoe, (c * 4.52, s_ * 4.52, z1 - 0.16), (0.5, 0.5, 0.40), rot)
            ss.box(pad, (c * 4.50, s_ * 4.50, z1 + 0.06), (0.40, 0.42, 0.06), rot)
            ss.box(shoe, (c * 4.64, s_ * 4.64, 2.9), (0.16, 0.16, 1.7), rot)
            if i % 2:
                site.tube(pad, (c * 5.5, s_ * 5.5, z1), (c * 5.5, s_ * 5.5, z1 + 0.06), 0.09, 10)   # deck sockets
        ss.lathe(body, [(4.72, 2.04), (0.05, 2.04)], segs=48)
        for y in (-3.0, -1.5, 0.0, 1.5, 3.0):
            w = math.sqrt(4.6 ** 2 - y * y)
            ss.beam(shoe, (-w, y, 2.12), (w, y, 2.12), 0.18)
            ss.beam(shoe, (y, -w, 2.14), (y, w, 2.14), 0.14)
        for e in (0.0, 0.42):                                                                      # a red ladder on the front ledge
            ss.beam(red, (6.75 + e, 3.3, 1.95), (6.45 + e, 5.3, 1.95), 0.07)
        for k in range(8):
            f = (k + 0.5) / 8
            ss.beam(red, (6.75 - 0.3 * f, 3.3 + 2.0 * f, 1.95), (7.17 - 0.3 * f, 3.3 + 2.0 * f, 1.95), 0.04)
        white = plain("PaintWhite", (0.8, 0.8, 0.8), 0.5)
        lean = math.atan2(r0 - r1, z1 - z0)
        for face, name in ((0.0, "-Y"), (math.pi, "+Y")):
            c = math.cos(face)
            for txt, h, z in (("STR1", 0.34, z0 + 0.42), (name, 0.24, z0 + 0.74)):
                rr = r0 - (r0 - r1) * (z - z0) / (z1 - z0) + 0.03
                sign(txt, h, (rr * c, 0, z), face, white, self.root, lean)
        gear = plain("StandGear", (0.028, 0.0285, 0.030), 0.45)
        return [ss.new_obj("ShipStand", body, plain("StandBlack", (0.0165, 0.017, 0.0185), 0.36), False),
                ss.new_obj("ShipStandWedge", wedge, plain("StandWedge", (0.040, 0.043, 0.050), 0.33), False),
                ss.new_obj("ShipStandLegs", legs, gear, False), ss.new_obj("ShipStandShoes", shoe, gear, False),
                ss.new_obj("ShipStandPads", pad, plain("StandCream", (0.42, 0.40, 0.34), 0.5), False),
                ss.new_obj("ShipStandLadder", red, plain("LadderRed", (0.45, 0.03, 0.02), 0.5), False)]

    def drive(self, path, s, side=0.0):
        """Put the transporter s metres along a path, its wheels rolled that far."""
        p, h = path.at(s, side)
        self.place(p, h, s)
        return p, h

    def place(self, p, h, rolled=0.0):
        self.root.location, self.root.rotation_euler = p, (0, 0, h)
        for w in self.wheels:
            w.rotation_euler = (0, rolled / WHEEL_R, 0)


def load(transporter, vehicle, z, yaw=0.0):
    """Stand a vehicle on its transporter."""
    vehicle.parent = transporter.root
    vehicle.location, vehicle.rotation_euler = (0, 0, z), (0, 0, yaw)


# --- The convoy --------------------------------------------------------------------------------------------------------------------------------
def person(hat=(0.02, 0.02, 0.02), vest=(0.06, 0.06, 0.07)):
    """A crew member about 1.8 m tall: the body, and two legs that swing. Returns (root, legs)."""
    root = site.empty("Crew", (0, 0, 0))
    b, s, h, y = (bmesh.new() for _ in range(4))
    ss.lathe(b, [(0.05, 0.86), (0.17, 0.9), (0.18, 1.1), (0.21, 1.36), (0.19, 1.47), (0.07, 1.53)], segs=14)
    bmesh.ops.transform(b, matrix=Matrix.Diagonal((0.72, 1.15, 1, 1)), verts=b.verts[:])
    for e in (-1, 1):
        site.tube(b, (0, e * 0.24, 1.43), (0.03, e * 0.29, 1.14), 0.055, 8)
        site.tube(b, (0.03, e * 0.29, 1.14), (0.14, e * 0.25, 0.92), 0.045, 8)
    bmesh.ops.create_uvsphere(s, u_segments=14, v_segments=10, radius=0.108, matrix=Matrix.Translation((0.01, 0, 1.64)))
    ss.lathe(h, [(0.17, 1.675), (0.135, 1.69), (0.125, 1.75), (0.08, 1.80), (0.01, 1.815)], segs=16)
    for z in (1.02, 1.28):
        ss.lathe(y, [(0.212, z), (0.215, z + 0.05)], segs=14)
    bmesh.ops.transform(y, matrix=Matrix.Diagonal((0.72, 1.15, 1, 1)), verts=y.verts[:])
    for bm, m in ((b, plain(f"Shirt{vest[0]:.2f}", vest, 0.9)), (s, plain("Skin", (0.35, 0.21, 0.14), 0.7)),
                  (h, plain(f"Hat{hat[0]:.2f}", hat, 0.4)), (y, plain("HiVis", (0.55, 0.85, 0.05), 0.6, 0.0, 0.25))):
        ss.new_obj("CrewPart", bm, m).parent = root
    legs = []
    for e in (-1, 1):
        l = bmesh.new()
        site.tube(l, (0, 0, 0), (0.02, 0, -0.45), 0.08, 8)
        site.tube(l, (0.02, 0, -0.45), (0, 0, -0.84), 0.062, 8)
        ss.box(l, (0.05, 0, -0.86), (0.27, 0.1, 0.09))
        o = ss.new_obj("CrewLeg", l, plain("Trousers", (0.03, 0.032, 0.038), 0.9))
        o.location, o.parent = (0, e * 0.10, 0.92), root
        legs.append(o)
    return root, legs


def walk(who, p, heading, dist):
    root, legs = who
    root.location, root.rotation_euler = p, (0, 0, heading)
    a = 0.42 * math.sin(dist * 2 * math.pi / 1.45)
    legs[0].rotation_euler, legs[1].rotation_euler = (0, a, 0), (0, -a, 0)


class Convoy:
    """The escort round a transporter: police cars and pickups ahead and behind with their lights going, light trucks,
    and crew walking alongside. Each member keeps its place along the road (ahead, side)."""

    def __init__(self, night, flood=3.0, ahead=((28, -2.4, "truck"), (30, 2.6, "truck"), (62, -2, "police"), (64, 3, "police")),
                 behind=((-34, -2.6, "truck"), (-34, 2.8, "truck"), (-52, 0.2, "truck"), (-74, -2, "police")),
                 crew=((15, -7.5), (14, 7.6), (3, 9.0), (-6, -9.0), (-13, 8.6), (20, 1.5)), floods=True):
        self.night, self.cars, self.flash = night, [], []
        kinds = {"truck": car_mesh("Pickup", (0.42, 0.42, 0.43), True), "dark": car_mesh("PickupDark", (0.05, 0.05, 0.055), True),
                 "police": car_mesh("Patrol", (0.05, 0.05, 0.06))}
        for i, (a, s, k) in enumerate(tuple(ahead) + tuple(behind)):
            o = link(kinds["dark"] if k == "truck" and i % 3 == 1 else kinds[k], "Escort")
            self.cars.append((o, a, s))
            if k == "police":
                bar = [bmesh.new(), bmesh.new()]
                for q, bm in enumerate(bar):
                    ss.box(bm, (-0.2, (q - 0.5) * 0.9, 1.6), (0.3, 0.8, 0.14))
                m = [plain(f"Bar{q}_{i}", c, 0.4, 0.0, 30.0) for q, c in enumerate(((1.0, 0.03, 0.05), (0.08, 0.12, 1.0)))]
                for bm, mm in zip(bar, m):
                    ss.new_obj("LightBar", bm, mm, False).parent = o
                li = lamp("POINT", (-0.2, 0, 2.3), 2600.0 if night else 30.0, size=0.2)
                li.parent = o
                self.flash.append((m, li, i))
            elif night:
                lamp("SPOT", (2.95, 0, 0.95), 700.0, (1.0, 0.95, 0.86), (14, 0, 0.1), 0.1, 70).parent = o
        self.crew = [(person((0.02,) * 3 if i % 3 else (0.6, 0.6, 0.58), (0.06, 0.06, 0.07) if i % 2 else (0.12, 0.13, 0.15)), a, s) for i, (a, s) in enumerate(crew)]
        self.lights = []
        if night and floods:                                                    # light trucks washing the vehicle
            for a, s, p in ((30, -8, 5.0e4), (30, 9, 7.0e4), (-32, 8, 5.0e4)):
                self.lights.append((lamp("SPOT", (0, 0, 0), p * flood, (0.80, 0.91, 1.0), size=0.5, cone=62), a, s))

    def move(self, path, s, t, side=0.0):
        for o, a, e in self.cars:
            p, h = path.at(s + a, side + e)
            o.location, o.rotation_euler = p + Vector((0, 0, 0.05)), (0, 0, h)
        for m, li, i in self.flash:
            on = int(t * 5.0 + i * 0.37) % 2
            for q in (0, 1):
                for nd in m[q].node_tree.nodes:
                    if nd.type == "BSDF_PRINCIPLED":
                        nd.inputs["Emission Strength"].default_value = (90.0 if self.night else 25.0) if q == on else 0.5
            li.data.color = ((1.0, 0.05, 0.22), (0.16, 0.14, 1.0))[on]
        for k, (who, a, e) in enumerate(self.crew):
            p, h = path.at(s + a, side + e)
            walk(who, p + Vector((0, 0, 0.05)), h, s + k * 0.3)
        for o, a, e in self.lights:
            p, _ = path.at(s + a, side + e)
            c, _ = path.at(s, side)
            o.location = p + Vector((0, 0, 3.2))
            o.rotation_euler = (c + Vector((0, 0, 26)) - o.location).to_track_quat("-Z", "Y").to_euler()


# --- The far lights ------------------------------------------------------------------------------------------------------------------------------
def build_far_lights(seed=3):
    """Port Isabel, South Padre Island and Brownsville: threads of lights along the night horizon."""
    rnd = random.Random(seed)
    mats = [plain(f"Far{i}", c, 0.5, 0.0, 12.0) for i, c in enumerate(((1.0, 0.72, 0.36), (0.72, 1.0, 0.85), (1.0, 0.95, 0.85)))]
    bms = [bmesh.new() for _ in mats]
    for az0, az1, n, dist in ((60, 100, 150, 9500), (20, 58, 90, 10500), (150, 215, 170, 13000), (105, 150, 60, 12500), (232, 262, 50, 15000)):
        for _ in range(n):
            a = math.radians(rnd.uniform(az0, az1))
            r = dist * rnd.uniform(0.95, 1.1)
            tall = 70 if az0 == 20 and rnd.random() < 0.3 else 14
            p = Vector((r * math.cos(a), r * math.sin(a), rnd.uniform(3, tall)))
            bmesh.ops.create_icosphere(bms[rnd.randrange(3)], subdivisions=1, radius=rnd.uniform(2.0, 4.6), matrix=Matrix.Translation(p))
    for bm, m in zip(bms, mats):
        ss.new_obj("FarTown", bm, m)


def build_site(night, village=True, plants=True, garden=True, east=False, bay_doors=(1.0, 1.0)):
    """The whole production site under a night or day sky."""
    bpy.context.scene["night"] = 1 if night else 0
    night_world() if night else day_world()
    build_ground(night, east)
    build_lawn()
    build_megabay("megabay1", night, 0.05, bay_doors[0])
    build_megabay("megabay2", night, 0.8, bay_doors[1])
    build_gigabay(night)
    build_starfactory(night)
    build_yard(night, garden)
    build_parking()
    trees, palms = build_plants(night) if plants else ([tree_mesh(1)], [palm_mesh(1)])
    if village:
        build_village(night, trees, palms)
    if night:
        build_far_lights()
        for i in range(14):
            p, _h = ROAD.at(ROAD.near(-40, -190) + i * 60, 9.5)
            lamp("SPOT", p + Vector((0, 0, 9.0)), 6000.0, (1.0, 0.86, 0.64), p, 0.3, 140)
