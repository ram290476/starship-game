"""The far side of Highway 4 and the walls along it, for the Flight 16 film (Ram, Dec 29, 2026): the road past the launch
site, Starhopper beside its pond, the air separation unit that makes the liquid oxygen and nitrogen, and Pad 1.

Read off RGV Aerial Photography's flyovers (the satellite plan shown on Nov 18, 2026; the air separation unit in August to
December 2026), the drone view in the Flight 16 webcast at T-3:45 (Starhopper) and drives along the road. The plan is
scaled by the deluge farm's blast wall, 76 m long here, so places are good to a few metres and heights are estimates.

Places are in the farm frame of flight16_site: x along the blast wall away from the tower, y towards the road.
The road was closed and the site cleared for flight, so there are no cars or cranes.
"""
from __future__ import annotations

import math
import random

import bmesh
import bpy
from mathutils import Matrix, Vector

import flight16_site as site
import flight16_sky as sky
import starship_scene as ss
from flight16_site import bar, paint, put, rails, tube, weathered

# The wall line along the road: (x, y), west to east. The road runs beside it.
WALL = [(-92.0, 65.0), (-43.0, 83.5), (95.0, 93.0), (318.0, 106.0), (436.0, 116.5)]
ROAD = [(-1500.0, -2.0), (-600.0, 60.0), (-43.0, 98.5), (95.0, 108.0), (318.0, 121.0), (400.0, 124.5), (460.0, 119.0),
        (560.0, 108.0), (770.0, 84.0)]
ROAD_HALF = 5.6
ROUND = (460.0, 119.0, 15.0)             # the turning circle at the road's end: x, y, radius
HOPPER = (66.0, 142.0)
PAD1_TOWER = (289.0, -54.0)
# The air separation unit's own grid: origin at the gate end of the main yard, u along the cooler yard's long side.
ASU_AT, ASU_YAW = (460.0, 173.0), math.radians(-31.0)
PROCESS_AT, PROCESS_YAW = (508.0, 157.0), math.radians(6.0)      # the cold box's slab stands square to the road instead
COLD_BOX_H = 48.5                        # 159 ft, as SpaceX told residents


def frame(at, yaw):
    """World matrix of a frame placed in the farm frame."""
    farm = Matrix.Translation((*site.FARM_AT, 0.0)) @ Matrix.Rotation(site.FARM_YAW, 4, "Z")
    return farm @ Matrix.Translation((*at, 0.0)) @ Matrix.Rotation(yaw, 4, "Z")


def along(line, x):
    """y of a line at x."""
    for (x0, y0), (x1, y1) in zip(line, line[1:]):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return line[-1][1]


def _strip(bm, line, lo, hi, z, step=6.0, wobble=0.0, taper=0.0):
    """A flat ribbon between lo and hi metres to the left of a line. With taper it starts at nothing and takes that many
    metres to reach its full width, so it has no square end when seen from the air."""
    rnd = random.Random(4)
    pts = []
    for (x0, y0), (x1, y1) in zip(line, line[1:]):
        n = max(1, int(math.hypot(x1 - x0, y1 - y0) / step))
        pts += [(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n) for i in range(n)]
    pts.append(line[-1])
    row = []
    for i, p in enumerate(pts):
        a, b = pts[max(0, i - 2)], pts[min(len(pts) - 1, i + 2)]
        d = math.hypot(b[0] - a[0], b[1] - a[1])
        n = (-(b[1] - a[1]) / d, (b[0] - a[0]) / d)
        l, h = lo + rnd.uniform(-wobble, wobble), hi + rnd.uniform(-wobble, wobble)
        if taper:
            k = min(1.0, math.hypot(p[0] - line[0][0], p[1] - line[0][1]) / taper)
            l, h = l * k, h * k
        row.append([bm.verts.new((p[0] + n[0] * k, p[1] + n[1] * k, z)) for k in (l, h)])
    for a, b in zip(row, row[1:]):
        bm.faces.new((a[0], b[0], b[1], a[1]))


def _fan(bm, pts, z):
    bm.faces.new([bm.verts.new((x, y, z)) for x, y in pts])


def mat_dirt(name, c, spots, scale=0.12, rough=0.95, bump=0.0):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.node_tree.nodes.clear()
    g = sky._G(m.node_tree)
    p = g.node("ShaderNodeNewGeometry").outputs["Position"]
    k = g.smooth(g.noise(p, scale, 8.0, 0.68, 0.5), 0.38, 0.66)
    fine = g.smooth(g.noise(p, scale * 11, 5.0, 0.7), 0.3, 0.7, 0.88, 1.08)
    b = g.node("ShaderNodeBsdfPrincipled", Roughness=rough)
    g.put(b.inputs["Base Color"], g.scale_rgb(g.mix(k, c, spots), fine))
    if bump:                                                    # hummocks, drawn in the shading only
        n = g.node("ShaderNodeBump", Strength=bump, Distance=1.2)
        g.put(n.inputs["Height"], g.noise(p, 0.16, 6.0, 0.62))
        g.nt.links.new(n.outputs["Normal"], b.inputs["Normal"])
    g.nt.links.new(b.outputs[0], g.node("ShaderNodeOutputMaterial").inputs["Surface"])
    return m


def mat_water():
    return ss.mat_metal("PondWater", (0.045, 0.060, 0.050), 0.06, 0.0, 0.0)


