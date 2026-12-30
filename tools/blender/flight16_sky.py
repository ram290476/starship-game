"""Backgrounds for the Flight 16 film, by phase of flight (Ram's v2 notes, Dec 23, 2026).

  pad       Launch, booster landing and catch: the clear, deep blue mid-afternoon sky of the Flight 16 broadcast, with
            the sun where it really stood. The ship's catch the next day has the sun higher and small cumulus.
  high      Ascent, hot staging, boostback, re-entry (20-120 km): a near-black sky that darkens with altitude, the
            Earth below as a true-size curved cap, and a thin blue limb that glows on the sun's side and fades to
            dark on the far side, as the booster and ship cameras show it.
  orbit     Payload door (275 km): the same sky and Earth from orbit; the sun side of the limb and Earth lit, the
            far side dark.
  deploy    Starlink deploy (275 km): only the black of the sky behind Starship and the satellites, with no Earth or
            limb in frame, so the light from the satellites carries the shot (Ram's v2 note on the deploy).
  coast     The ground around the pad out to the horizon, seen from above as the ship comes in to land: flats and
            lagoons, the beach and surf line, the Gulf with a sun glint.

New shots pick these up through flight16_film.high_world (any altitude), flight16_pez.light_orbit/orbit_world
(orbit), flight16_film.pad_set/pad_ground (pad and coast) or by calling this module directly.

Every figure below is a film assumption, read off broadcast stills and public imagery, not a measurement:
  - limb glow width: the lowest ~8 km (bright) and ~25 km (blue band) of air, seen at the distance to the horizon;
  - zenith brightness falls with an ~7.5 km scale height (dark navy at 30 km, black by 70 km);
  - Starbase shoreline ~450 m east of Pad 2, Highway 4 ~420 m south of it (game layout, ASSUMED).

Preview the backgrounds alone (no vehicles):
  blender -b -P tools/blender/flight16_sky.py -- --preview /tmp/sky --res 640x360 --samples 16
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

try:                                  # importable without Blender so the tests can check the numbers
    import bmesh
    import bpy
    from mathutils import Vector
except ImportError:                   # pragma: no cover - outside Blender
    bmesh = bpy = Vector = None

RE = 6.371e6                          # Earth radius, m
SCALE_H = 7500.0                      # sky brightness scale height, m (film assumption)
LIMB_BRIGHT_M = 8000.0                # the bright, white-blue lowest air at the limb
LIMB_BAND_M = 25000.0                 # the deeper blue band above it
COAST_Z = 4.75                        # height of the wide coast sheet (flight16_film.pad_ground); its pattern is taken there
SHORE_X = 760.0                       # beach east of the pad, m, about 300 m past the road's turning circle (estimate)
ROAD_Y, ROAD_SLOPE = 142.0, -0.196     # Highway 4 west of the modelled stretch (flight16_highway): y at x = 0, and its slope
GULF_COAST_X = -80000.0               # Texas/Mexico coast seen behind the climb, m (ASSUMED: ~80 km uprange)
# The sun over Starbase (26.0 N, 97.2 W) at the real times, as (elevation, azimuth from east counter-clockwise):
PAD_SUN = (26.0, 227.0)               # launch and booster catch: Dec 21, 2026, 3:14 pm CST, in the south-west
SHIP_SUN = (37.0, 247.0)              # ship catch the next day, 1:45 pm CST, in the south-south-west
SHIP_CLOUDS = 0.36                    # share of the sky with small cumulus at the ship's catch; the launch was clear
CLOUD_BASE = 1100.0                   # m, flat base of those clouds (film assumption)


# --- Numbers (pure Python) ---------------------------------------------------------------------------------------------
def horizon_dip(alt_m: float) -> float:
    """How far below level the true horizon sits from alt_m, radians."""
    return math.acos(RE / (RE + max(alt_m, 1.0)))


def horizon_distance(alt_m: float) -> float:
    return math.sqrt((RE + alt_m) ** 2 - RE ** 2)


def limb_widths(alt_m: float) -> tuple[float, float]:
    """Angular height (radians) of the bright limb and of the blue band above the horizon."""
    d = horizon_distance(max(alt_m, 1000.0))
    return LIMB_BRIGHT_M / d, LIMB_BAND_M / d


def zenith_level(alt_m: float) -> float:
    """Relative sky brightness straight up: 1 at sea level, near black above ~60 km."""
    return math.exp(-max(alt_m, 0.0) / SCALE_H)


def sun_vector(el_deg: float, az_deg: float) -> tuple[float, float, float]:
    """Toward the sun, with the same angles as starship_scene.build_world (azimuth from +x, counter-clockwise)."""
    el, az = math.radians(el_deg), math.radians(az_deg)
    return (math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el))


def phase_for(alt_m: float) -> str:
    """Which background a vehicle at alt_m gets."""
    if alt_m < 15000.0:
        return "pad"
    return "high" if alt_m < 150000.0 else "orbit"


# --- Node helpers --------------------------------------------------------------------------------------------------------
class _G:
    """Small builder over a node tree, so the shader maths below reads as maths."""

    def __init__(self, nt):
        self.nt = nt

    def node(self, kind, **inputs):
        n = self.nt.nodes.new(kind)
        for k, v in inputs.items():
            self.put(n.inputs[k], v)
        return n

    def put(self, sock, v):
        if hasattr(v, "is_output") or hasattr(v, "links"):
            self.nt.links.new(v, sock)
        else:
            sock.default_value = v

    def math(self, op, a, b=0.0, clamp=False):
        n = self.nt.nodes.new("ShaderNodeMath")
        n.operation = op
        n.use_clamp = clamp
        self.put(n.inputs[0], a)
        self.put(n.inputs[1], b)
        return n.outputs[0]

    def vmath(self, op, a, b=None):
        n = self.nt.nodes.new("ShaderNodeVectorMath")
        n.operation = op
        self.put(n.inputs[0], a)
        if b is not None:
            self.put(n.inputs[1], b)
        out = n.outputs["Value"] if op in ("DOT_PRODUCT", "LENGTH", "DISTANCE") else n.outputs["Vector"]
        return out

    def smooth(self, v, a, b, c=0.0, d=1.0):
        n = self.nt.nodes.new("ShaderNodeMapRange")
        n.interpolation_type = "SMOOTHSTEP"
        for k, x in (("From Min", a), ("From Max", b), ("To Min", c), ("To Max", d)):
            n.inputs[k].default_value = x
        self.put(n.inputs["Value"], v)
        return n.outputs["Result"]

    def noise(self, vec, scale, detail=6.0, rough=0.55, dist=0.0):
        n = self.nt.nodes.new("ShaderNodeTexNoise")
        for k, x in (("Scale", scale), ("Detail", detail), ("Roughness", rough), ("Distortion", dist)):
            n.inputs[k].default_value = x
        self.put(n.inputs["Vector"], vec)
        return n.outputs["Fac"]

    def mix(self, f, a, b):
        n = self.nt.nodes.new("ShaderNodeMix")
        n.data_type = "RGBA"
        ins = {i.identifier: i for i in n.inputs}          # by identifier: socket order differs across versions
        self.put(ins["Factor_Float"], f)
        for k, x in (("A_Color", a), ("B_Color", b)):
            self.put(ins[k], (*x, 1.0) if isinstance(x, tuple) and len(x) == 3 else x)
        return next(o for o in n.outputs if o.identifier == "Result_Color")

    def mixf(self, f, a, b):
        return self.math("ADD", self.math("MULTIPLY", self.math("SUBTRACT", 1.0, f), a), self.math("MULTIPLY", f, b))

    def scale_rgb(self, col, k):
        n = self.nt.nodes.new("ShaderNodeMix")
        n.data_type = "RGBA"
        n.blend_type = "MULTIPLY"
        ins = {i.identifier: i for i in n.inputs}
        ins["Factor_Float"].default_value = 1.0
        self.put(ins["A_Color"], (*col, 1.0) if isinstance(col, tuple) else col)
        c = self.nt.nodes.new("ShaderNodeCombineColor")
        for i in range(3):
            self.put(c.inputs[i], k)
        self.nt.links.new(c.outputs[0], ins["B_Color"])
        return next(o for o in n.outputs if o.identifier == "Result_Color")

    def add_rgb(self, a, b):
        n = self.nt.nodes.new("ShaderNodeMix")
        n.data_type = "RGBA"
        n.blend_type = "ADD"
        ins = {i.identifier: i for i in n.inputs}
        ins["Factor_Float"].default_value = 1.0
        self.put(ins["A_Color"], a)
        self.put(ins["B_Color"], b)
        return next(o for o in n.outputs if o.identifier == "Result_Color")


# --- High altitude and orbit ---------------------------------------------------------------------------------------------
def _space_sky(alt_m, up, sun_from, glow=1.0):
    """World shader: black-to-navy sky over a limb that is bright toward the sun and dark away from it."""
    w = bpy.data.worlds.new("HighSky")
    bpy.context.scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    g = _G(nt)
    out, bg = g.node("ShaderNodeOutputWorld"), g.node("ShaderNodeBackground")
    d = g.node("ShaderNodeTexCoord").outputs["Generated"]          # view direction
    up, sun = Vector(up).normalized(), Vector(sun_from).normalized()
    s = g.vmath("DOT_PRODUCT", d, up)                               # sin(elevation)
    h = g.math("MAXIMUM", g.math("ADD", g.math("ARCSINE", s), horizon_dip(alt_m)), 0.0)   # angle above the limb
    wb, wh = limb_widths(alt_m)
    bright = g.math("EXPONENT", g.math("DIVIDE", h, -wb))
    band = g.math("EXPONENT", g.math("DIVIDE", h, -wh))
    # Sun side: the horizontal bearing toward the sun lights its half of the limb; the far half stays dark.
    sun_h = (sun - sun.dot(up) * up)
    sun_h = sun_h.normalized() if sun_h.length > 1e-4 else Vector((1, 0, 0))
    sc = nt.nodes.new("ShaderNodeVectorMath")
    sc.operation = "SCALE"
    g.put(sc.inputs[0], tuple(up))
    g.put(sc.inputs["Scale"], s)
    d_h = g.vmath("NORMALIZE", g.vmath("SUBTRACT", d, sc.outputs["Vector"]))
    c = g.vmath("DOT_PRODUCT", d_h, tuple(sun_h))
    f = g.math("POWER", g.math("MULTIPLY", g.math("ADD", c, 1.0), 0.5), 1.8)
    side = g.mixf(f, 0.22, 1.0)
    # Forward scatter: a soft glow around the sun's direction (the lamp itself draws no disc).
    cs = g.vmath("DOT_PRODUCT", d, tuple(sun))
    halo = g.math("EXPONENT", g.math("DIVIDE", g.math("SUBTRACT", cs, 1.0), 0.012))
    disc = g.smooth(cs, 0.99996, 0.99999)
    z = max(zenith_level(alt_m), 0.0)
    col = g.scale_rgb((0.45, 0.76, 1.0), g.math("MULTIPLY", bright, g.math("MULTIPLY", side, 1.7 * glow)))
    col = g.add_rgb(col, g.scale_rgb((0.035, 0.20, 1.0), g.math("MULTIPLY", band, g.math("MULTIPLY", side, 0.95 * glow))))
    sky_z = g.mixf(g.math("POWER", g.math("MAXIMUM", s, 0.0), 0.5), 1.0, 0.45)       # paler toward the horizon
    col = g.add_rgb(col, g.scale_rgb((0.16, 0.34, 0.95), g.math("MULTIPLY", sky_z, 0.9 * z)))
    col = g.add_rgb(col, g.scale_rgb((1.0, 0.97, 0.93), g.math("ADD", g.math("MULTIPLY", halo, 0.25 * glow),
                                                             g.math("MULTIPLY", disc, 400.0))))
    col = g.add_rgb(col, (0.0004, 0.0006, 0.0013, 1.0))
    g.put(bg.inputs["Color"], col)
    bg.inputs["Strength"].default_value = 1.0
    nt.links.new(bg.outputs[0], out.inputs[0])
    return w


def mat_earth_above(seed=0.0, alt_m=70000.0, coast_x=None):
    """The Earth seen from 20-300 km: deep ocean with a sun glint, cumulus fields inside weather systems, land,
    and blue aerial haze toward the limb. World-space metres in, so it holds from the stage-sep altitude to orbit."""
    m = bpy.data.materials.new("EarthAbove")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    g = _G(nt)
    out = g.node("ShaderNodeOutputMaterial")
    travel = g.node("ShaderNodeCombineXYZ")                           # metres flown, set by fly_over each frame
    travel.name = "Travel"
    pos = g.vmath("ADD", g.node("ShaderNodeNewGeometry").outputs["Position"], travel.outputs[0])
    off = g.vmath("ADD", pos, (seed * 1.7e6, seed * 1.1e6, 0.0))
    sc = nt.nodes.new("ShaderNodeVectorMath")
    sc.operation = "SCALE"
    g.put(sc.inputs[0], off)
    sc.inputs["Scale"].default_value = 1e-3
    km = sc.outputs["Vector"]                                        # kilometres
    # Land: continents at 1000 km scale, plus the near coast behind the climb when asked.
    land = g.smooth(g.noise(km, 0.0016, 10, 0.55), 0.615, 0.625)       # mostly ocean, as the flight path
    if coast_x is not None:
        sx = g.node("ShaderNodeSeparateXYZ", Vector=pos)
        wig = g.math("MULTIPLY", g.math("SUBTRACT", g.noise(km, 0.02, 6, 0.6), 0.5), 40000.0)
        near = g.smooth(g.math("ADD", sx.outputs["X"], wig), coast_x + 2000.0, coast_x - 2000.0)
        land = g.math("MAXIMUM", land, near)
    ground = g.mix(g.smooth(g.noise(km, 0.04, 8, 0.6), 0.4, 0.6), (0.17, 0.15, 0.10), (0.06, 0.09, 0.045))
    sea = g.mix(g.smooth(g.noise(km, 0.004, 4, 0.5), 0.35, 0.65), (0.012, 0.075, 0.27), (0.022, 0.115, 0.36))
    base = g.mix(land, sea, ground)
    # Clouds: weather systems (~300 km) raise and lower the cover of one cloud field that has detail from 40 km masses
    # down to a few hundred metres, so banks thin out into broken cumulus at their edges and open sea between them.
    systems = g.math("MULTIPLY", g.math("SUBTRACT", g.noise(km, 0.0035, 4, 0.55, 0.3), 0.5), 0.9)
    masses = g.noise(km, 0.028, 12, 0.62, 0.25)
    puffs = g.noise(km, 0.17, 8, 0.6, 0.1)
    field = g.math("ADD", g.mixf(0.35, masses, puffs), systems)
    cloud = g.math("MULTIPLY", g.smooth(field, 0.52, 0.70), 0.95)
    base = g.mix(cloud, base, (0.82, 0.84, 0.87))
    # Aerial haze toward the limb, lit by the sun like the ground under it (so the night side stays dark).
    # The haze grows with the length of the sight line through the air, measured against the distance to the horizon.
    ray = g.node("ShaderNodeLightPath").outputs["Ray Length"]
    ratio = g.math("DIVIDE", ray, horizon_distance(alt_m))
    haze = g.math("POWER", g.smooth(ratio, 0.15, 1.02, 0.0, 1.0), 1.6)
    haze = g.math("MULTIPLY", haze, 0.85)
    base = g.mix(haze, base, (0.17, 0.44, 0.98))
    b = g.node("ShaderNodeBsdfPrincipled")
    g.put(b.inputs["Base Color"], base)
    water = g.math("MULTIPLY", g.math("SUBTRACT", 1.0, land), g.math("SUBTRACT", 1.0, cloud))
    g.put(b.inputs["Roughness"], g.mixf(water, 1.0, 0.22))                 # the ocean throws a broad sun glint
    spec = b.inputs.get("Specular IOR Level") or b.inputs.get("Specular")
    g.put(spec, g.mixf(water, 0.0, 0.6))
    nt.links.new(b.outputs[0], out.inputs[0])
    return m


def _earth_cap(down, alt_m, mat):
    """The part of the Earth in view from alt_m, as a true-size spherical cap, finer near the vehicle."""
    down = Vector(down).normalized()
    dip = horizon_dip(alt_m)
    q = (-down).to_track_quat("Z", "Y").to_matrix()
    bm = bmesh.new()
    rings, segs, amax = 120, 256, dip * 1.15
    prev = None
    for i in range(rings + 1):
        a = amax * (max(i, 0.3) / rings) ** 1.6                            # dense under the vehicle, sparse at the limb
        ring = [bm.verts.new(q @ Vector((math.sin(a) * math.cos(t), math.sin(a) * math.sin(t), math.cos(a))) * RE)
                for t in (2 * math.pi * k / segs for k in range(segs))]
        if prev:
            for k in range(segs):
                bm.faces.new((prev[k], ring[k], ring[(k + 1) % segs], prev[(k + 1) % segs]))
        prev = ring
    me = bpy.data.meshes.new("Earth")
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    ob = bpy.data.objects.new("Earth", me)
    bpy.context.collection.objects.link(ob)
    ob.data.materials.append(mat)
    ob.location = down * (RE + alt_m)
    return ob


def altitude_world(alt_m, sun_from, down=(0.0, 0.0, -1.0), seed=0.0, sun=6.0, glow=1.0, coast_x=None):
    """Sky, Earth and sun for a vehicle alt_m above the ground, from 20 km to orbit. Returns the sun lamp."""
    down = Vector(down).normalized()
    _space_sky(alt_m, -down, sun_from, glow)
    _earth_cap(down, alt_m, mat_earth_above(seed, alt_m, coast_x))
    return sun_lamp(sun_from, sun)


def fly_over(x_m, y_m=0.0):
    """Slide the land, sea and clouds back under a vehicle that has flown x_m east and y_m north."""
    for m in bpy.data.materials:
        if m.name.startswith("EarthAbove"):
            n = m.node_tree.nodes["Travel"]
            n.inputs["X"].default_value, n.inputs["Y"].default_value = x_m, y_m


def sun_lamp(sun_from, sun=6.0):
    """The one sun lamp, pointed so that sun_from is the direction toward the sun."""
    so = bpy.data.objects.get("Sun")
    if not so:
        so = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
        bpy.context.collection.objects.link(so)
    so.data.energy, so.data.angle, so.data.color = sun, math.radians(0.53), (1.0, 0.96, 0.90)
    so.rotation_euler = Vector(sun_from).normalized().to_track_quat("Z", "Y").to_euler()
    return so


# Afternoon sky over Starbase, scene-linear, matched to the Flight 16 broadcast through the film's AgX view.
SKY_HIGH, SKY_LOW, SKY_HAZE = (0.040, 0.155, 0.46), (0.15, 0.37, 0.72), (0.38, 0.57, 0.80)

BLACK_SKY = (0.0, 0.0, 0.0)           # the deploy's background: the black of the sky, no stars at this exposure


def black_sky_world(sun_from, sun=6.0):
    """The deploy background: a black sky with no Earth, limb or stars, and the sun as the only light from outside.
    Starship and the satellites are what light up against it (Ram's v2 note). Returns the sun lamp."""
    w = bpy.data.worlds.new("BlackSky")
    bpy.context.scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    out, bg = nt.nodes.new("ShaderNodeOutputWorld"), nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (*BLACK_SKY, 1.0)
    bg.inputs["Strength"].default_value = 1.0
    nt.links.new(bg.outputs[0], out.inputs[0])
    for name in ("Earth", "EarthCap"):                        # nothing of the Earth left in a reused scene
        ob = bpy.data.objects.get(name)
        if ob:
            bpy.data.objects.remove(ob, do_unlink=True)
    return sun_lamp(sun_from, sun)


# --- The pad and the coast -----------------------------------------------------------------------------------------------
def pad_world(sun_el=PAD_SUN[0], sun_az=PAD_SUN[1], clouds=False):
    """The afternoon sky over the pad, after the Flight 16 broadcast: deep blue overhead, paler to a thin milky haze
    at the horizon, brighter toward the sun. clouds: False for the clear launch sky, or the share of the sky (0 to 1)
    carrying small white cumulus, as at the ship's catch. The clouds are drawn on a plane in the sky shader, so they
    shrink and crowd toward the horizon as real ones do and cost nothing to render."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import starship_scene as ss
    sun = ss.build_world(sun_el, sun_az, 1.0, clouds=False)          # the sun lamp; the sky itself is drawn below
    sun.data.energy, sun.data.color = 5.0, (1.0, 0.95, 0.87)
    w = bpy.context.scene.world
    nt = w.node_tree
    nt.nodes.clear()
    g = _G(nt)
    out, bg = g.node("ShaderNodeOutputWorld"), g.node("ShaderNodeBackground")
    d = g.node("ShaderNodeTexCoord").outputs["Generated"]
    xyz = g.node("ShaderNodeSeparateXYZ", Vector=d)
    up = g.math("MAXIMUM", xyz.outputs["Z"], 0.0)
    sv = sun_vector(sun_el, sun_az)
    cs = g.vmath("DOT_PRODUCT", d, sv)
    # Blue that deepens with height, then the haze layer near the horizon.
    col = g.mix(g.math("POWER", up, 0.55), SKY_LOW, SKY_HIGH)
    col = g.mix(g.math("EXPONENT", g.math("DIVIDE", up, -0.075)), col, SKY_HAZE)
    # Paler and brighter toward the sun, darkest about 90 degrees from it.
    aur = g.math("EXPONENT", g.math("DIVIDE", g.math("SUBTRACT", cs, 1.0), 0.16))
    col = g.add_rgb(col, g.scale_rgb((0.55, 0.66, 0.78), g.math("MULTIPLY", aur, 0.9)))
    halo = g.math("EXPONENT", g.math("DIVIDE", g.math("SUBTRACT", cs, 1.0), 0.010))
    col = g.add_rgb(col, g.scale_rgb((1.0, 0.95, 0.85), g.math("MULTIPLY", halo, 2.5)))
    if clouds:
        # Where the view ray meets the cloud plane, in kilometres.
        inv = g.math("DIVIDE", CLOUD_BASE / 1000.0, g.math("MAXIMUM", up, 0.012))
        km = nt.nodes.new("ShaderNodeVectorMath")
        km.operation = "SCALE"
        g.put(km.inputs[0], g.node("ShaderNodeCombineXYZ", X=xyz.outputs["X"], Y=xyz.outputs["Y"], Z=0.0).outputs[0])
        g.put(km.inputs["Scale"], inv)
        p = km.outputs["Vector"]
        lift = g.node("ShaderNodeCombineXYZ", Z=g.math("MULTIPLY", up, 1.6)).outputs[0]    # some height in each puff
        p = g.vmath("ADD", p, lift)
        n = g.noise(p, 0.85, 7.0, 0.56, 0.15)
        edge = 0.70 - 0.30 * float(clouds)
        body = g.smooth(n, edge, edge + 0.075)
        # Bright toward the sun, blue-grey on the side away from it: the same noise a step toward the sun.
        n2 = g.noise(g.vmath("ADD", p, (sv[0] * 0.16, sv[1] * 0.16, 0.05)), 0.85, 7.0, 0.56, 0.15)
        lit = g.smooth(g.math("SUBTRACT", n, n2), -0.06, 0.05)
        white = g.mix(lit, (0.50, 0.58, 0.68), (1.25, 1.20, 1.12))
        fade = g.smooth(up, 0.02, 0.09)                              # the far ones melt into the haze
        col = g.mix(g.math("MULTIPLY", body, g.math("MULTIPLY", fade, 0.94)), col, white)
    g.put(bg.inputs["Color"], col)
    bg.inputs["Strength"].default_value = 1.0
    nt.links.new(bg.outputs[0], out.inputs[0])
    return sun


def mat_coast(z=COAST_Z):
    """The flats, lagoons, beach, surf and Gulf around the pad, in world metres (procedural, ASSUMED layout)."""
    m = bpy.data.materials.get("Coast") or bpy.data.materials.new("Coast")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    g = _G(nt)
    out = g.node("ShaderNodeOutputMaterial")
    xyz = g.node("ShaderNodeSeparateXYZ", Vector=g.node("ShaderNodeNewGeometry").outputs["Position"])
    x, y = xyz.outputs["X"], xyz.outputs["Y"]
    pos = g.node("ShaderNodeCombineXYZ", X=x, Y=y, Z=z).outputs[0]     # one pattern at every height: no seam between sheets
    yv = g.node("ShaderNodeCombineXYZ", Y=y)
    shore = g.math("ADD", SHORE_X, g.math("MULTIPLY", g.math("SUBTRACT", g.noise(yv.outputs[0], 0.00025, 4, 0.5), 0.5),
                                                  g.smooth(g.math("ABSOLUTE", y), 500.0, 4000.0, 0.0, 500.0)))   # straight by the site
    dx = g.math("SUBTRACT", x, shore)                                     # metres east of the waterline
    ocean = g.smooth(dx, -1.5, 1.5)
    # Land: salt flats and marsh, broken by lagoons and tidal pools inland.
    # Long bands of olive marsh, pinkish-tan mud and shallow water, as the broadcast's drone views show round the pad.
    band = g.node("ShaderNodeMapping", Scale=(0.0011, 0.0042, 1.0))
    band.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(24.0))
    g.put(band.inputs["Vector"], pos)
    tone = g.smooth(g.noise(band.outputs[0], 1.0, 9, 0.62, 0.6), 0.42, 0.56)
    land = g.mix(tone, (0.25, 0.185, 0.135), (0.075, 0.085, 0.040))
    land = g.mix(g.smooth(g.noise(pos, 0.03, 4, 0.6), 0.55, 0.75), land, (0.21, 0.17, 0.125))
    lag_n = g.noise(band.outputs[0], 0.55, 8, 0.62, 0.8)
    inland = g.smooth(dx, -900.0, -600.0, 1.0, 0.0)
    lagoon = g.math("MULTIPLY", g.smooth(lag_n, 0.60, 0.62), inland)
    tidal = g.math("MULTIPLY", g.smooth(lag_n, 0.56, 0.60), inland)
    land = g.mix(tidal, land, (0.30, 0.25, 0.20))
    land = g.mix(lagoon, land, (0.05, 0.10, 0.10))
    # Highway 4 to the beach.
    road = g.math("MULTIPLY", g.smooth(g.math("ABSOLUTE", g.math("SUBTRACT", y, g.math("ADD", ROAD_Y, g.math("MULTIPLY", x, ROAD_SLOPE)))), 6.0, 4.0),
                  g.smooth(x, -1400.0, -1410.0))
    land = g.mix(road, land, (0.14, 0.13, 0.12))
    # Dunes and the beach.
    land = g.mix(g.smooth(dx, -180.0, -120.0), land, (0.36, 0.34, 0.24))
    land = g.mix(g.smooth(dx, -75.0, -60.0), land, (0.66, 0.60, 0.48))
    # The Gulf: brown-green near shore to deep blue offshore, a broken white surf line.
    sea = g.mix(g.smooth(dx, 0.0, 900.0), (0.06, 0.11, 0.09), (0.012, 0.035, 0.06))
    surf = g.math("MULTIPLY", g.smooth(g.math("ABSOLUTE", g.math("SUBTRACT", dx, 14.0)), 14.0, 2.0),
                  g.smooth(g.noise(pos, 0.05, 4, 0.6), 0.45, 0.6))
    sea = g.mix(surf, sea, (0.80, 0.82, 0.80))
    base = g.mix(ocean, land, sea)
    wet = g.math("MAXIMUM", g.math("MULTIPLY", ocean, g.math("SUBTRACT", 1.0, surf)), lagoon)
    b = g.node("ShaderNodeBsdfPrincipled")
    g.put(b.inputs["Base Color"], base)
    g.put(b.inputs["Roughness"], g.mixf(wet, 0.9, 0.07))
    spec = b.inputs.get("Specular IOR Level") or b.inputs.get("Specular")
    g.put(spec, g.mixf(wet, 0.25, 0.5))
    bump = g.node("ShaderNodeBump", Strength=0.15, Distance=0.2)
    g.put(bump.inputs["Height"], g.math("MULTIPLY", g.noise(pos, 0.06, 6, 0.6), wet))
    nt.links.new(bump.outputs["Normal"], b.inputs["Normal"])
    # Sea haze: the far ground and Gulf fade into the sky's horizon colour, so the horizon is soft, not a hard edge.
    ray = g.node("ShaderNodeLightPath").outputs["Ray Length"]
    veil = g.math("SUBTRACT", 1.0, g.math("EXPONENT", g.math("DIVIDE", ray, -32000.0)))
    air = g.node("ShaderNodeEmission")
    air.inputs["Color"].default_value = (*SKY_HAZE, 1.0)
    mixs = g.node("ShaderNodeMixShader")
    g.put(mixs.inputs[0], veil)
    nt.links.new(b.outputs[0], mixs.inputs[1])
    nt.links.new(air.outputs[0], mixs.inputs[2])
    nt.links.new(mixs.outputs[0], out.inputs[0])
    return m


# --- Preview -------------------------------------------------------------------------------------------------------------
PREVIEWS = {
    # name: (altitude m, sun (el, az), camera pitch deg, camera yaw deg, lens mm, down)
    "climb_35km": (35000.0, (20.0, 120.0), -12.0, 60.0, 24.0),
    "hot_staging_68km": (68000.0, (25.0, 120.0), -14.0, 52.0, 24.0),
    "boostback_90km": (90000.0, (20.0, 200.0), -10.0, 230.0, 24.0),
    "deploy_275km_sun_side": (275000.0, (25.0, 150.0), -12.0, 150.0, 24.0),
    "deploy_275km_dark_side": (275000.0, (25.0, 150.0), -12.0, 330.0, 24.0),
    "reentry_85km": (85000.0, (18.0, 200.0), -30.0, 150.0, 24.0),
}


def preview(out: Path, res, samples):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import starship_scene as ss
    out.mkdir(parents=True, exist_ok=True)
    for name, (alt, (el, az), pitch, yaw, lens) in PREVIEWS.items():
        ss.clear()
        altitude_world(alt, sun_vector(el, az), coast_x=GULF_COAST_X if alt < 150000 else None)
        p, yw = math.radians(pitch), math.radians(yaw)
        fwd = Vector((math.cos(p) * math.cos(yw), math.cos(p) * math.sin(yw), math.sin(p)))
        cam = ss.camera((0.0, 0.0, 0.0), tuple(fwd * 100.0), lens)
        cam.data.clip_end = 2.0e7
        bpy.context.scene.camera = cam
        ss.setup_render(res, samples)
        bpy.context.scene.render.filepath = str((out / f"{name}.png").resolve())
        bpy.ops.render.render(write_still=True)
        print(f"= {out / name}.png", flush=True)


def main(argv):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview", type=Path, required=True)
    ap.add_argument("--res", default="640x360")
    ap.add_argument("--samples", type=int, default=16)
    a = ap.parse_args(argv)
    preview(a.preview, tuple(int(v) for v in a.res.split("x")), a.samples)


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
