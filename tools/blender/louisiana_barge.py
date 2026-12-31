"""Starship vehicles arriving by sea at Starbase Louisiana (Ram's ask, Dec 31, 2026): SpaceX's roll-on barge "You'll Thank
Me Later", a tug, the carriers that roll a vehicle ashore, and the Gulf wharf by Freshwater Bayou.

The barge follows Spaceflight Now's photos of Booster 24's trip to Florida (Dec 12-13, 2026): a black deck barge, 22 m wide,
with a long white ribbed cover, a square black door frame with its shutter rolled up, a lit white truss inside, and the
booster on its side, engine end to the door, without engines or grid fins, in black cradles on two sets of wheeled carriers.
Assumed: the barge is 100 m long here (the real one is 79 m) so that a V4 booster fits; the wharf's place, its buildings and
that finished vehicles come in here at all. The wharf permit names only large parts, a 3,529 ft wharf, and ships to 520 ft."""
import math
import random

import bmesh
import bpy
from mathutils import Vector

import flight16_film as f
import louisiana_site as la
import flight16_site as site
import starship_scene as ss
from louisiana_site import bar, empty, glow, matt, put, slab, steel, sweep, tube

BAYOU = (18900.0, 19170.0)       # the channel's banks, east of the assembly building
YARD = (18560.0, -330.0, 746.0)  # the paved wharf: its west edge, and its ends along the channel (1,076 m of quay)
QUAY = 2.0                       # the wharf's paving, level with the barge's deck
LONG, BEAM = 100.0, 22.0
AXIS = 6.9                       # a hull's centre line above the paving
BERTHS = (60.0, 330.0)           # y of the two roll-off berths


def white():
    return site.weathered("LaCover", (0.70, 0.69, 0.66), stain=(0.36, 0.33, 0.29), amount=0.25, scale=0.12)


def arch(w, eaves, top, n=4):
    """Half the cover's faceted outline, from the foot of its wall to the ridge, as (y, z)."""
    out = [(w, 0.0), (w, eaves)]
    for i in range(1, n + 1):
        a = math.pi / 2 * i / n
        out.append((w * math.cos(a) ** 0.8 if i < n else 0.0, eaves + (top - eaves) * math.sin(a) ** 0.9))
    return out