def build_road(g):
    """Highway 4 past the site: sun-bleached asphalt with sandy shoulders, a yellow centre line, the walk on the site's
    side, and the turning circle where it meets the beach."""
    m = frame((0, 0), 0)
    sand, tar, yellow, white, walk = (bmesh.new() for _ in range(5))
    _strip(sand, ROAD, -11.5, 22.0, g + 0.16, wobble=1.6, taper=420.0)
    _strip(tar, ROAD, -ROAD_HALF, ROAD_HALF, g + 0.20)
    x, y, r = ROUND
    ring = [(x + r * math.cos(a), y + r * math.sin(a)) for a in (2 * math.pi * i / 40 for i in range(40))]
    _fan(sand, [(x + (px - x) * 1.7, y + (py - y) * 1.5) for px, py in ring], g + 0.18)
    _fan(tar, ring, g + 0.23)
    near = [p for p in ROAD if p[0] < 420.0]
    for k in (-0.16, 0.16):
        _strip(yellow, near, k - 0.06, k + 0.06, g + 0.22)
    for k in (-ROAD_HALF + 0.35, ROAD_HALF - 0.35):
        _strip(white, near, k - 0.07, k + 0.07, g + 0.22)
    _strip(walk, [p for p in ROAD if p[0] < 420.0], -12.2, -9.4, g + 0.26)
    yard = bmesh.new()                                          # the farms stand on concrete all the way to the wall
    _fan(yard, [(84.0, -14.0), (84.0, 91.0), (95.0, 92.0), (318.0, 105.0), (432.0, 115.0), (464.0, 91.0), (450.0, 10.0), (400.0, -14.0)], g + 0.15)
    put("FarmYard", yard, mat_dirt("LotConcrete", (0.46, 0.44, 0.40), (0.38, 0.36, 0.32)), m)
    return [put("RoadSand", sand, mat_dirt("RoadSand", (0.40, 0.33, 0.25), (0.31, 0.25, 0.185)), m),
            put("Highway4", tar, mat_dirt("RoadTar", (0.165, 0.155, 0.142), (0.115, 0.110, 0.104), 0.09, 0.9), m),
            put("RoadYellow", yellow, paint("RoadYellow", (0.45, 0.27, 0.03), 0.8, 0.0), m),
            put("RoadWhite", white, paint("RoadWhite", (0.52, 0.51, 0.48), 0.8, 0.0), m),
            put("RoadWalk", walk, weathered("FarmConcrete", (0.36, 0.35, 0.32)), m)]


def build_walls(g):
    """Along the road: the black slatted fence and gate by the pad, the office hall with its bowed roof, the long black
    screen in front of the farms, an open pipe bridge, and grey concrete panels at the east end."""
    m = frame((0, 0), 0)
    black, conc, white, steel = (bmesh.new() for _ in range(4))
    wall = lambda x: along(WALL, x)

    def panels(bm, x0, x1, h, width, thick=0.35, gap=0.10):
        n = max(1, int(round((x1 - x0) / width)))
        for i in range(n):
            a, b = x0 + (x1 - x0) * i / n, x0 + (x1 - x0) * (i + 1) / n - gap
            p, q = Vector((a, wall(a), g + h / 2)), Vector((b, wall(b), g + h / 2))
            d = q - p
            ss.box(bm, (p + q) / 2, (d.length, thick, h), Matrix.Rotation(math.atan2(d.y, d.x), 3, "Z"))
    for x0, x1 in ((-90.0, -34.0), (-14.0, 58.0)):               # slats on posts, with the gate between
        n = int((x1 - x0) / 3.0)
        for i in range(n + 1):
            x = x0 + (x1 - x0) * i / n
            ss.beam(black, (x, wall(x), g), (x, wall(x), g + 3.3), 0.16)
        for j in range(13):
            z = g + 0.35 + 0.235 * j
            xs = [x0] + [p[0] for p in WALL if x0 < p[0] < x1] + [x1]
            for a, b in zip(xs, xs[1:]):
                bar(black, (a, wall(a), z), (b, wall(b), z), 0.05, 0.15)
        panels(conc, x0, x1, 0.85, 6.0, 0.55, 0.15)
    x0, x1 = 60.0, 97.0                                          # the hall: black, white roof bowed up to the east
    hy, depth, prof = wall(78.0) - 8.6, 17.0, []
    for i in range(13):
        f = i / 12
        prof.append((x0 + (x1 - x0) * f, 6.0 + 6.8 * math.sin(f * math.pi / 2) ** 1.4))
    for (xa, za), (xb, zb) in zip(prof, prof[1:]):
        site.hull(black, [(x, y, z) for x, zt in ((xa, za), (xb, zb)) for y in (hy - depth / 2, hy + depth / 2)
                          for z in (g, g + zt)])
        site.hull(white, [(x, y, z) for x, zt in ((xa, za), (xb, zb)) for y in (hy - depth / 2 - 0.3, hy + depth / 2 + 0.3)
                          for z in (g + zt, g + zt + 0.3)])
    panels(black, 97.0, 226.0, 5.6, 7.4)                         # the long screen, two runs with a gate between
    panels(black, 240.0, 318.0, 5.6, 7.4)
    for x in range(100, 318, 6):
        if not 224 < x < 242:
            ss.beam(black, (x, wall(x) - 0.4, g), (x, wall(x) - 0.4, g + 5.9), 0.3)
    panels(conc, 330.0, 436.0, 3.4, 6.0)
    for x, h in ((-92.0, 9.0), (-34.0, 9.0), (100.0, 11.0), (226.0, 11.0), (318.0, 11.0), (436.0, 11.0)):   # light poles
        ss.beam(steel, (x, wall(x) - 1.6, g), (x, wall(x) - 1.6, g + h), 0.22)
        ss.box(steel, (x, wall(x) - 1.6, g + h), (1.8, 0.5, 0.35))
    # The white tent inside the gate
    site.hull(white, [(x, y, g + z) for x in (-8.0, 16.0) for y, z in ((70, 0), (84, 0), (70, 4.6), (84, 4.6), (77, 7.6))])
    # The site's east side, by the turning circle, down to the south
    for a, b in (((436.0, 116.5), (470.0, 92.0)), ((470.0, 92.0), (455.0, 0.0)), ((455.0, 0.0), (500.0, -110.0))):
        v = Vector((*b, 0)) - Vector((*a, 0))
        n = int(v.length / 6)
        for i in range(n):
            p = Vector((*a, g + 1.2)) + v * ((i + 0.5) / n)
            ss.box(conc, p, (v.length / n - 0.12, 0.3, 2.4), Matrix.Rotation(math.atan2(v.y, v.x), 3, "Z"))
    return [put("RoadWallBlack", black, paint("RoadBlack", (0.018, 0.018, 0.020), 0.62, 0.1), m),
            put("RoadWallConcrete", conc, weathered("FarmConcrete", (0.36, 0.35, 0.32)), m),
            put("RoofWhite", white, paint("RoofWhite", (0.78, 0.78, 0.77), 0.6, 0.0), m),
            put("LightPoles", steel, paint("PoleSteel", (0.20, 0.20, 0.21), 0.5, 0.5), m)]