def build_barge(xy, heading=0.0, level=QUAY, shut=False):
    """The barge with its door (its shutter down when `shut`) at the root, stretching away along local +x. Local z 0 is its deck."""
    root = empty("Barge", (*xy, level))
    root.rotation_euler.z = heading
    out, w = [], BEAM / 2
    hull = bmesh.new()
    low = la.SEA - QUAY
    ss.prism(hull, [[(x, -w, 0.0), (x, w, 0.0), (x, w, d), (x, -w, d)] for x, d in ((0.0, -1.6), (7.0, low - 2.0), (LONG - 8.0, low - 2.0), (LONG, -1.6))])
    for s in (-1, 1):
        ss.box(hull, (LONG / 2, s * (w + 0.12), -0.35), (LONG, 0.3, 0.5))                                 # rubbing strake
        for i in range(17):
            ss.box(hull, (4 + i * 5.75, s * (w + 0.10), -1.9), (0.25, 0.24, 2.8))
    for x in (2.0, 30.0, 60.0, LONG - 2.0):
        for s in (-1, 1):
            tube(hull, (x, s * (w - 0.4), 0), (x, s * (w - 0.4), 0.8), 0.22, 8)
    out.append(put("BargeHull", hull, steel("LaBargeHull", (0.030, 0.030, 0.032), 0.55)))
    red = bmesh.new()
    ss.box(red, (LONG / 2, 0, low + 0.15), (LONG - 9.0, BEAM + 0.12, 0.7))
    out.append(put("BargeRed", red, matt("LaBargeRed", (0.16, 0.035, 0.020), 0.7)))

    x0, x1, cw, eaves, top = 3.0, LONG - 5.0, 10.1, 7.0, 15.2
    skin, rib, truss, dark = bmesh.new(), bmesh.new(), bmesh.new(), bmesh.new()
    half = arch(cw, eaves, top)
    line = [(-y, z) for y, z in half] + [(y, z) for y, z in reversed(half[:-1])]
    for (ya, za), (yb, zb) in zip(line, line[1:]):
        za, zb = max(za, 3.0), max(zb, 3.0)
        skin.faces.new([skin.verts.new(v) for v in ((x0, ya, za), (x1, ya, za), (x1, yb, zb), (x0, yb, zb))])
        for i in range(int((x1 - x0) / 3.0) + 1):
            x = x0 + 3.0 * i
            ss.beam(rib, (x, ya * 1.008, za + 0.05), (x, yb * 1.008, zb + 0.05), 0.20)
            ss.beam(truss, (x, ya * 0.975, za - 0.1), (x, yb * 0.975, zb - 0.1), 0.13)
            ss.beam(truss, (x, ya * 0.90, za - 0.75), (x, yb * 0.90, zb - 0.75), 0.13)
            if x + 3.0 <= x1:
                ss.beam(truss, (x, ya * 0.90, za - 0.75), (x + 3.0, yb * 0.975, zb - 0.1), 0.08)
                ss.beam(truss, (x, yb * 0.90, zb - 0.75), (x + 3.0, yb * 0.90, zb - 0.75), 0.12)
    back = skin.faces.new([skin.verts.new((x1, y, max(z, 3.0))) for y, z in line])
    assert back
    for s in (-1, 1):
        slab(dark, x0, x1, s * cw - 0.15, s * cw + 0.15, 0.0, 3.05)                                       # the dark lower wall
        for i in range(int((x1 - x0) / 1.5)):
            ss.box(dark, (x0 + 1.5 * i, s * (cw + 0.22), 1.5), (0.18, 0.2, 3.0))
        tube(dark, (1.0, s * (w - 0.3), 1.1), (LONG - 1.0, s * (w - 0.3), 1.1), 0.035, 5)
    slab(dark, x1 - 0.15, x1 + 0.15, -cw, cw, 0.0, 3.05)
    # The door frame: square and taller than the cover, its corners filled in white behind black posts, the shutter rolled up.
    fill, high, inner = bmesh.new(), 17.0, arch(9.1, 6.6, 13.6)
    corner = [(0.0, high - 1.0), (cw + 0.3, high - 1.0), (cw + 0.3, 0.0)] + inner
    for s in (-1, 1):
        ring = [(s * y, z) for y, z in corner]
        ss.prism(fill, [[(x, y, z) for y, z in (ring if s > 0 else ring[::-1])] for x in (0.9, 2.9)])
        ss.box(dark, (1.4, s * (cw + 0.5), high / 2), (2.6, 0.5, high))
        ss.beam(dark, (0.3, s * (cw + 0.8), high - 0.8), (4.5, s * (cw + 0.8), 5.0), 0.25)
    ss.box(dark, (1.0, 0, high - 1.3), (2.2, 2 * cw + 1.4, 2.0))
    ss.box(fill, (1.4, 0, high + 0.1), (3.2, 2 * cw + 2.0, 0.7))
    if shut:
        for i in range(24):
            ss.box(fill, (0.55, 0, 0.35 + 0.65 * i), (0.12, 2 * cw + 0.3, 0.60))
    lining = glow("LaCoverGlow", (1.0, 0.90, 0.72), 0.9)
    inside = bmesh.new()
    for (ya, za), (yb, zb) in zip(line, line[1:]):
        inside.faces.new([inside.verts.new(v) for v in ((x0, ya * 0.985, max(za, 0) - 0.02), (x1 - 0.1, ya * 0.985, max(za, 0) - 0.02),
                                                        (x1 - 0.1, yb * 0.985, zb - 0.06), (x0, yb * 0.985, zb - 0.06))])
    inside.faces.new([inside.verts.new((x1 - 0.12, y * 0.985, z)) for y, z in line])
    out += [put("CoverSkin", skin, white()), put("CoverRibs", rib, white()), put("CoverFill", fill, white()), put("CoverInside", inside, lining),
            put("CoverTruss", truss, site.paint("LaTruss", (0.80, 0.79, 0.76), 0.5, 0.0)), put("CoverDark", dark, steel("LaCoverDark", (0.022, 0.022, 0.024), 0.6))]
    for i in range(0 if shut else 5):
        lamp = bpy.data.objects.new("CoverLamp", bpy.data.lights.new("CoverLamp", "POINT"))
        lamp.data.energy, lamp.data.color, lamp.data.shadow_soft_size = 9000.0, (1.0, 0.88, 0.70), 0.6
        lamp.location = (6.0 + 21.0 * i, 0.0, 12.6)
        bpy.context.collection.objects.link(lamp)
        out.append(lamp)
    for o in out:
        o.parent = root
    return root


def build_tug(xy, heading=0.0):
    """A harbour tug, 27 m long: black hull, red deckhouse, white wheelhouse on top. It rides at sea level, bow along +x."""
    root = empty("Tug", (*xy, la.SEA))
    root.rotation_euler.z = heading
    hull, red, wht, dark, glass = (bmesh.new() for _ in range(5))
    ss.prism(hull, [[(x, -w, d), (x, -w * 0.85, -1.5), (x, w * 0.85, -1.5), (x, w, d)] for x, w, d in
                    ((-13.0, 3.6, 1.5), (-10.0, 4.4, 1.4), (2.0, 4.5, 1.7), (8.5, 3.7, 2.6), (12.0, 1.9, 3.2), (13.6, 0.4, 3.5))])
    slab(red, -4.0, 6.8, -3.1, 3.1, 1.4, 4.4, 0.05)
    slab(wht, 0.0, 6.4, -2.6, 2.6, 4.4, 6.6, 0.05)
    slab(wht, 1.4, 5.6, -2.1, 2.1, 6.6, 9.4, 0.12)
    slab(glass, 1.36, 5.70, -2.16, 2.16, 8.0, 8.9, 0.02)
    ss.box(wht, (3.5, 0, 9.55), (5.0, 5.0, 0.22))
    tube(dark, (2.6, 0, 9.5), (2.6, 0, 14.5), 0.09, 6)
    for z, w in ((11.0, 1.6), (12.4, 1.1), (13.4, 0.7)):
        tube(dark, (2.6, -w, z), (2.6, w, z), 0.05, 5)
    for s in (-1, 1):
        tube(dark, (-2.6, s * 2.0, 4.4), (-2.9, s * 2.0, 8.2), 0.45, 12)
        for i in range(7):
            tube(dark, (-9.0 + 3.0 * i, s * 4.55, 0.4), (-9.0 + 3.0 * i, s * 4.85, 0.4), 0.55, 10)             # tyres
    ss.box(dark, (-7.5, 0, 2.3), (2.4, 2.6, 1.6))
    lamps = bmesh.new()
    ss.box(lamps, (5.9, 0, 9.0), (0.1, 1.2, 0.2))
    ss.box(lamps, (2.6, 0, 14.6), (0.25, 0.25, 0.25))
    for name, bm, mat in (("TugHull", hull, steel("LaBargeHull", (0.030, 0.030, 0.032), 0.55)), ("TugRed", red, site.paint("LaTugRed", (0.36, 0.030, 0.022), 0.4, 0.0)),
                          ("TugWhite", wht, site.paint("LaTugWhite", (0.74, 0.73, 0.70), 0.4, 0.0)), ("TugDark", dark, steel()),
                          ("TugGlass", glass, steel("LaGlass", (0.010, 0.012, 0.016), 0.12)), ("TugLamps", lamps, white_glow())):
        put(name, bm, mat).parent = root
    return root


def white_glow():
    return glow("LaRoadLamp", (1.0, 0.93, 0.82), 8.0)