def build_farm_east(g):
    """What the plan shows beyond the modelled farm: the last tanks, the long grey shed, skids and stores by the wall."""
    m = frame((0, 0), 0)
    white, black, shed, conc, boxes = (bmesh.new() for _ in range(5))
    for x in (335.0, 340.2, 345.4, 350.6, 370.0, 376.0):
        site._tank(white, x, 6.0, 46.0, g + 3.6, 2.2)
        for y in (12.0, 26.0, 40.0):
            ss.box(conc, (x, y, g + 0.9), (4.4, 0.9, 1.8))
    ss.box(conc, (355.0, -3.0, g + 2.2), (54.0, 0.8, 4.4))
    site._rack(black, 356.0, 412.0, 52.0, 55.5, g + 1.0, 2, 6.0)
    for i in range(5):
        tube(black, (356.0, 52.4 + 0.6 * i, g + 5.7), (412.0, 52.4 + 0.6 * i, g + 5.7), 0.24, 8)
    ss.box(shed, (182.0, 72.0, g + 2.6), (46.0, 8.0, 5.2))
    ss.box(black, (182.0, 72.0, g + 5.3), (46.6, 8.6, 0.3))
    for i in range(3):                                           # tank trailers along the lane
        site._tank(white, 246.0 + 22.0 * i, 66.0, 78.0, g + 2.2, 1.25)
        ss.box(black, (246.0 + 22.0 * i, 72.0, g + 0.6), (2.2, 11.0, 0.8))
    rnd = random.Random(21)
    for i in range(16):
        x = 330.0 + 6.4 * i
        ss.box(boxes if i % 3 else black, (x, along(WALL, x) - 6.0 - rnd.uniform(0, 2), g + 1.45), (rnd.choice((2.5, 6.0)), 2.5, 2.7))
    for x, y in ((300.0, 88.0), (128.0, 80.0), (134.0, 80.0), (140.0, 80.0)):
        ss.box(black, (x, y, g + 1.4), (3.4, 3.6, 2.8))
    return [put("FarmEastTanks", white, weathered("TankWhite", (0.72, 0.72, 0.69)), m, True),
            put("FarmEastSteel", black, paint("FarmBlack", (0.022, 0.022, 0.025), 0.55, 0.4), m),
            put("FarmEastShed", shed, paint("ShedGrey", (0.50, 0.50, 0.48), 0.6, 0.1), m),
            put("FarmEastConcrete", conc, weathered("FarmConcrete", (0.36, 0.35, 0.32)), m),
            put("FarmEastStores", boxes, paint("StoreGrey", (0.36, 0.38, 0.40), 0.6, 0.2), m)]


def build_hopper(g):
    """Starhopper: a blunt 9 m steel barrel with a low dome, held off the ground by three long legs that run from its
    shoulder down to splayed feet, each braced back to the barrel's foot. It stands on a concrete lot by a small pond."""
    m = frame(HOPPER, 0.5)
    skin, dark, lot, water, conc = (bmesh.new() for _ in range(5))
    r, z0, z1 = 4.5, g + 3.6, g + 15.6
    ss.lathe(skin, [(0.05, z0), (3.6, z0), (r, z0 + 0.5), (r, z1), (4.25, z1 + 0.9), (3.4, z1 + 1.7), (1.8, z1 + 2.2), (0.05, z1 + 2.35)],
             (0, 0, 0), 48)
    for i in range(7):                                          # weld lines round the barrel
        ss.lathe(dark, [(r + 0.015, z0 + 1.6 * i + 0.9), (r + 0.03, z0 + 1.6 * i + 0.915), (r + 0.015, z0 + 1.6 * i + 0.93)], (0, 0, 0), 48)
    for i in range(3):
        a = 2 * math.pi * i / 3
        d, s = Vector((math.cos(a), math.sin(a), 0)), Vector((-math.sin(a), math.cos(a), 0))
        top, foot = d * 4.7 + Vector((0, 0, z1 + 0.3)), d * 9.0 + Vector((0, 0, g + 0.5))
        for k in (-0.5, 0.5):                                   # the leg: a boxy fairing tapering up
            tube(skin, top + s * k * 0.6, foot + s * k * 1.2, 0.42, 14)
        bar(skin, top, foot, 0.7, 0.9)
        tube(skin, d * 4.2 + Vector((0, 0, z0 + 0.9)), foot + Vector((0, 0, 0.7)), 0.38, 14)
        ss.lathe(skin, [(1.1, g + 0.2), (1.1, g + 0.45), (0.6, g + 0.9), (0.05, g + 0.95)], (foot.x, foot.y, 0), 20)
        for j in range(3):                                      # vents on the shoulder
            b = a + 0.5 + 0.35 * j
            ss.box(skin, (4.2 * math.cos(b), 4.2 * math.sin(b), z1 + 1.1), (0.7, 0.7, 0.8))
    for i in range(3):                                          # three engine holes underneath
        a = 2 * math.pi * i / 3 + 0.5
        ss.lathe(dark, [(0.9, z0 - 0.7), (0.5, z0)], (1.7 * math.cos(a), 1.7 * math.sin(a), 0), 20)
    _fan(lot, [(-14, -13), (14, -14), (33, -11), (36, 8), (30, 15), (12, 16), (-12, 13)], g + 0.24)
    rnd = random.Random(2)                                      # the pond wraps the lot's far side
    outer = [(math.radians(d), 27.0 + rnd.uniform(-2.0, 2.5)) for d in range(-12, 175, 9)]
    row = [[water.verts.new((12 + q * k * math.cos(a) * 1.25, 1 + q * k * math.sin(a), g + 0.20)) for k in (0.66, 1.0)] for a, q in outer]
    for a, b in zip(row, row[1:]):
        water.faces.new((a[0], a[1], b[1], b[0]))
    ss.box(dark, (-30.0, 4.0, g + 1.9), (12.0, 5.0, 3.4))         # the black cabin west of it
    for x in range(-14, 34, 4):
        ss.box(conc, (x, -15.5, g + 0.6), (2.6, 0.6, 0.9))
    return [put("Starhopper", skin, weathered("HopperSkin", (0.50, 0.51, 0.52), (0.30, 0.29, 0.27), 0.35, 0.3), m, True),
            put("HopperDark", dark, paint("RoadBlack", (0.018, 0.018, 0.020), 0.62, 0.1), m),
            put("HopperLot", lot, mat_dirt("LotConcrete", (0.46, 0.44, 0.40), (0.38, 0.36, 0.32)), m),
            put("HopperPond", water, mat_water(), m),
            put("HopperKerbs", conc, paint("RoofWhite", (0.78, 0.78, 0.77), 0.6, 0.0), m)]


# --- Air separation unit ----------------------------------------------------------------------------------------------
YARD = [(0.0, 0.0), (0.0, 20.0), (-10.2, 20.0), (-10.4, 44.7), (36.7, 46.3), (53.8, 56.5), (62.0, 57.0), (69.0, 53.0),
        (76.0, 44.0), (78.5, 36.0), (77.0, 27.0), (68.0, 14.0), (42.0, -7.0), (12.0, -31.0), (-6.0, -8.0)]   # last sides: the gate
COOLER_YARD = [(-76.5, -29.0), (-76.5, -6.6), (-16.0, -6.4), (-3.0, -9.0), (12.0, -31.0), (3.0, -29.6)]


def _wall_round(bm, pts, h, z, skip=()):
    for i, (a, b) in enumerate(zip(pts, pts[1:] + pts[:1])):
        if i in skip:
            continue
        v = Vector((*b, 0)) - Vector((*a, 0))
        ss.box(bm, Vector((*a, z + h / 2)) + v / 2, (v.length + 0.35, 0.4, h), Matrix.Rotation(math.atan2(v.y, v.x), 3, "Z"))


def _lattice(bm, x0, x1, y0, y1, z0, z1, bay, w):
    """An open square steel frame with a brace in every bay."""
    n = max(1, int(round((z1 - z0) / bay)))
    c = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    for x, y in c:
        ss.beam(bm, (x, y, z0), (x, y, z1), w)
    for i in range(n + 1):
        z = z0 + (z1 - z0) * i / n
        for a, b in zip(c, c[1:] + c[:1]):
            if i:
                ss.beam(bm, (*a, z), (*b, z), w * 0.8)
            if i < n:
                p, q = (a, b) if i % 2 else (b, a)
                ss.beam(bm, (*p, z), (*q, z + (z1 - z0) / n), w * 0.55)


def _clad(bm, seams, x0, x1, y0, y1, z0, z1, panel):
    """A white box in bolted bands."""
    ss.box(bm, ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), (x1 - x0, y1 - y0, z1 - z0))
    n = int(round((z1 - z0) / panel))
    for i in range(1, n):
        z = z0 + (z1 - z0) * i / n
        ss.box(seams, ((x0 + x1) / 2, (y0 + y1) / 2, z), (x1 - x0 + 0.16, y1 - y0 + 0.16, 0.14))


def _fans(steel, dark, blade, x0, y0, nx, ny, pitch, z, legs):
    """A bank of air coolers: finned V coils on legs with two rows of fans on top."""
    L, W = nx * pitch, ny * pitch
    ss.box(steel, (x0 + L / 2, y0 + W / 2, z + 2.55), (L, W, 0.35))
    for i in range(nx):                                         # the V coils hang under each pair of fans
        x = x0 + (i + 0.5) * pitch
        for s in (-1, 1):
            site.hull(dark, [(x + s * 0.08 * pitch, y, z + 0.55) for y in (y0 + 0.1, y0 + W - 0.1)]
                      + [(x + s * k * pitch, y, z + 2.4) for k in (0.34, 0.47) for y in (y0 + 0.1, y0 + W - 0.1)])
        for j in range(ny):
            y = y0 + (j + 0.5) * pitch
            ss.lathe(steel, [(0.44 * pitch, z + 2.7), (0.44 * pitch, z + 2.98), (0.37 * pitch, z + 2.98), (0.37 * pitch, z + 2.75)], (x, y, 0), 20)
            ss.lathe(blade, [(0.05, z + 2.79), (0.37 * pitch, z + 2.79)], (x, y, 0), 20)
            ss.lathe(steel, [(0.05, z + 2.9), (0.10 * pitch, z + 2.9), (0.10 * pitch, z + 2.78)], (x, y, 0), 10)
            for a in range(5):
                q = a * 2 * math.pi / 5 + i
                bar(dark, (x, y, z + 2.83), (x + 0.35 * pitch * math.cos(q), y + 0.35 * pitch * math.sin(q), z + 2.83), 0.18, 0.03)
    for i in range(nx + 1):
        for y in (y0 + 0.1, y0 + W - 0.1):
            ss.beam(steel, (x0 + i * pitch, y, z - legs), (x0 + i * pitch, y, z + 2.6), 0.14)