def build_carrier(kind):
    """A vehicle on its side over two sets of wheeled carriers, tail toward local -x. Local z 0 is the ground, x 0 the tail.
    Returns the root and its wheels."""
    root = empty("Rollout_" + kind, (0, 0, 0))
    lie = empty("Lying", (0, 0, AXIS))
    lie.parent, lie.rotation_euler = root, (0.0, math.pi / 2, 0.0)
    if kind == "booster":
        body, stands = ss.build_booster(base=(0, 0, 0), fin_angles_deg=f.FIN_ANGLES_DEG), (3.6, 58.0)
    else:
        body, stands = ss.build_ship(base=(0, 0, 0)), (20.0, 48.0)
    body.parent = lie
    body.rotation_euler.z = math.pi / 2 if kind == "booster" else 0.0      # the ship's flaps lie level
    for o in body.children_recursive:                                  # they travel without engines and grid fins
        if any(k in o.name for k in ("Bells", "Engines", "GridFin")):
            o.hide_render = True
    if kind == "booster":                                              # the bare engine mounts on its thrust dome
        mounts = bmesh.new()
        for e in ss.booster_layout():
            for k in range(12):
                a, b = 2 * math.pi * k / 12, 2 * math.pi * (k + 1) / 12
                ss.beam(mounts, (e[0] + 0.42 * math.cos(a), e[1] + 0.42 * math.sin(a), 0.9), (e[0] + 0.42 * math.cos(b), e[1] + 0.42 * math.sin(b), 0.9), 0.13)
            tube(mounts, (e[0], e[1], 0.95), (e[0], e[1], 2.6), 0.36, 12)
        put("EngineMounts", mounts, steel("LaMounts", (0.16, 0.15, 0.14), 0.4)).parent = body
    dark, deck, tyre, cab = (bmesh.new() for _ in range(4))
    wheel = bmesh.new()
    tube(wheel, (0, -0.55, 0), (0, 0.55, 0), 0.42, 16)
    wheel_mesh, wheels = put("Wheel", wheel, matt("LaTyre", (0.012, 0.012, 0.013), 0.9)), []
    for x in stands:
        for s in (-1, 1):
            ss.box(deck, (x, s * 2.3, 1.12), (16.8, 2.43, 0.46))
            for i in range(12):
                for e in (-0.62, 0.62):
                    w = bpy.data.objects.new("Wheel", wheel_mesh.data)
                    w.location, w.parent = (x - 7.7 + 1.4 * i, s * 2.3 + e, 0.42), root
                    bpy.context.collection.objects.link(w)
                    wheels.append(w)
                tube(tyre, (x - 7.7 + 1.4 * i, s * 2.3, 0.45), (x - 7.7 + 1.4 * i, s * 2.3, 1.0), 0.16, 8)
            bar(dark, (x, s * 2.0, 1.9), (x, s * 5.6, AXIS + 1.6), 0.9, 0.55)                             # the cradle's arms
            bar(dark, (x + 1.4, s * 2.0, 1.9), (x + 1.4, s * 5.6, AXIS + 1.6), 0.9, 0.55)
            bar(dark, (x + 0.7, s * 4.5, AXIS + 1.4), (x + 0.7, s * 6.2, AXIS + 1.4), 0.5, 0.5)
        ss.box(dark, (x + 0.7, 0, 1.75), (4.4, 7.6, 0.75))
        for k in range(9):                                             # the saddle under the hull
            a, b = (math.radians(-150 + 15 * j) for j in (k - 0.0, k + 1.0))
            if k < 8:
                bar(dark, (x + 0.7, 4.75 * math.cos(a), AXIS + 4.75 * math.sin(a)), (x + 0.7, 4.75 * math.cos(b), AXIS + 4.75 * math.sin(b)), 1.8, 0.35)
        ss.box(cab, (x + 9.6, 2.3, 1.25), (2.4, 2.3, 1.1))
        ss.box(cab, (x + 9.6, -2.3, 1.25), (2.4, 2.3, 1.1))
    lights = bmesh.new()
    for x in stands:
        for s in (-1, 1):
            for i in range(6):
                ss.box(lights, (x - 7.0 + 2.8 * i, s * 3.55, 0.92), (0.8, 0.05, 0.06))
    wheel_mesh.hide_render = True
    for name, bm, mat in (("CradleBlack", dark, steel("LaCradle", (0.012, 0.012, 0.012), 0.42)), ("CarrierDeck", deck, steel("LaUnits", (0.030, 0.030, 0.032), 0.5)),
                          ("CarrierLegs", tyre, steel()), ("CarrierPack", cab, site.paint("LaPack", (0.48, 0.50, 0.52), 0.45, 0.3)), ("CarrierLights", lights, white_glow())):
        put(name, bm, mat).parent = root
    return root, wheels