def build_asu(g):
    """The air separation unit: air drawn through two filter houses into the compressor hall, chilled, then split in the
    tall white cold box into liquid oxygen and nitrogen. Beside it the pipe frames and two grey vessels, a white store
    tank, and in the second yard the cooler building with 64 fans and the dark control building."""
    m, objs = frame(ASU_AT, ASU_YAW), []
    gravel, conc, wall, roof, dark, steel, blade, louvre, grey = (bmesh.new() for _ in range(9))
    _fan(gravel, YARD, g + 0.30)
    _fan(gravel, COOLER_YARD, g + 0.29)
    _wall_round(conc, YARD, 2.0, g, skip=(11, 12, 13, 14))
    _wall_round(conc, YARD[10:13], 0.9, g, skip=(2,))
    _wall_round(conc, COOLER_YARD, 2.0, g, skip=(3, 4))

    # Compressor hall: pale precast panels, a white roof behind a low parapet, louvres high on the walls, two doors
    x0, x1, y0, y1, h = 2.0, 27.0, 15.0, 38.0, 11.0
    ss.box(wall, ((x0 + x1) / 2, (y0 + y1) / 2, g + h / 2), (x1 - x0, y1 - y0, h))
    ss.box(roof, ((x0 + x1) / 2, (y0 + y1) / 2, g + h + 0.12), (x1 - x0 + 0.1, y1 - y0 + 0.1, 0.24))
    for i in range(1, 4):
        x = x0 + (x1 - x0) * i / 4
        for y in (y0, y1):
            ss.box(dark, (x, y, g + h / 2), (0.05, 0.06, h - 0.3))
    for i in range(1, 4):
        y = y0 + (y1 - y0) * i / 4
        for x in (x0, x1):
            ss.box(dark, (x, y, g + h / 2), (0.06, 0.05, h - 0.3))
    ss.box(dark, ((x0 + x1) / 2, (y0 + y1) / 2, g + h * 0.62), (x1 - x0 + 0.05, y1 - y0 + 0.05, 0.05))
    for x in (x0 + 4.6, x1 - 4.6):                               # the gate side
        for z, w, k in ((g + 7.9, 5.6, 2.2), (g + 2.3, 3.8, 4.6)):
            ss.box(louvre, (x, y0 - 0.02, z), (w, 0.10, k))
        for i in range(8):
            ss.box(dark, (x, y0 - 0.09, g + 6.9 + 0.27 * i), (5.6, 0.08, 0.05))
    for y in (y0 + 4.5, y1 - 4.5):
        ss.box(louvre, (x1 + 0.02, y, g + 7.4), (0.10, 6.0, 3.2))
    for x, y in ((9.5, 27.8), (13.8, 27.8), (9.5, 23.6), (13.8, 23.6), (18.1, 23.6)):   # five roof stacks
        ss.box(grey, (x, y, g + h + 0.5), (1.6, 1.6, 0.8))
        ss.lathe(grey, [(0.72, g + h + 0.7), (0.72, g + h + 3.0), (0.62, g + h + 3.0), (0.62, g + h + 2.2)], (x, y, 0), 24)
    for x, y in ((6.0, 32.0), (6.0, 20.0)):
        ss.box(grey, (x, y, g + h + 0.6), (2.4, 1.7, 0.8))
    rails(steel, [(x1 - 0.2, y0, g + h), (x1 - 0.2, y1, g + h)])
    ss.box(wall, (-2.2, 33.6, g + 2.6), (8.4, 8.4, 5.2))          # switch room on its west side
    ss.box(roof, (-2.2, 33.6, g + 5.3), (8.5, 8.5, 0.24))
    for y in (18.5, 26.2):                                        # the two air filter houses, on legs, ducted into the hall
        ss.box(grey, (-3.4, y, g + 5.2), (4.6, 5.0, 3.4))
        for i in range(6):
            ss.box(steel, (-3.4, y, g + 3.7 + 0.6 * i), (4.8, 5.2, 0.10))
        site.hull(grey, [(-1.1, y + a, g + z) for a in (-2.2, 2.2) for z in (3.8, 6.6)] + [(0.9, y + a, g + z) for a in (-1, 1) for z in (4.4, 6.2)])
        tube(grey, (0.6, y, g + 5.3), (x0 + 0.1, y, g + 5.3), 0.85, 20)
        for a in (-1.9, 1.9):
            for b in (-2.0, 2.0):
                ss.beam(steel, (-3.4 + a, y + b, g), (-3.4 + a, y + b, g + 3.7), 0.24)
    for y, w in ((41.6, 9.0), (41.8, 5.0)):
        ss.box(grey, (4.0 + 1.6 * w, y, g + 1.4), (w, 2.6, 2.8))

    # Cooler building: a concrete box two storeys high, black screens on its ends, four banks of sixteen fans on top
    x0, x1, y0, y1, h = -64.5, -40.5, -25.8, -11.8, 8.6
    for i in range(6):
        a, b = x0 + (x1 - x0) * i / 6, x0 + (x1 - x0) * (i + 1) / 6
        for y in (y0, y1):
            ss.box(louvre if i == 0 else wall, ((a + b) / 2, y, g + (h + 1.6) / 2), (b - a - 0.08, 0.35, h + 1.6))
            ss.beam(wall, (b, y, g), (b, y, g + h + 1.7), 0.5)
    ss.box(wall, ((x0 + x1) / 2, (y0 + y1) / 2, g + h - 0.3), (x1 - x0, y1 - y0, 0.6))
    ss.box(louvre, (x1 + 0.1, (y0 + y1) / 2, g + (h + 3.6) / 2), (0.3, y1 - y0 + 0.4, h + 3.6))
    for y in (y0 + 0.5, y1 - 0.5, (y0 + y1) / 2):
        ss.beam(steel, (x0, y, g), (x0, y, g + h + 3.4), 0.3)
    for z in (4.2, 8.4, 11.6):
        ss.beam(steel, (x0, y0, g + z), (x0, y1, g + z), 0.3)
    for bx in (x0 + 0.8, x0 + 12.4):
        for by in (y0 + 0.9, y1 - 3.9):
            _fans(steel, dark, blade, bx, by, 8, 2, 1.36, g + h, 0.0)
    for x, y in ((-72.5, -12.0), (-72.5, -19.0)):
        ss.box(dark, (x, y, g + 1.3), (2.6, 2.6, 2.4))
    ss.box(louvre, (-28.0, -23.6, g + 3.1), (19.0, 9.6, 5.8))     # control building
    ss.box(dark, (-28.0, -23.6, g + 6.05), (19.6, 10.2, 0.3))
    for i in range(3):                                            # its transformers
        ss.box(dark, (-33.0 + 5.4 * i, -16.6, g + 1.4), (2.4, 2.2, 2.6))
        for j in range(5):
            ss.box(louvre, (-33.9 + 5.4 * i + 0.45 * j, -14.9, g + 1.3), (0.12, 1.1, 2.0))
    ss.box(conc, (-10.5, -23.0, g + 0.45), (13.0, 11.0, 0.4))
    white = paint("AsuWhite", (0.80, 0.80, 0.78), 0.5, 0.1)
    greym, darkm = paint("AsuGrey", (0.33, 0.34, 0.35), 0.45, 0.4), paint("RoadBlack", (0.018, 0.018, 0.020), 0.62, 0.1)
    for name, bm, mat in (("AsuYard", gravel, mat_dirt("AsuGravel", (0.30, 0.285, 0.26), (0.20, 0.20, 0.195))),
                          ("AsuWalls", conc, weathered("FarmConcrete", (0.36, 0.35, 0.32))),
                          ("AsuHall", wall, weathered("AsuPrecast", (0.50, 0.50, 0.48), (0.33, 0.32, 0.30), 0.35)),
                          ("AsuRoof", roof, paint("RoofWhite", (0.78, 0.78, 0.77), 0.6, 0.0)),
                          ("AsuDark", dark, darkm), ("AsuSteel", steel, greym),
                          ("AsuFans", blade, paint("FanDark", (0.05, 0.05, 0.055), 0.4, 0.5)),
                          ("AsuLouvres", louvre, paint("LouvreDark", (0.032, 0.036, 0.045), 0.5, 0.3)), ("AsuDucts", grey, greym)):
        objs.append(put(name, bm, mat, m))

    # The process slab: cold box, second box, pipe frames, vessels
    m = frame(PROCESS_AT, PROCESS_YAW)
    slab, clad, seam, frames, pipes, vess, blk = (bmesh.new() for _ in range(7))
    ss.box(slab, (14.5, 11.0, g + 0.4), (30.0, 27.0, 0.3))
    H = COLD_BOX_H
    _clad(clad, seam, 1.2, 6.4, 10.4, 15.6, g + 0.5, g + H, 1.95)
    _lattice(frames, -1.6, 1.1, 10.6, 13.4, g + 0.5, g + H - 1.0, 3.0, 0.16)        # stair tower up its west face
    for i in range(16):
        z = g + 0.6 + 3.0 * i
        ss.box(frames, (-0.25, 12.0, z + 2.9), (2.7, 2.8, 0.08))
        a, b = ((-1.3, 11.0), (0.8, 12.9)) if i % 2 else ((0.8, 12.9), (-1.3, 11.0))
        bar(frames, (*a, z), (*b, z + 2.9), 0.7, 0.10)
    for z in (18.0, 30.0, 42.0):                                   # walkways round the box
        ss.box(frames, (3.8, 13.0, g + z), (7.4, 7.4, 0.12))
        rails(frames, [(0.1, 9.3, g + z), (7.5, 9.3, g + z), (7.5, 16.7, g + z), (0.1, 16.7, g + z)], 1.1, 1.8)
    rails(frames, [(1.2, 10.4, g + H), (6.4, 10.4, g + H), (6.4, 15.6, g + H), (1.2, 15.6, g + H), (1.2, 10.4, g + H)], 1.1, 1.3)
    for x, y in ((2.6, 12.0), (4.9, 14.2)):
        tube(clad, (x, y, g + H), (x, y, g + H + 1.8), 0.35, 14)
    _clad(clad, seam, 2.6, 11.4, -0.6, 8.0, g + 0.5, g + 18.5, 2.25)                 # the second box, nearer the road
    for x, y in ((4.4, 1.4), (9.2, 1.2), (5.4, 6.2)):
        tube(vess, (x, y, g + 18.4), (x, y, g + 19.3), 0.5, 14)
    ss.lathe(clad, [(1.2, g + 18.5), (1.1, g + 19.2), (0.7, g + 19.8), (0.05, g + 20.0)], (9.6, 6.2, 0), 20)
    for a, b in (((6.4, 10.4, 26.0), (11.4, 8.0, 18.2)), ((1.2, 10.4, 26.0), (2.6, 8.0, 18.2)),
                 ((6.4, 15.6, 27.0), (17.0, 21.0, 13.0)), ((6.4, 10.4, 27.0), (17.5, 9.5, 13.0))):   # the raking struts
        tube(clad, (a[0], a[1], g + a[2]), (b[0], b[1], g + b[2]), 0.28, 12)
    for x in (9.5, 13.4, 17.3):                                    # white pipe frame behind it, three floors
        _lattice(frames, x, x + 3.9, 9.6, 21.0, g + 0.5, g + 13.0, 4.1, 0.34)
    _lattice(frames, 22.0, 27.5, 3.4, 13.6, g + 0.5, g + 7.6, 3.5, 0.30)
    rnd = random.Random(9)
    for i in range(46):                                            # pipework through the frames
        z = g + rnd.choice((1.6, 3.0, 5.2, 7.4, 9.2, 11.4, 13.4)) + rnd.uniform(-0.3, 0.3)
        r = rnd.choice((0.10, 0.14, 0.2, 0.3, 0.42))
        x, y = rnd.uniform(9.8, 21.0), rnd.uniform(9.8, 20.8)
        bm = rnd.choice((pipes, pipes, clad))
        if rnd.random() < 0.5:
            tube(bm, (rnd.uniform(6.6, 10.0), y, z), (rnd.uniform(18.0, 23.0), y, z), r, 10)
        else:
            tube(bm, (x, rnd.uniform(8.6, 11.0), z), (x, rnd.uniform(17.0, 22.0), z), r, 10)
        if rnd.random() < 0.7:
            tube(bm, (x, y, z), (x, y, g + rnd.choice((0.6, 0.6, 14.4))), r, 10)
    tube(pipes, (13.0, 8.6, g + 2.0), (13.0, 8.6, g + 16.5), 0.5, 18)                 # the big riser and its bend
    tube(pipes, (13.0, 8.6, g + 16.5), (8.6, 11.0, g + 17.6), 0.5, 18)
    for y in (0.6, 18.6):                                          # the two grey air purifiers
        x = 26.0
        ss.lathe(vess, [(1.8, g + 1.5), (1.9, g + 2.0), (1.9, g + 9.0), (1.7, g + 9.8), (1.0, g + 10.4), (0.05, g + 10.6)], (x, y, 0), 36)
        for k in range(4):
            a = k * math.pi / 2 + 0.7
            ss.beam(vess, (x + 1.6 * math.cos(a), y + 1.6 * math.sin(a), g + 0.4), (x + 1.6 * math.cos(a), y + 1.6 * math.sin(a), g + 2.2), 0.3)
        n = 1 if y < 9 else -1
        for z0, z1, y1 in ((10.4, 11.4, 4.2), (1.2, 1.2, 4.0)):       # elbows over the top and out of the foot
            tube(vess, (x, y, g + z0), (x, y, g + z1), 0.5, 16)
            tube(vess, (x, y, g + z1), (x - 1.2, y + n * y1, g + z1), 0.5, 16)
            tube(vess, (x - 1.2, y + n * y1, g + z1), (x - 1.2, y + n * y1, g + z1 - (3.0 if z1 > 5 else 0.6)), 0.5, 16)
        tube(vess, (x - 1.2, y + n * 4.2, g + 8.0), (19.0, y + n * 5.0, g + 8.0), 0.45, 16)
    site._upright(clad, -4.2, 0.8, 1.55, 9.4, g + 0.8)               # the store tank and its black vaporisers
    for i in range(3):
        ss.beam(blk, (-4.2 + 1.2 * math.cos(2.1 * i), 0.8 + 1.2 * math.sin(2.1 * i), g + 0.3), (-4.2 + 1.2 * math.cos(2.1 * i), 0.8 + 1.2 * math.sin(2.1 * i), g + 1.4), 0.25)
    for i in range(6):
        ss.box(blk, (-0.9 + 0.42 * i, 1.0, g + 3.6), (0.12, 2.4, 6.4))
    for i in range(7):                                              # the pipe run from the hall into the frames
        tube(pipes, (9.0 + 0.7 * i, 21.0, g + 4.4), (4.0 + 0.7 * i, 29.0, g + 4.4), 0.18 + 0.05 * (i % 3), 10)
    pw = paint("PipeGrey", (0.40, 0.41, 0.42), 0.35, 0.6)
    for name, bm, mat, smooth in (("AsuSlab", slab, weathered("FarmConcrete", (0.36, 0.35, 0.32)), False),
                                  ("ColdBox", clad, white, True), ("ColdBoxSeams", seam, paint("SeamGrey", (0.50, 0.50, 0.49), 0.6, 0.1), False),
                                  ("AsuFrames", frames, white, False), ("AsuPipes", pipes, pw, True),
                                  ("AsuVessels", vess, greym, True), ("AsuVaporiser", blk, darkm, False)):
        objs.append(put(name, bm, mat, m, smooth))
    return objs


def _bush(name, seed, mat):
    """One low salt shrub, about 1 m across: a dark core under a shell of small upturned leaves."""
    rnd, bm = random.Random(seed), bmesh.new()
    blobs = [(rnd.uniform(-0.3, 0.3), rnd.uniform(-0.3, 0.3), rnd.uniform(0.20, 0.34)) for _ in range(4)]
    for x, y, r in blobs:
        bmesh.ops.create_icosphere(bm, subdivisions=2, radius=r * 0.86, matrix=Matrix.Translation((x, y, r * 0.35)))
        for _ in range(110):
            a, z = rnd.uniform(0, 2 * math.pi), rnd.uniform(-0.25, 1.0)
            q = math.sqrt(1 - z * z)
            n = Vector((q * math.cos(a), q * math.sin(a), z))
            c = Vector((x, y, r * 0.35)) + n * r * rnd.uniform(0.85, 1.25)
            t = n.cross(Vector((rnd.random(), rnd.random(), 0.2))).normalized() * rnd.uniform(0.03, 0.06)
            tip = (n + Vector((rnd.uniform(-0.6, 0.6), rnd.uniform(-0.6, 0.6), 0.5))).normalized() * rnd.uniform(0.06, 0.14)
            bm.faces.new([bm.verts.new(v) for v in (c - t, c + t, c + tip)])
    return ss.new_obj(name, bm, mat, smooth=False)