def build_wharf(pads=True):
    """The site, the channel cut through the marsh, and the paved wharf along it. Returns the site's pads."""
    out = la.build_site()
    x0, x1 = BAYOU
    for name in ("Land", "Bank", "Foam"):
        me = bpy.data.objects[name].data
        bm = bmesh.new()
        bm.from_mesh(me)
        cut = lambda x: bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(x, 0, 0), plane_no=(1, 0, 0))
        cut(x0), cut(x1)
        bmesh.ops.delete(bm, geom=[p for p in bm.faces if x0 < p.calc_center_median().x < x1], context="FACES")
        bm.to_mesh(me)
        bm.free()
    more = bmesh.new()                                                  # the Gulf's sheet ends 3 km inland; carry it up the channel
    more.faces.new([more.verts.new(v) for v in ((x0, 3000, la.SEA), (x1, 3000, la.SEA), (x1, 75000, la.SEA), (x0, 75000, la.SEA))])
    put("Channel", more, bpy.data.materials["LaGulf"])
    red = bpy.data.materials["LaBank"]
    mouth = -430.0
    sweep("ChannelBankE", [(x1, mouth), (x1, 60000.0)], [(5, -2.4), (0, 0.1), (-10, 0.45), (-26, 0.05)], red)
    sweep("ChannelBankW", [(x0, YARD[2]), (x0, 60000.0)], [(26, 0.05), (10, 0.45), (0, 0.1), (-5, -2.4)], red)
    sweep("ChannelBankS", [(x0, mouth), (x0, YARD[1])], [(26, 0.05), (10, 0.45), (0, 0.1), (-5, -2.4)], red)

    xw, ya, yb = YARD
    pave, wall, dark, line = (bmesh.new() for _ in range(4))
    slab(pave, xw, x0 - 1.2, ya, yb, -0.5, QUAY)
    slab(wall, x0 - 1.2, x0, ya, yb, -6.0, QUAY + 0.02)
    for i in range(int((yb - ya) / 1.6)):                               # sheet piles
        ss.box(dark, (x0 + (0.18 if i % 2 else 0.02), ya + 0.8 + 1.6 * i, -2.2), (0.36, 1.15, 5.6))
    for i in range(int((yb - ya) / 24.0)):
        y = ya + 12.0 + 24.0 * i
        if min(abs(y - b) for b in BERTHS) > 14.0:
            tube(dark, (x0 - 0.7, y, QUAY), (x0 - 0.7, y, QUAY + 0.7), 0.25, 8)
            tube(dark, (x0 + 0.5, y, -1.2), (x0 + 0.5, y, 1.7), 0.5, 10)
    for b in BERTHS:                                                    # a steel ramp plate from the wharf to the barge
        ss.box(dark, (x0 + 0.4, b, QUAY + 0.03), (4.0, 17.0, 0.07))
        for s in (-1, 1):
            ss.box(line, ((xw + x0) / 2, b + s * 9.0, QUAY + 0.02), (x0 - xw - 14.0, 0.25, 0.012))
    put("WharfPaving", pave, site.weathered("LaWharf", (0.135, 0.130, 0.122), stain=(0.06, 0.055, 0.05), amount=0.6, scale=0.05))
    put("WharfWall", wall, la.concrete())
    put("WharfSteel", dark, steel())
    put("WharfLines", line, matt("LaLine", (0.52, 0.40, 0.08), 0.8))

    sheds, trim = bmesh.new(), bmesh.new()                              # warehouses and stacked parts along the back of the yard
    for y, l, w, h in ((-240, 110, 60, 17), (520, 130, 70, 20), (670, 100, 60, 15)):
        slab(sheds, xw + 20, xw + 20 + w, y - l / 2, y + l / 2, QUAY, QUAY + h)
        for k in range(int(l / 26)):
            ss.box(trim, (xw + 20 + w + 0.1, y - l / 2 + 15 + 26 * k, QUAY + 5.0), (0.3, 9.0, 10.0))
    rnd = random.Random(8)
    for i in range(26):
        x, y = xw + rnd.uniform(110, 230), rnd.choice((rnd.uniform(-310, -60), rnd.uniform(440, 720)))
        ss.box(trim if i % 2 else sheds, (x, y, QUAY + 1.3), (6.1 * rnd.choice((1, 2)), 2.44, 2.6))
    put("WharfSheds", sheds, site.weathered("LaShed", (0.33, 0.33, 0.33), stain=(0.18, 0.16, 0.14), amount=0.3, scale=0.08))
    put("WharfTrim", trim, steel("LaShedDoor", (0.05, 0.055, 0.065), 0.55))

    posts, lamps, spots = bmesh.new(), bmesh.new(), []
    for x in (xw + 100.0, x0 - 60.0):
        for i in range(11):
            y = ya + 40.0 + 100.0 * i
            if min(abs(y - b) for b in BERTHS) < 13.0:
                y += 26.0
            tube(posts, (x, y, QUAY), (x, y, QUAY + 22.0), 0.22, 8)
            for s in (-1, 1):
                ss.box(lamps, (x, y + s * 0.9, QUAY + 22.2), (0.9, 1.1, 0.35))
            if x < x0 - 100.0 or min(abs(y - b) for b in BERTHS) > 90.0:
                spots.append((x, y, QUAY + 0.05, 42.0, 42.0, 0.0))
    put("WharfPosts", posts, steel())
    put("WharfLamps", lamps, white_glow())
    la.pools("WharfPools", spots)
    sweep("WharfRoad", la.curve([(xw + 2, 200.0), (xw - 500, 200.0), (17200.0, 1300.0)]), [(13, 1.75), (0, 1.85), (-13, 1.75), (-26, 0.05)], matt("LaRoad", (0.036, 0.034, 0.033), 0.85))
    return out