def build_scrub(g, n=26000, kinds=6):
    """Low salt scrub on the dunes round the air separation unit, thinner over the flats by the road. Six shrubs, each
    copied onto the faces of a hidden mesh, so thousands of them cost little."""
    rnd, m = random.Random(12), frame((0, 0), 0)
    u, v = Vector((math.cos(ASU_YAW), math.sin(ASU_YAW))), Vector((-math.sin(ASU_YAW), math.cos(ASU_YAW)))
    dune = bmesh.new()                                          # darker, patchy ground under the thick scrub
    _strip(dune, [(150.0, 111.2)] + [p for p in ROAD if p[0] >= 318.0], 21.0, 235.0, g + 0.14, 5.0, 2.0)
    _strip(dune, [(505.0, 113.5)] + [p for p in ROAD if p[0] >= 560.0], -230.0, -10.5, g + 0.14, 5.0, 2.0)
    objs = [put("Dunes", dune, mat_dirt("DuneGround", (0.27, 0.225, 0.165), (0.115, 0.108, 0.068), 0.10, bump=0.6), m)]
    seats, spots = [bmesh.new() for _ in range(kinds)], 0
    while spots < n:
        x = rnd.triangular(130.0, 768.0, 540.0)
        y = along(ROAD, x) + rnd.choice((1, 1, 1, -1)) * rnd.uniform(24.0, 225.0)
        if y < along(ROAD, x) and x < 512.0:
            continue
        clump = math.sin(x / 7.3 + 2 * math.sin(y / 11.0)) + math.sin(y / 6.1 + 2 * math.sin(x / 13.0))
        if rnd.random() > 0.45 + 0.33 * clump:                   # they grow in drifts with bare sand between
            continue
        d = Vector((x - ASU_AT[0], y - ASU_AT[1]))
        a, b = d.dot(u), d.dot(v)
        if (-15 < a < 81 and -33 < b < 60) or (-79 < a < 14 and -32 < b < -3) or math.hypot(x - ROUND[0], y - ROUND[1]) < 30:
            continue
        r = (0.45 + 1.5 * rnd.random() ** 2.5) * (1.0 if x > 330 else 0.6)
        q = rnd.uniform(0, 2 * math.pi)
        bm = seats[rnd.randrange(kinds)]                         # a square face of side r seats a shrub r across
        bm.faces.new([bm.verts.new((x + 0.7071 * r * math.cos(q + k * math.pi / 2), y + 0.7071 * r * math.sin(q + k * math.pi / 2), g + 0.12))
                      for k in range(4)])
        spots += 1
    leaf = [mat_dirt(f"Scrub{i}", a, b, 0.5) for i, (a, b) in enumerate((((0.115, 0.140, 0.055), (0.19, 0.18, 0.09)),
                                                                        ((0.16, 0.15, 0.08), (0.27, 0.22, 0.14))))]
    for i, bm in enumerate(seats):
        host = put(f"ScrubSeats{i}", bm, leaf[0], m)
        host.instance_type, host.use_instance_faces_scale = "FACES", True
        host.show_instancer_for_render = host.show_instancer_for_viewport = False
        bush = _bush(f"Shrub{i}", 40 + i, leaf[i % 2])
        bush.parent = host
        objs += [host, bush]
    return objs


def build_pad1(g, tower, crown_h):
    """Pad 1, being rebuilt while Pad 2 flies: the second tower and its new mount and trench walls, plain at this distance."""
    at = frame(PAD1_TOWER, 0.0).to_translation()
    before = set(bpy.data.objects)
    site.build_tower(dict(tower, pos=(at.x, at.y)), g, crown_h, False)
    m, conc, white = frame(PAD1_TOWER, 0.0), bmesh.new(), bmesh.new()
    for y in (-10.0, 10.0):
        ss.box(conc, (32.0, y - 4.0, g + 4.5), (46.0, 1.4, 9.0), Matrix.Rotation(0.5, 3, "Z"))
    ss.box(conc, (30.0, -4.0, g + 11.0), (22.0, 22.0, 4.0), Matrix.Rotation(0.5, 3, "Z"))
    site.hull(white, [(-105 + x, 14 + y, g + z) for x, y, z in ((0, 0, 0), (26, -9, 0), (18, -25, 0), (0, 0, 4), (26, -9, 4), (18, -25, 4), (15, -11, 6.5))])
    put("Pad1Mount", conc, weathered("FarmConcrete", (0.36, 0.35, 0.32)), m)
    put("Pad1Tent", white, paint("RoofWhite", (0.78, 0.78, 0.77), 0.6, 0.0), m)
    return [o for o in bpy.data.objects if o not in before]


def build(g, tower, crown_h):
    return (build_road(g) + build_walls(g) + build_farm_east(g) + build_hopper(g) + build_asu(g) + build_scrub(g) + build_pad1(g, tower, crown_h))
