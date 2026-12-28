"""Starbase Pad 2 for the Flight 16 film: the tower, chopsticks, ship quick disconnect arm, booster quick disconnect
hoods, hold-down clamps, deluge and the two tank farms.

The structures follow the Pad 2 model video Ram supplied (Dec 25, 2026); the farms, the ground plan and the way the
deluge spreads follow the drone views in SpaceX's "Critical Path" (69 s, 388 s, 459 s and 1321 s). Sizes are read off
those pictures against the 9 m booster, so they are game assumptions, not drawings.

Ground plan, in world metres: the mount is at the origin, the tower behind it at +y with one corner facing the mount,
so its faces lie along and across the flame trench. The carriage and chopsticks wrap that corner. The ship arm hinges
on the corner to the left. The farms stand to the right, along the road.
"""
from __future__ import annotations

import math
import random

import bmesh
import bpy
from mathutils import Matrix, Vector

import flight16_exhaust as exhaust
import flight16_sky as sky
import starship_scene as ss

CREAM = (0.60, 0.57, 0.50)            # the tower's columns and braces
RAIL_RED = (0.15, 0.030, 0.022)       # the dark red strips down each column
ARM_STEEL = (0.055, 0.050, 0.047)     # chopsticks and carriage: near-black brown tubes
YAW = math.radians(45.0)              # the tower stands corner-on to the mount
BASE_TOP = 20.0                       # top of the tower's concrete base, level with the mount's deck
BAY = 5.5                             # height of one bay
CLAD_TO = 0.52                        # the two pad-side faces are clad this far up the tower
CARRIAGE_H = 17.0                     # from the arms' top chord down to the foot of the carriage
HINGE = (2.6, 1.7)                    # each arm's hinge: out from the centreline, and in front of the corner column
ARMS_OPEN_DEG = 42.0
SKIRT_UP = 2.0                        # the booster's skirt, where the clamps grip, above its engines' lips
QD_DRAW, QD_DRAW_SHARE = 1.3, 0.22     # the ship plate draws back this far before the arm swings, in this share of the move
QD_SWING_DEG = 66.0                   # the ship arm swings this far aside, parallel with the tower's face
FARM_AT, FARM_YAW = (21.0, 36.0), math.radians(-15.0)   # near end of the deluge farm's blast wall, and its heading


# --- Helpers ----------------------------------------------------------------------------------------------------------
def tube(bm, a, b, r, segs=12):
    a, b = Vector(a), Vector(b)
    d = b - a
    if d.length < 1e-6:
        return
    m = Matrix.Translation((a + b) / 2) @ d.normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=segs, radius1=r, radius2=r, depth=d.length, matrix=m)


def bar(bm, a, b, w, h):
    """A flat member from a to b, w wide across and h thick."""
    a, b = Vector(a), Vector(b)
    d = b - a
    m = Matrix.Translation((a + b) / 2) @ d.normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()
    bmesh.ops.create_cube(bm, size=1.0, matrix=m @ Matrix.Diagonal((w, h, d.length, 1.0)))


def hull(bm, pts):
    vs = [bm.verts.new(p) for p in pts]
    res = bmesh.ops.convex_hull(bm, input=vs)
    bmesh.ops.delete(bm, geom=list({v for v in res["geom_interior"] if isinstance(v, bmesh.types.BMVert)}),
                     context="VERTS")


def rails(bm, pts, up=1.1, every=2.0, w=0.06):
    """A handrail along a line of points."""
    for a, b in zip(pts, pts[1:]):
        a, b = Vector(a), Vector(b)
        n = max(1, int((b - a).length / every))
        for h in (up, up * 0.55):
            ss.beam(bm, a + Vector((0, 0, h)), b + Vector((0, 0, h)), w)
        for i in range(n + 1):
            p = a.lerp(b, i / n)
            ss.beam(bm, p, p + Vector((0, 0, up)), w)


def put(name, bm, mat, m=None, smooth=False):
    if m is not None:
        bmesh.ops.transform(bm, matrix=m, verts=bm.verts[:])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    ob = ss.new_obj(name, bm, mat, smooth=False)
    if smooth:                                              # round the tubes, keep the plates' edges
        for p in ob.data.polygons:
            p.use_smooth = len(p.vertices) == 4 and p.area < 40.0
        ss.setp(ob.data, "use_auto_smooth", True)
    return ob


def empty(name, at):
    o = bpy.data.objects.new(name, None)
    o.location = at
    bpy.context.collection.objects.link(o)
    return o


def paint(name, c, rough=0.55, metal=0.15):
    return ss.mat_metal(name, c, rough, metal, 0.08)


def weathered(name, c, stain=(0.28, 0.17, 0.09), amount=0.5, scale=0.35):
    """Painted steel or concrete with streaks of rust or soot running down it."""
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.node_tree.nodes.clear()
    g = sky._G(m.node_tree)
    p = g.node("ShaderNodeNewGeometry").outputs["Position"]
    mp = g.node("ShaderNodeMapping", Vector=p, Scale=(scale * 3.0, scale * 3.0, scale * 0.35))
    streak = g.smooth(g.noise(mp.outputs[0], 1.0, 7.0, 0.65), 0.48, 0.75, 0.0, amount)
    tone = g.smooth(g.noise(p, scale, 6.0, 0.6), 0.3, 0.7, 0.86, 1.08)
    b = g.node("ShaderNodeBsdfPrincipled", Roughness=0.7)
    g.put(b.inputs["Base Color"], g.scale_rgb(g.mix(streak, c, stain), tone))
    g.nt.links.new(b.outputs[0], g.node("ShaderNodeOutputMaterial").inputs["Surface"])
    return m


# --- Tower --------------------------------------------------------------------------------------------------------------
def tower_frame(tower):
    return Matrix.Translation((*tower["pos"], 0.0)) @ Matrix.Rotation(YAW, 4, "Z")


def corner_y(tower):
    """World y of the tower corner that faces the mount."""
    return tower["pos"][1] - tower["w"] / math.sqrt(2.0)


def build_tower(tower, grade, crown_h, lights=True):
    m = tower_frame(tower)
    hw, top = tower["w"] / 2, tower["h"]
    inner = hw - 0.75                                     # column centres
    cols = [(-inner, -inner), (inner, -inner), (inner, inner), (-inner, inner)]      # 0 faces the mount
    legs, red, steel, dark, stair, glow, base, door = (bmesh.new() for _ in range(8))
    clad = [bmesh.new() for _ in range(3)]
    rnd = random.Random(5)
    z0 = BASE_TOP
    for x, y in cols:
        ss.box(legs, (x, y, (z0 + top) / 2), (1.5, 1.5, top - z0))
        sx, sy = math.copysign(1, x), math.copysign(1, y)
        ss.box(red, (x - sx * 0.52, y + sy * 0.76, (z0 + top) / 2), (0.42, 0.10, top - z0))       # guide strips
        ss.box(red, (x + sx * 0.76, y - sy * 0.52, (z0 + top) / 2), (0.10, 0.42, top - z0))
    n = int(round((top - z0) / BAY))
    bay = (top - z0) / n
    for k in range(n):
        lo, hi = z0 + k * bay, z0 + (k + 1) * bay
        for i in range(4):
            a, b = Vector((*cols[i], 0)), Vector((*cols[(i + 1) % 4], 0))
            d = (b - a).normalized()
            nrm = Vector((d.y, -d.x, 0))
            mid, half = (a + b) / 2, (b - a).length / 2 - 0.7
            up = Vector((0, 0, 1))
            at = lambda u, z, o=0.35: mid + d * u + nrm * o + up * z  # noqa: E731
            for s in (-1, 1):                              # girder: two flanges with stiffeners between, as a ladder
                bar(steel, at(-half, lo + s * 0.36), at(half, lo + s * 0.36), 0.16, 0.5)
            for j in range(9):
                u = -half + 2 * half * (j + 0.5) / 9
                ss.beam(steel, at(u, lo - 0.34), at(u, lo + 0.34), 0.14)
            hull(steel, [at(u, z, o) for o in (0.25, 0.55) for (u, z) in      # the plate where the V meets the girder
                         ((-0.95, lo + 0.4), (0.95, lo + 0.4), (1.45, lo + 1.5), (-1.45, lo + 1.5))])
            for s in (-1, 1):                              # the V
                bar(steel, at(s * 1.0, lo + 1.15), at(s * (half - 0.1), hi - 1.25), 0.34, 0.62)
                hull(steel, [at(s * u, z, o) for o in (0.28, 0.52) for (u, z) in
                             ((half + 0.1, hi - 0.4), (half + 0.1, hi - 2.1), (half - 0.9, hi - 1.5), (half - 0.5, hi - 0.4))])
            # Cladding on the two pad-side faces, a ragged edge where it stops.
            if i in (0, 3) and lo < z0 + CLAD_TO * (top - z0) + 0.1:
                left = (z0 + CLAD_TO * (top - z0) - lo) / bay
                cut = 0.0 if left > 4 else rnd.choice((0.0, 0.35, 0.5))
                u0 = -half if i == 0 else -half + 2 * half * cut
                u1 = half - 2 * half * cut if i == 0 else half
                for j in range(4):                         # four planks a panel, each a slightly different grey
                    ua, ub = u0 + (u1 - u0) * j / 4, u0 + (u1 - u0) * (j + 1) / 4
                    c = at((ua + ub) / 2, (lo + hi) / 2, 0.72)
                    ss.box(clad[rnd.randrange(3)], c, (abs(d.x) * (ub - ua - 0.03) + abs(nrm.x) * 0.12,
                                                       abs(d.y) * (ub - ua - 0.03) + abs(nrm.y) * 0.12, bay - 0.12))
        # Inside: a grated floor round an open well, plan bracing, a stair flight and its rail, pipe clips.
        w = inner - 0.9
        for s in (-1, 1):
            ss.box(dark, (0, s * (w - 0.8), lo + 0.45), (2 * w, 1.7, 0.10))
            ss.box(dark, (s * (w - 0.8), 0, lo + 0.45), (1.7, 2 * w - 3.4, 0.10))
        rails(stair, [(-w + 1.7, -w + 1.7, lo + 0.5), (w - 1.7, -w + 1.7, lo + 0.5), (w - 1.7, w - 1.7, lo + 0.5),
                      (-w + 1.7, w - 1.7, lo + 0.5), (-w + 1.7, -w + 1.7, lo + 0.5)], w=0.07)
        s = 1 if k % 2 else -1
        for dy in (-0.55, 0.55):
            ss.beam(stair, (-s * 2.4, 1.6 + dy, lo + 0.5), (s * 2.4, 1.6 + dy, hi + 0.4), 0.22)
            ss.beam(stair, (-s * 2.4, 1.6 + dy, lo + 1.5), (s * 2.4, 1.6 + dy, hi + 1.4), 0.08)
        for q in range(10):
            f = (q + 0.5) / 10
            ss.box(stair, (-s * 2.4 + s * 4.8 * f, 1.6, lo + 0.5 + (bay - 0.1) * f), (0.32, 1.1, 0.05))
        ss.beam(dark, (*cols[0], lo), (*cols[2], lo), 0.3)
        if lights and k % 2:
            ss.box(glow, (w - 1.0, 0.0, hi - 0.35), (0.7, 0.22, 0.12))
            ss.box(glow, (-w + 1.0, 0.0, hi - 0.35), (0.7, 0.22, 0.12))
    for dx, r in ((-2.9, 0.28), (-2.1, 0.28), (-1.3, 0.18), (2.6, 0.35)):       # propellant and gas lines up the well
        tube(dark, (dx, -1.9, z0), (dx, -1.9, top), r)
    for s in (-1, 1):                                                          # lift guides on the back face
        ss.beam(red, (s * 1.3 + 0.0, inner - 2.0, z0), (s * 1.3, inner - 2.0, top), 0.22)

    # Crown: a railed roof over the open frame, and on the pad side ribbed walls running out from the two side columns
    # to a blunt point over the corner toward the mount (S43/B23 on Pad 2, Dec 2026).
    o, e = hw + 0.5, hw + 5.2
    plan = [(o, o), (-o, o), (-e, -e + 4.2), (-e + 4.2, -e), (o, -o)]
    c0, c1 = top - crown_h, top + 1.0
    crown, trim = bmesh.new(), bmesh.new()
    for (xa, ya), (xb, yb) in zip(plan, plan[1:] + plan[:1]):
        L = math.hypot(xb - xa, yb - ya)
        if (xa, ya) == (o, o) or (xb, yb) == (o, o):       # the two back faces stay open
            ss.beam(trim, (xa, ya, c1), (xb, yb, c1), 0.7)
            rails(trim, [(xa, ya, c1 + 0.2), (xb, yb, c1 + 0.2)], 1.2, 1.8, 0.08)
            continue
        q = [crown.verts.new(p) for p in ((xa, ya, c0), (xb, yb, c0), (xb, yb, c1), (xa, ya, c1))]
        crown.faces.new(q)
        ox, oy = (yb - ya) / L, -(xb - xa) / L
        if ox * (xa + xb) + oy * (ya + yb) < 0:
            ox, oy = -ox, -oy
        for j in range(int(L / 0.62) + 1):
            f = min(1.0, j * 0.62 / L)
            px, py = xa + (xb - xa) * f + ox * 0.08, ya + (yb - ya) * f + oy * 0.08
            ss.beam(crown, (px, py, c0 + 0.1), (px, py, c1 - 0.1), 0.17)
        for z in (c0, c1):
            ss.beam(trim, (xa, ya, z), (xb, yb, z), 0.45)
        rails(trim, [(xa, ya, c1 + 0.2), (xb, yb, c1 + 0.2)], 1.2, 1.8, 0.08)
    crown.faces.new([crown.verts.new((x, y, c1)) for x, y in plan])
    for poly in (((-o, o), (-e, -e + 4.2), (-o, -o)), ((-e, -e + 4.2), (-e + 4.2, -e), (-o, -o)), ((-e + 4.2, -e), (o, -o), (-o, -o))):
        crown.faces.new([crown.verts.new((x, y, c0 + 0.02)) for x, y in poly])          # the overhang's floor
    for f in (0.2, 0.4, 0.6, 0.8, 0.97):                   # beams under it
        ss.beam(trim, (-o, o - 2 * o * f, c0 - 0.2), (-o - (e - o) * f, o - (o + e - 4.2) * f, c0 - 0.2), 0.3)
        ss.beam(trim, (o - 2 * o * f, -o, c0 - 0.2), (o - (o + e - 4.2) * f, -o - (e - o) * f, c0 - 0.2), 0.3)
    ss.beam(trim, (-inner, -inner, c0 - 0.4), (-e + 2.4, -e + 2.4, c0 - 0.3), 0.7)
    ss.beam(dark, (o - 2, o - 2, c1), (o - 2, o - 2, c1 + 9.0), 0.25)               # lightning mast

    # The concrete base, level with the mount's deck: shoulders sloping out on the two back sides, with doorways.
    f0, f1, b0 = -hw - 1.0, hw + 5.0, hw + 1.0
    hull(base, [(x, y, z) for (z, k) in ((grade - 0.3, f1), (z0 - 5.5, f1), (z0, b0)) for x in (f0, k) for y in (f0, k)])
    ss.box(base, (0, 0, z0 + 0.1), (2 * hw + 2.4, 2 * hw + 2.4, 0.5))
    for x, y, a, b in ((f1, -1.0, 0.5, 5.0), (0.5, f1, 6.5, 0.5), (f1, 6.0, 0.5, 3.0)):
        ss.box(door, (x - 0.1, y, grade + 2.6), (a, b, 5.0))
        ss.box(base, (x, y, grade + 5.4), (a + 0.8, b + 0.8, 0.4))

    cream = weathered("TowerCream", CREAM, amount=0.35)
    objs = [put("TowerLegs", legs, cream, m), put("Tower", steel, cream, m),
            put("TowerRails", red, paint("TowerRed", RAIL_RED), m),
            put("TowerInside", dark, paint("TowerDark", (0.10, 0.10, 0.105), 0.6, 0.4), m),
            put("TowerStairs", stair, paint("StairSteel", (0.36, 0.38, 0.38), 0.5, 0.5), m),
            put("TowerCrown", crown, weathered("CrownPale", (0.62, 0.65, 0.65), (0.30, 0.31, 0.30), 0.5), m),
            put("TowerCrownTrim", trim, paint("CrownTrim", (0.33, 0.35, 0.35), 0.5, 0.4), m),
            put("TowerBase", base, weathered("TowerConcrete", (0.52, 0.48, 0.40), (0.22, 0.18, 0.13), 0.45), m),
            put("TowerDoors", door, paint("DoorShade", (0.02, 0.02, 0.022), 0.9, 0.0), m),
            put("TowerGlow", glow, ss.mat_emit("StairLight", (1.0, 0.93, 0.80), 14), m)]
    for i, bm in enumerate(clad):
        g = (0.44, 0.50, 0.56)[i]
        objs.append(put(f"TowerClad{i}", bm, weathered(f"CladGrey{i}", (g, g * 1.02, g * 1.01), (0.25, 0.22, 0.18), 0.45), m))
    if lights:
        rb = bmesh.new()
        for zb in (60.0, 100.0, top + 2.4):
            for x, y in cols:
                ss.box(rb, (x * 1.13, y * 1.13, zb), (0.35, 0.35, 0.35))
        objs.append(put("Beacons", rb, ss.mat_emit("Beacon", (1.0, 0.05, 0.02), 12), m))
    return objs


# --- Chopsticks ----------------------------------------------------------------------------------------------------------
def build_arms(tower, arm_z, arm_x, arm_half, chord_up, rail_top, sled_h, tip_y, crown_z, fin_y=0.0):
    """The carriage and both chopsticks. The arms are built shut, each under its own hinge, so set_arms can swing them.
    Each arm: two upper tubes kinked outward from the hinge, one heavy lower tube running level from the tip and then
    slanting down to the carriage's foot, a zigzag of tubes between, the long landing rail on sprung legs along the
    inner tube, a walkway along the outer one, and a stabiliser hanging under the tip."""
    m = tower_frame(tower)
    cy, hw = corner_y(tower), tower["w"] / 2
    zt, zb = arm_z + chord_up, arm_z + chord_up - CARRIAGE_H
    steel = paint("ChopstickSteel", ARM_STEEL, 0.42, 0.55)
    grey = paint("WalkwayGrey", (0.30, 0.31, 0.31), 0.5, 0.5)

    ring, walk = bmesh.new(), bmesh.new()
    r0, r1 = hw + 0.7, hw + 2.3
    for z in (zt, zb):                                     # two walkway trusses wrapping the tower, corners cut off
        for rr in (r0, r1):
            c = rr * 0.72
            loop = [(rr, -c), (rr, c), (c, rr), (-c, rr), (-rr, c), (-rr, -c), (-c, -rr), (c, -rr)]
            for (xa, ya), (xb, yb) in zip(loop, loop[1:] + loop[:1]):
                for dz in (0.0, -1.5):
                    ss.beam(ring, (xa, ya, z + dz), (xb, yb, z + dz), 0.26)
                n = max(1, int(math.hypot(xb - xa, yb - ya) / 1.6))
                for j in range(n):
                    pa = Vector((xa, ya, z)).lerp(Vector((xb, yb, z)), j / n)
                    pb = Vector((xa, ya, z)).lerp(Vector((xb, yb, z)), (j + 1) / n)
                    ss.beam(ring, pa, pb - Vector((0, 0, 1.5)), 0.12)
                    ss.beam(ring, pb, pb - Vector((0, 0, 1.5)), 0.12)
            if rr == r1:
                rails(walk, [(x, y, z + 0.1) for x, y in loop + loop[:1]], w=0.07)
        for (xa, ya), (xb, yb) in (((-r1, -r0), (r1, -r0)), ((-r1, r0), (r1, r0)), ((-r0, -r1), (-r0, r1)), ((r0, -r1), (r0, r1))):
            ss.box(walk, ((xa + xb) / 2, (ya + yb) / 2, z + 0.05), (abs(xb - xa) * 0.75 + 1.3, abs(yb - ya) * 0.75 + 1.3, 0.08))
    objs = [put("CarriageRings", ring, steel, m), put("CarriageWalks", walk, grey, m)]
    post = bmesh.new()                                      # the hinge posts, gathered to a point at the carriage's foot
    foot = Vector((0.0, cy - 1.2, zb))
    for s in (-1, 1):
        h = Vector((s * HINGE[0], cy - HINGE[1], zt))
        tube(post, h + Vector((0, 0, 0.8)), h - Vector((0, 0, 3.0)), 0.55)
        for dx, dy in ((0.0, 0.0), (-0.9, 0.9), (0.9, 0.9)):
            tube(post, h + Vector((dx, dy, -0.3)), foot + Vector((s * 0.7 + dx * 0.4, dy * 0.6, 0.0)), 0.28)
        tube(post, h, Vector((s * 0.5, cy + 0.4, zt)), 0.42)
        tube(post, h, Vector((s * (hw * 0.95), cy + hw * 0.62, zt)), 0.38)
        tube(post, foot + Vector((s * 0.6, 0, 0)), Vector((s * (hw * 0.95), cy + hw * 0.62, zb)), 0.34)
    tube(post, foot - Vector((0, 0, 0.8)), foot + Vector((0, 0, 1.2)), 0.8)
    tube(post, (-HINGE[0], cy - HINGE[1], zt), (HINGE[0], cy - HINGE[1], zt), 0.42)
    # The hoist: a sheave block on the carriage, and its cables up to the crown.
    ss.box(post, (0, cy - 1.7, zt + 1.6), (1.6, 1.4, 3.0))
    tube(post, (-0.95, cy - 1.7, zt + 4.2), (0.95, cy - 1.7, zt + 4.2), 1.5, 24)
    for i in range(8):
        x = -0.8 + 1.6 * i / 7
        for dy in (-1.0, 0.7):
            ss.beam(post, (x, cy - 1.7 + dy, zt + 4.2), (x, cy - 1.7 + dy * 0.7, crown_z), 0.06)
    objs.append(put("Carriage", post, steel, smooth=True))

    arms = []
    for s in (-1, 1):
        h = Vector((s * HINGE[0], cy - HINGE[1], 0.0))
        t_, w_, r_ = bmesh.new(), bmesh.new(), bmesh.new()
        xi, xo, xl = s * (arm_x - arm_half), s * (arm_x + arm_half + 1.0), s * (arm_x + 0.35)
        y1, tip = cy - 6.6, tip_y
        zc, zl = zt - 0.45, zt - 6.6                       # the upper tubes sit under the rail; the lower tube
        up_i = [Vector((h.x, h.y, zc)), Vector((xi, y1, zc)), Vector((xi, tip + 1.6, zc))]
        up_o = [Vector((h.x + s * 0.9, h.y + 0.5, zc)), Vector((xo, y1 + 0.6, zc)), Vector((xo, tip + 1.9, zc))]
        knee = Vector((xl, cy - 10.8, zl))
        low = [Vector((s * 0.9, cy - 1.4, zb + 0.4)), knee, Vector((xl, tip + 1.2, zl))]
        for pts, r in ((up_i, 0.42), (up_o, 0.38), (low, 0.52)):
            for a, b in zip(pts, pts[1:]):
                tube(t_, a, b, r, 16)
            for p in pts[1:-1]:
                bmesh.ops.create_uvsphere(t_, u_segments=16, v_segments=8, radius=r * 1.04, matrix=Matrix.Translation(p))
        ys = [knee.y + (low[2].y + 0.8 - knee.y) * i / 3 for i in range(4)]
        for i, y in enumerate(ys):
            b = Vector((xl, y, zl))
            for x in (xi, xo):
                tube(t_, b, (x, y, zc), 0.27)
                if i < 3:
                    tube(t_, (x, y, zc), (xl, ys[i + 1], zl), 0.24)
            tube(t_, (xi, y, zc), (xo, y, zc), 0.2)
            if i < 3:
                tube(t_, (xi, y, zc), (xo, ys[i + 1], zc), 0.13)
        for x, dy in ((xi, 0.0), (xo, 0.6)):                # the long struts from the kink down to the carriage's foot
            tube(t_, (x, y1 + dy, zc), low[0] + Vector((s * 0.5, 0, 0.6)), 0.33)
            tube(t_, (x, y1 + dy, zc), low[0].lerp(knee, 0.93), 0.24)
            tube(t_, (x, y1 + dy, zc), low[0].lerp(knee, 0.5), 0.22)
        tube(t_, up_i[0].lerp(up_i[1], 0.5), low[0] + Vector((0, 0, 1.5)), 0.3)
        # The landing rail, after SpaceX's camera over the Flight 15 ship catch: a long flat-topped steel beam with a pad
        # along it and a channel hanging on the vehicle's side. It rides on pairs of hydraulic cylinders beside the inner
        # tube, so it sinks under the load and takes the shock (set_rails), and a tapered link holds its tower end.
        ra, rb_, top = cy - 9.3, tip + 2.6, arm_z + rail_top
        g_, p_, c_, k_ = (bmesh.new() for _ in range(4))       # the beam, its pad, the bright piston rods, the link
        mid, run = (ra + rb_) / 2, ra - rb_
        ss.box(g_, (xi, mid, top - 0.34), (0.90, run, 0.42))
        ss.box(p_, (xi, mid, top - 0.065), (0.66, run - 0.3, 0.13))
        ss.box(g_, (xi - s * 0.47, mid, top - 0.72), (0.05, run - 0.2, 0.80))               # the channel and its two lips
        for z in (top - 0.36, top - 1.10):
            ss.box(g_, (xi - s * 0.40, mid, z), (0.16, run - 0.2, 0.05))
        for q in (0.10, 0.36, 0.64, 0.90):
            y = rb_ + run * q
            ss.box(t_, (xi + s * 0.30, y, zc - 0.55), (0.9, 1.5, 0.30))                     # brackets on the inner tube
            ss.box(t_, (xi + s * 0.30, y, zc - 1.55), (0.9, 1.5, 0.22))
            for dy in (-0.42, 0.42):
                tube(t_, (xi + s * 0.62, y + dy, zc - 2.0), (xi + s * 0.62, y + dy, zc + 0.42), 0.19, 20)
                tube(t_, (xi + s * 0.62, y + dy, zc + 0.36), (xi + s * 0.62, y + dy, zc + 0.46), 0.235, 20)
                tube(c_, (xi + s * 0.62, y + dy, zc - 0.4), (xi + s * 0.62, y + dy, top - 0.50), 0.115, 20)
            ss.box(g_, (xi + s * 0.52, y, top - 0.50), (0.46, 1.3, 0.14))
        for y in (ra - 0.5, mid, rb_ + 0.5):                    # guides the rail slides in
            ss.box(t_, (xi + s * 0.52, y, zc + 0.30), (0.10, 0.5, 1.5))
        link = Vector((xi, ra + 3.6, zc + 0.75))                # the link's pin on the arm; the link itself is built round it
        hull(k_, [(x * w, y, z) for y, w, zs in ((0.0, 0.16, (-0.22, 0.14)), (-1.6, 0.26, (-0.3, 0.32)), (-3.5, 0.36, (0.50, 0.92)))
                  for x in (-1, 1) for z in zs])
        ss.box(t_, (link.x, link.y, link.z - 0.35), (0.7, 0.5, 0.9))
        ss.box(r_, (xi + s * 0.1, tip + 1.1, zc + 0.05), (1.0, 2.4, 1.1))            # the box beyond the rail's end
        # Stabiliser under the tip.
        drop = Vector((xl, tip + 1.9, zl - 5.6))
        tube(t_, (xl, tip + 1.9, zl), drop + Vector((0, 0, 1.6)), 0.24)
        tube(t_, drop + Vector((0, 0, 1.9)), drop, 0.17)
        tube(t_, (xl, tip + 9.0, zl), drop, 0.17)
        bmesh.ops.create_uvsphere(t_, u_segments=10, v_segments=6, radius=0.34, matrix=Matrix.Translation(drop))
        # A grated walkway beside the rail, the pale ribbed run along its outer edge, rungs, ladder and camera masts.
        y_in, y_out = y1 - 0.5, tip + 2.0
        ss.box(w_, (xi + s * 1.50, (y_in + y_out) / 2, zc + 0.50), (1.20, y_in - y_out, 0.06))
        for x in (0.90, 2.10):
            ss.box(w_, (xi + s * x, (y_in + y_out) / 2, zc + 0.52), (0.06, y_in - y_out, 0.16))
        pale = bmesh.new()
        n = int((y_in - y_out) / 0.36)
        for q in range(n):
            y = y_out + (y_in - y_out) * (q + 0.5) / n
            ss.box(pale, (xi + s * 2.42, y, zc + 0.62), (0.52, 0.30, 0.26))
        ss.box(pale, (xi + s * 2.42, (y_in + y_out) / 2, zc + 0.60), (0.46, y_in - y_out, 0.22))
        n = int((y_in - y_out) / 0.9)
        for q in range(n + 1):
            y = y_out + (y_in - y_out) * q / n
            ss.box(w_, (xo, y, zc + 0.42), (0.9, 0.07, 0.05))
        rails(w_, [(xo + s * 0.45, y1, zc + 0.4), (xo + s * 0.45, tip + 2, zc + 0.4)], w=0.06)
        for y in (tip + 5.0, y1 - 1.5):
            ss.beam(w_, (xo, y, zc + 0.4), (xo, y, zc + 3.6), 0.12)
            for j in range(3):
                ss.box(w_, (xo, y - 0.15, zc + 2.4 + 0.5 * j), (0.45, 0.35, 0.3))
        for dx in (-0.25, 0.25):
            ss.beam(w_, (xo + dx, tip + 2.6, zl), (xo + dx, tip + 2.6, zc), 0.07)
        root = empty("ArmHinge", h)
        inv = Matrix.Translation(-h)
        parts = [put("Chopsticks", t_, steel, inv, True), put("ArmWalks", w_, grey, inv),
                 put("RailEnds", r_, paint("CatchRail", (0.085, 0.072, 0.062), 0.38, 0.6), inv),
                 put("ArmPaleRun", pale, weathered("ArmPale", (0.60, 0.53, 0.38), (0.36, 0.27, 0.16), 0.35, 0.8), inv)]
        slide = empty("RailSlide", (0, 0, 0))
        beam_ = paint("RailBeam", (0.150, 0.158, 0.172), 0.34, 0.75)
        moving = [put("CatchRails", g_, beam_, inv), put("RailPad", p_, paint("RailPad", (0.030, 0.030, 0.032), 0.6, 0.0), inv),
                  put("RailPistons", c_, paint("PistonRod", (0.72, 0.73, 0.75), 0.12, 1.0), inv, True)]
        lk = put("RailLink", k_, beam_)
        lk.location = link - h
        for p in moving:
            p.parent = slide
        for p in parts + [slide, lk]:
            p.parent = root
        parts += moving + [lk]
        root["slide"], root["link"] = slide.name, lk.name
        root["side"] = s
        arms.append(root)
        objs += parts
    set_arms(arms, 0.0)
    return arms, objs


def set_rails(arms, sink):
    """Push both landing rails `sink` metres down on their cylinders."""
    for r in arms:
        bpy.data.objects[r["slide"]].location.z = -sink
        bpy.data.objects[r["link"]].rotation_euler.x = math.asin(sink / 3.5)          # its far end goes down with the rail


def set_arms(arms, closure):
    for r in arms:
        r.rotation_euler.z = r["side"] * math.radians(ARMS_OPEN_DEG) * (1.0 - closure)


# --- Ship quick disconnect arm --------------------------------------------------------------------------------------------
def build_ship_qd(tower, z, hull_r):
    """The ship quick disconnect, with its walkway at z, after SpaceX's photos of Pad 2 (2026). A deep fixed truss of dark
    tubes stands along the tower's side face with white propellant pipes looping up it. The arm hinged on its end is as
    deep at the root and tapers underneath to a slim outer end, walkway on top, pipe runs and cabinets along its sides.
    On the outer end a carriage carries the plate, its hoses arching over to it. Returns the hinge; swing_qd works it."""
    m, hw = tower_frame(tower), tower["w"] / 2
    steel, pale, white = bmesh.new(), bmesh.new(), bmesh.new()
    x0, x1 = hw + 3.5, -hw - 1.0
    y0, y1 = hw + 0.9, hw + 3.9
    n, deep = 4, 9.0
    lows = [z - deep * (0.62 + 0.38 * min(1.0, i / 2)) for i in range(n + 1)]
    for y in (y0, y1):
        pts = [(Vector((x0 + (x1 - x0) * i / n, y, z)), Vector((x0 + (x1 - x0) * i / n, y, lows[i]))) for i in range(n + 1)]
        for i, (a, b) in enumerate(pts):
            tube(steel, a, b, 0.32 if i in (0, n) else 0.24)
            if i:
                tube(steel, pts[i - 1][0], a, 0.30)
                tube(steel, pts[i - 1][1], b, 0.30)
                tube(steel, *((pts[i - 1][0], b) if i % 2 else (pts[i - 1][1], a)), 0.24)
        tube(steel, pts[0][0].lerp(pts[0][1], 0.5), pts[n][0].lerp(pts[n][1], 0.62), 0.22)
    for i in range(n + 1):
        x = x0 + (x1 - x0) * i / n
        tube(steel, (x, y0, z), (x, y1, z), 0.16)
        tube(steel, (x, y0, lows[i]), (x, y1, lows[i]), 0.16)
        if i:
            tube(steel, (x - (x1 - x0) / n, y0, lows[i - 1]), (x, y1, lows[i]), 0.14)
    for x in (hw - 1.0, -hw + 1.0):                         # brackets back to the tower's columns
        tube(steel, (x, y1, z), (x, hw - 0.5, z), 0.34)
        tube(steel, (x, y0, z - 7.0), (x, hw - 0.5, z - 7.0), 0.34)
    ss.box(pale, ((x0 + x1) / 2, (y0 + y1) / 2, z + 0.35), (x0 - x1, y1 - y0 + 0.5, 0.18))
    rails(pale, [(x0, y1 + 0.2, z + 0.4), (x1, y1 + 0.2, z + 0.4)], w=0.07)
    rails(pale, [(x0, y0 - 0.2, z + 0.4), (x1, y0 - 0.2, z + 0.4)], w=0.07)
    for i in range(3):                                      # valve skids hung inside the truss
        x = x0 - 2.2 - 3.0 * i
        ss.box(pale, (x, (y0 + y1) / 2, z - 2.1), (1.9, 1.6, 2.3))
        for j in range(4):
            tube(steel, (x - 0.7 + 0.45 * j, y1 + 0.1, z - 4.2), (x - 0.7 + 0.45 * j, y1 + 0.1, z - 0.4), 0.09)
    out = y1 + 0.75                                         # insulated propellant pipes up the outside, over and in
    for dx, r in ((1.1, 0.27), (3.0, 0.24)):
        x = x0 - dx
        ss.pipe(white, [(x + 1.3, hw - 1.0, z - deep - 1.5), (x + 1.3, out, z - deep - 1.5), (x, out, z - deep + 1.0), (x, out, z + 1.6),
                        (x - 2.4, out - 0.4, z + 1.6), (x - 2.4, y1 - 0.6, z + 0.3)], r, 14)
        for zz in (z - 6.3, z - 3.0, z - 0.6):
            tube(steel, (x, out, zz - 0.09), (x, out, zz + 0.09), r + 0.09, 16)
            tube(steel, (x, out, zz), (x, y1, zz), 0.07)
    dk = paint("QDSteel", (0.050, 0.052, 0.058), 0.45, 0.6)
    lt = weathered("QDPale", (0.60, 0.61, 0.59), (0.32, 0.29, 0.25), 0.4)
    insul = weathered("QDInsulation", (0.70, 0.69, 0.64), (0.42, 0.33, 0.24), 0.4)
    objs = [put("ShipQDBase", steel, dk, m, True), put("ShipQDWalk", pale, lt, m), put("ShipQDPipes", white, insul, m, True)]

    hinge = m @ Vector((x1 - 0.5, (y0 + y1) / 2, 0.0))
    mated = Vector((0.0, 0.0, 0.0)) - hinge
    L = mated.length - hull_r - 0.10                        # hinge to the plate's face when mated
    st, pl, wh = (bmesh.new() for _ in range(3))            # the arm, along +x from the hinge
    end = L - 2.6
    wid = lambda x: 1.5 if x < 0.55 * end else 1.5 + 0.5 * min(1.0, (x - 0.55 * end) / 2.0)  # noqa: E731
    low = lambda x: z - 2.6 - (deep - 2.6) * max(0.0, 1.0 - x / (0.62 * end))  # noqa: E731
    k = 8
    prev = None
    for i in range(k + 1):
        x = end * i / k
        now = [(Vector((x, s * wid(x), z)), Vector((x, s * wid(x) * 0.92, low(x)))) for s in (-1, 1)]
        for q in range(2):
            a, b = now[q]
            tube(st, a, b, 0.20 if i else 0.34)
            if prev:
                tube(st, prev[q][0], a, 0.24)
                tube(st, prev[q][1], b, 0.24)
                tube(st, prev[q][0], b, 0.17)
        tube(st, now[0][1], now[1][1], 0.13)
        tube(st, now[0][0], now[1][0], 0.13)
        if prev:
            tube(st, prev[0][1], now[1][1], 0.11)
        prev = now
    ss.box(st, ((0.62 * end + end + 0.7) / 2, 0, z - 2.85), (0.38 * end + 0.7, 3.4, 0.14))    # the catwalk slung under the end
    for s in (-1, 1):
        for q in range(9):                                  # its zigzag side
            xa, xb = 0.62 * end + 0.045 * end * q, 0.62 * end + 0.045 * end * (q + 1)
            ss.beam(st, (xa, s * 1.75, z - (2.8 if q % 2 else 2.1)), (xb, s * 1.75, z - (2.1 if q % 2 else 2.8)), 0.10)
        tube(st, (0.62 * end, s * 1.75, z - 2.1), (end + 0.6, s * 1.75, z - 2.1), 0.08)
    tube(st, (0, 0, z + 0.8), (0, 0, z - deep - 0.4), 0.55)
    hull(pl, [(x, s * w, zz) for zz in (z + 0.26, z + 0.44) for s in (-1, 1)
              for x, w in ((0.4, 1.6), (0.55 * end, 1.6), (0.55 * end + 1.6, 2.4), (end - 0.9, 2.4), (end, 1.9))])
    for s in (-1, 1):
        rails(pl, [(0.6, s * 1.55, z + 0.44), (0.55 * end, s * 1.55, z + 0.44), (0.55 * end + 1.6, s * 2.35, z + 0.44),
                   (end - 0.9, s * 2.35, z + 0.44), (end, s * 1.85, z + 0.44)], w=0.06)
        for j in range(5):                                  # pipe runs along the side, with their cabinets
            zz = z - 0.55 - 0.24 * j
            tube(wh if j < 2 else pl, (0.4, s * (1.72 + 0.03 * j), zz), (0.94 * end, s * (2.18 + 0.02 * j), zz), 0.10 if j < 2 else 0.05, 8)
        for f in (0.14, 0.30, 0.46, 0.66):
            ss.box(pl, (f * end, s * (wid(f * end) - 0.55), z - 1.5), (1.3, 0.7, 1.7))
    ss.box(pl, (0.60 * end, 0.9, z + 1.0), (1.4, 0.9, 1.1))
    # The carriage: a sled on the deck's end, two frames reaching out to the plate, and the hoses arching over to it.
    fr, hose, plate = bmesh.new(), bmesh.new(), bmesh.new()
    zp = z + 1.0
    for s in (-1, 1):
        ss.box(fr, (end - 2.4, s * 1.05, z + 0.55), (3.6, 0.22, 0.24))
        tube(fr, (end - 3.6, s * 1.05, z + 0.6), (end - 1.7, s * 1.05, zp + 1.25), 0.13)
        tube(fr, (end - 0.9, s * 1.05, z + 0.6), (end - 1.7, s * 1.05, zp + 1.25), 0.13)
        tube(fr, (end - 1.7, s * 1.05, zp + 1.25), (L - 0.45, s * 1.0, zp + 0.75), 0.13)
        tube(fr, (end - 0.9, s * 1.05, z + 0.62), (L - 0.45, s * 1.0, zp - 0.55), 0.13)
        tube(fr, (end + 0.4, s * 1.03, zp + 0.95), (end + 0.4, s * 1.03, zp - 0.45), 0.09)
        tube(fr, (end - 1.7, s * 0.55, zp + 0.3), (L - 0.5, s * 0.55, zp + 0.1), 0.17)         # the push rods
        tube(fr, (end - 3.2, s * 0.55, zp + 0.42), (end - 1.0, s * 0.55, zp + 0.24), 0.25)
    tube(fr, (end - 1.7, -1.05, zp + 1.25), (end - 1.7, 1.05, zp + 1.25), 0.13)
    hull(plate, [(x, y, zz) for x in (L - 0.5, L - 0.08) for y, zz in
                 ((-1.25, zp - 0.5), (-0.9, zp - 0.85), (0.9, zp - 0.85), (1.25, zp - 0.5), (1.25, zp + 0.6), (0.9, zp + 0.95),
                  (-0.9, zp + 0.95), (-1.25, zp + 0.6))])
    for s in (-1, 1):                                       # guide pins and latches at the plate's sides
        tube(fr, (L - 0.5, s * 1.1, zp + 0.75), (L + 0.06, s * 1.1, zp + 0.75), 0.07)
        ss.box(fr, (L - 0.25, s * 1.32, zp), (0.5, 0.16, 0.6))
    for y, dz, r in ((-0.72, -0.3, 0.29), (0.72, -0.3, 0.29), (-0.3, 0.4, 0.16), (0.2, 0.45, 0.16), (0.7, 0.45, 0.13), (0.0, -0.45, 0.13)):
        tube(hose, (L - 0.7, y, zp + dz), (L + 0.0, y, zp + dz), r, 16)
    for j in range(8):                                      # hoses: up from the deck box, over in an arch, down to the plate
        y, big = -1.0 + 0.285 * j, 0.15 if j in (1, 6) else 0.085
        ss.pipe(hose, [(end - 4.6, y, z + 0.9), (end - 4.0, y, zp + 1.5), (end - 1.6, y * 0.95, zp + 2.1 + 0.10 * (j % 3)),
                               (L - 1.1, y * 0.85, zp + 1.5), (L - 0.95, y * 0.8, zp + 0.5), (L - 0.5, y * 0.75, zp + 0.3)], big, 10)
    ss.box(pl, (end - 4.9, 0, z + 0.85), (1.0, 2.6, 0.8))
    root = empty("ShipQDHinge", (hinge.x, hinge.y, 0.0))
    root["mated"] = math.atan2(mated.y, mated.x)
    parts = [put("ShipQD", st, dk, None, True), put("ShipQDDeck", pl, lt), put("ShipQDRuns", wh, insul, None, True)]
    slider = empty("ShipQDCarriage", (0, 0, 0))
    moving = [put("ShipQDFrame", fr, dk, None, True),
              put("ShipQDHoses", hose, paint("QDHose", (0.16, 0.15, 0.15), 0.5, 0.3), None, True),
              put("ShipQDPlate", plate, paint("QDPlate", (0.66, 0.66, 0.63), 0.45, 0.2))]
    for p in moving:
        p.parent = slider
    for p in parts + [slider]:
        p.parent = root
    root["slider"] = slider.name
    swing_qd(root, 1.0)
    return root, objs + parts + moving


def qd_motion(mated):
    """(how far the plate has drawn back, 0..1; how far the arm has swung aside, 0..1). The plate lets go of the ship and
    draws straight back first; only when it is clear of the hull does the arm start to swing."""
    away = min(1.0, max(0.0, 1.0 - mated))
    smooth = lambda q: q * q * (3 - 2 * q)  # noqa: E731
    return smooth(min(1.0, away / QD_DRAW_SHARE)), smooth(max(0.0, (away - 0.6 * QD_DRAW_SHARE) / (1 - 0.6 * QD_DRAW_SHARE)))


def swing_qd(root, mated):
    """1: the plate is on the ship. Toward 0: it draws back along the arm, then the arm swings aside."""
    pose_qd(root, *qd_motion(mated))


def pose_qd(root, back, swung):
    """back 0..1: how far the plate has drawn back along the arm; swung 0..1: how far the arm has swung aside."""
    bpy.data.objects[root["slider"]].location.x = -QD_DRAW * back
    root.rotation_euler.z = root["mated"] - math.radians(QD_SWING_DEG) * swung


# --- Launch mount: booster quick disconnects and hold-down clamps ------------------------------------------------------------
def _hood(parent, z0, front):
    """One booster quick disconnect hood, facing the booster along -x from its place on the deck: a rust-brown front
    with a hinged pale door, a many-faced pale back, two blast plates beside it, and the disconnect box inside."""
    rust = weathered("HoodRust", (0.105, 0.060, 0.040), (0.23, 0.10, 0.045), 0.8, 0.8)
    pale = weathered("HoodPale", (0.60, 0.61, 0.57), (0.33, 0.30, 0.25), 0.35)
    b, r, dk = bmesh.new(), bmesh.new(), bmesh.new()
    prof = [(front + 0.15, 2.2, 0.0), (front + 0.15, 2.2, 2.2), (front + 1.0, 1.5, 5.7), (front + 3.2, 1.6, 5.9),
            (front + 5.0, 2.3, 4.0), (front + 5.6, 2.3, 1.6), (front + 5.3, 2.1, -0.4)]
    hull(b, [(x, s * w, z0 + z) for x, w, z in prof for s in (-1, 1)])
    for x in (front + 1.4, front + 2.6):
        for s in (-0.75, 0.75):                              # lifting eyes
            tube(dk, (x - 0.16, s, z0 + 5.8), (x - 0.16, s, z0 + 6.15), 0.05, 6)
            tube(dk, (x + 0.16, s, z0 + 5.8), (x + 0.16, s, z0 + 6.15), 0.05, 6)
            tube(dk, (x - 0.16, s, z0 + 6.15), (x + 0.16, s, z0 + 6.15), 0.05, 6)
    # The front is a frame round the opening: jambs, sill and the brow above, raked back.
    for s in (-1, 1):
        hull(r, [(x, s * y, z0 + z) for x, y, z in ((front, 1.35, 0.0), (front, 2.25, 0.0), (front, 1.35, 3.6),
                                                   (front, 2.25, 2.2), (front + 0.3, 1.35, 0.0), (front + 0.3, 2.25, 0.0),
                                                   (front + 0.3, 1.35, 3.6), (front + 0.4, 2.0, 3.6))])
    ss.box(r, (front + 0.12, 0, z0 + 0.45), (0.3, 2.7, 0.9))
    hull(r, [(x, s * y, z0 + z) for s in (-1, 1) for x, y, z in ((front, 1.95, 3.6), (front + 0.85, 1.48, 5.72),
                                                                (front + 0.35, 1.95, 3.6), (front + 1.2, 1.48, 5.72))])
    ss.box(dk, (front + 0.10, 0, z0 + 2.2), (0.12, 2.7, 2.8))          # the dark inside
    for s in (-1, 1):                                       # blast plates on legs
        ss.box(b, (front - 0.05, s * 2.95, z0 + 1.75), (0.12, 1.05, 2.7))
        ss.beam(dk, (front, s * 2.65, z0), (front, s * 2.65, z0 + 0.6), 0.14)
        ss.beam(dk, (front, s * 3.25, z0), (front, s * 3.25, z0 + 0.6), 0.14)
    for ob in (put("QDHood", b, pale), put("QDHoodFront", r, rust), put("QDHoodDark", dk, paint("DoorShade", (0.02, 0.02, 0.022), 0.9, 0.0))):
        ob.parent = parent
    # The door, hung from its top edge, and the box behind it.
    d = bmesh.new()
    ss.box(d, (0, 0, -1.5), (0.12, 3.1, 3.0))
    for s in (-0.9, -0.3, 0.3, 0.9):
        ss.box(d, (0, s, 0.05), (0.2, 0.35, 0.2))
    door = put("QDDoor", d, pale)
    door.parent, door.location = parent, (front - 0.10, 0, z0 + 3.75)
    q, face, red = bmesh.new(), bmesh.new(), bmesh.new()       # box along -x from its face at x = 0
    ss.box(red, (1.35, 0, 0), (2.4, 2.1, 2.1))
    hull(face, [(x, y, z) for x in (-0.05, 0.18) for y, z in ((-1.15, -0.8), (-0.8, -1.15), (0.8, -1.15), (1.15, -0.8),
                                                             (1.15, 0.8), (0.8, 1.15), (-0.8, 1.15), (-1.15, 0.8))])
    hull(q, [(x, y, z) for x in (-0.09, 0.1) for y, z in ((-0.95, -0.7), (-0.7, -0.95), (0.7, -0.95), (0.95, -0.7),
                                                         (0.95, 0.7), (0.7, 0.95), (-0.7, 0.95), (-0.95, 0.7))])
    for y, z, r_ in ((-0.45, 0.45, 0.27), (0.5, 0.5, 0.17), (0.1, 0.5, 0.09), (-0.35, -0.25, 0.1), (0.0, -0.2, 0.1),
                     (0.35, -0.15, 0.1), (0.65, -0.1, 0.1)):
        tube(q, (-0.22, y, z), (0.0, y, z), r_, 14)
    box = empty("QDBox", (0, 0, 0))
    box.parent = parent
    for ob in (put("QDBoxSides", red, paint("QDRed", (0.16, 0.055, 0.05), 0.55, 0.3)), put("QDBoxFace", face, pale),
               put("QDPorts", q, paint("QDSteel", (0.12, 0.115, 0.11), 0.45, 0.6))):
        ob.parent = box
    return {"door": door, "box": box, "z": z0 + 2.6, "front": front}


def build_mount_top(trench_ang, deck_z, hole, hull_r, base_z, hoods=(-79.0, -18.0)):
    """What stands on the mount's deck: 20 clamps round the opening with their shields, and the two hoods."""
    state = {"clamps": [], "hoods": []}
    shield = weathered("ClampShield", (0.50, 0.46, 0.38), (0.30, 0.22, 0.14), 0.4, 0.9)
    dark = paint("ClampSteel", (0.075, 0.07, 0.066), 0.4, 0.7)
    for i in range(20):
        a = trench_ang + 2 * math.pi * (i + 0.5) / 20
        root = empty("Clamp", (0, 0, 0))
        root.rotation_euler.z = a
        s, c, w = bmesh.new(), bmesh.new(), bmesh.new()
        out = [(-0.76, 0.0), (0.76, 0.0), (0.76, -1.35), (0.55, -1.8), (0.25, -2.0), (-0.25, -2.0), (-0.55, -1.8), (-0.76, -1.35)]
        hull(s, [(x, y, z) for x in (-0.06, 0.06) for y, z in out])
        for y in (-0.55, 0.55):
            for z in (-0.25, -1.3):
                tube(s, (-0.12, y, z), (0.12, y, z), 0.05, 6)
        pl = put("ClampShield", s, shield)
        pl.parent = root
        reach = hole - hull_r                               # the clamp's jaw reaches in from the bore to the skirt
        for y in (-0.3, 0.3):
            tube(c, (0.0, y, -3.9), (-reach + 0.15, y * 0.8, 0.0), 0.13, 8)
            tube(c, (0.0, y, -2.4), (-reach + 0.35, y * 0.8, -0.2), 0.10, 8)
        ss.box(c, (-reach + 0.25, 0, 0.05), (0.55, 0.75, 0.42))
        jaw = put("ClampJaw", c, dark)
        jaw.parent, jaw.location = root, (hole, 0, base_z + SKIRT_UP)
        ss.box(w, (hole - 0.12, 0, deck_z - 3.1), (0.14, 0.85, 1.9))         # the lower plate on the bore's wall
        lp = put("ClampPlate", w, shield)
        lp.parent = root
        state["clamps"].append((pl, jaw))
    for ang in hoods:
        root = empty("QDHoodRoot", (0, 0, 0))
        root.rotation_euler.z = trench_ang + math.radians(ang)
        state["hoods"].append(_hood(root, deck_z, hole + 0.75))
    state.update(hole=hole, deck=deck_z, base=base_z, hull_r=hull_r)
    release(state, 0.0)
    return state


def release(state, k):
    """k 0: clamps holding, disconnects on the booster. k 1: jaws back, shields down over them, disconnects drawn in
    and their doors shut, as the stack leaves the pad."""
    k = min(1.0, max(0.0, k))
    e = k * k * (3 - 2 * k)
    for pl, jaw in state["clamps"]:
        pl.location = (state["hole"] + 0.55 * (1 - e) - 0.16 * e, 0, state["deck"] + 1.55 * (1 - e) - 0.05 * e)
        pl.rotation_euler.y = math.radians(38.0) * (1 - e)
        jaw.location = (state["hole"] + 0.0 + 1.0 * e, 0, state["base"] + SKIRT_UP - 4.2 * e)
        jaw.hide_render = e > 0.95
    for h in state["hoods"]:
        q = min(1.0, k * 1.6)                                # the box draws in first, then the door drops
        d = min(1.0, max(0.0, (k - 0.35) / 0.65))
        x_out = state["hull_r"] + 0.3
        h["box"].location = (x_out + (h["front"] + 0.35 - x_out) * q * q * (3 - 2 * q), 0, h["z"])
        h["box"].hide_render = False
        h["door"].rotation_euler.y = math.radians(98.0) * (1 - d * d)


# --- Farms ----------------------------------------------------------------------------------------------------------------
def farm_point(x, y, z=0.0):
    c, s = math.cos(FARM_YAW), math.sin(FARM_YAW)
    return Vector((FARM_AT[0] + x * c - y * s, FARM_AT[1] + x * s + y * c, z))


def _tank(bm, x, y0, y1, z, r):
    """A horizontal tank with domed ends, lying along y."""
    prof = [(0.02, 0.0)] + [(r * math.sin(a), r * 0.7 * (1 - math.cos(a))) for a in (0.4, 0.8, 1.2, math.pi / 2)]
    L = y1 - y0
    prof += [(q, L - h) for q, h in reversed(prof)]
    t = bmesh.new()
    ss.lathe(t, prof, (0, 0, 0), 28)
    bmesh.ops.transform(t, matrix=Matrix.Translation((x, y0, z)) @ Matrix.Rotation(-math.pi / 2, 4, "X"), verts=t.verts[:])
    me = bpy.data.meshes.new("tmp")
    t.to_mesh(me)
    t.free()
    bm.from_mesh(me)
    bpy.data.meshes.remove(me)


def _upright(bm, x, y, r, h, z=0.0):
    ss.lathe(bm, [(r, z), (r, z + h - r * 0.5), (r * 0.8, z + h - r * 0.18), (0.05, z + h)], (x, y, 0), 28)


def _rack(bm, x0, x1, y0, y1, z, levels=2, step=3.0):
    """An open steel pipe rack."""
    n = max(1, int(round(max(x1 - x0, y1 - y0) / step)))
    along_x = x1 - x0 > y1 - y0
    for i in range(n + 1):
        f = i / n
        ps = [(x0 + (x1 - x0) * f, y0), (x0 + (x1 - x0) * f, y1)] if along_x else [(x0, y0 + (y1 - y0) * f), (x1, y0 + (y1 - y0) * f)]
        for p in ps:
            ss.beam(bm, (*p, z), (*p, z + 2.2 * levels), 0.22)
        for lv in range(1, levels + 1):
            ss.beam(bm, (*ps[0], z + 2.2 * lv), (*ps[1], z + 2.2 * lv), 0.2)
    for lv in range(1, levels + 1):
        zz = z + 2.2 * lv
        for a, b in ((((x0, y0), (x1, y0)), ((x0, y1), (x1, y1))) if along_x else (((x0, y0), (x0, y1)), ((x1, y0), (x1, y1)))):
            ss.beam(bm, (*a, zz), (*b, zz), 0.2)


def build_farms(grade):
    """The deluge farm behind its blast wall beside the tower: two ranks of long white tanks, four uprights, valve
    racks and the big supply pipes. Beyond it along the road the propellant farm: two banks of pumps, a rank of
    twelve long cream tanks, uprights, vaporisers and the pipe bridge, then a second rank."""
    g = grade
    m = Matrix.Translation((*FARM_AT, 0.0)) @ Matrix.Rotation(FARM_YAW, 4, "Z")
    white, cream, black, conc, pipe, bldg, redb = (bmesh.new() for _ in range(7))

    # Deluge farm
    ss.box(conc, (37.0, 0.0, g + 1.7), (76.0, 0.7, 3.4))
    for i in range(6):
        _tank(white, 25.0 + 3.5 * i, 3.0, 33.0, g + 2.6, 1.55)
    for i in range(7):
        _tank(white, 51.0 + 3.4 * i, 2.5, 24.5, g + 2.6, 1.5)
    for x0, x1, L in ((23.5, 44.5, (8.0, 27.0)), (49.5, 73.5, (7.0, 20.0))):
        for y in L:                                          # saddles, and the manifold pipe across the tops
            ss.box(conc, ((x0 + x1) / 2, y, g + 0.7), (x1 - x0, 0.7, 1.4))
        tube(pipe, (x0 + 1, L[1] + 1.0, g + 4.5), (x1 - 1, L[1] + 1.0, g + 4.5), 0.22)
        tube(pipe, (x0 + 1, L[0] - 3.0, g + 4.5), (x1 - 1, L[0] - 3.0, g + 4.5), 0.22)
    for i, x in enumerate((45.7, 47.0, 48.3)):               # the big supply pipes between the ranks, down into the ground
        tube(pipe, (x, 3.0, g + 0.7), (x, 11.0, g + 0.7), 0.5, 16)
        tube(pipe, (x, 11.0, g + 0.7), (x + 1.4, 14.0, g + 2.4), 0.5, 16)
        tube(pipe, (x, 3.0, g + 0.7), (x, 1.2, g - 0.5), 0.5, 16)
    for x, y in ((43.0, 41.0), (47.5, 41.5), (59.0, 37.0), (63.5, 37.5)):
        _upright(white, x, y, 1.5, 13.0, g)
    for x in (8.5, 12.0):
        _upright(white, x, 4.0, 1.2, 4.5, g)
    _tank(white, 33.0, 38.0, 46.0, g + 2.2, 1.3)
    _rack(black, 26.0, 74.0, 35.0, 37.6, g, 1)
    for i in range(6):
        tube(black, (26.0, 35.2 + 0.42 * i, g + 2.45), (74.0, 35.2 + 0.42 * i, g + 2.45), 0.16, 8)
    for x in (47.5, 55.0, 62.5, 70.0):                       # valve skids behind the short rank
        ss.box(black, (x, 29.5, g + 1.2), (4.6, 2.2, 2.4))
        ss.box(redb, (x - 1.0, 27.4, g + 0.8), (1.6, 0.9, 1.6))
    for x in (2.0, 9.0):                                     # the tall open valve racks nearest the tower
        _rack(black, x, x + 3.6, 12.0, 38.0, g, 3)
        for i in range(5):
            tube(black, (x + 0.4 + 0.7 * i, 12.0, g + 4.7), (x + 0.4 + 0.7 * i, 38.0, g + 4.7), 0.18, 8)
            tube(black, (x + 0.4 + 0.7 * i, 12.0, g + 2.5), (x + 0.4 + 0.7 * i, 38.0, g + 2.5), 0.14, 8)
    ss.box(bldg, (40.0, 66.0, g + 3.0), (30.0, 12.0, 6.0))
    ss.box(black, (12.0, 62.0, g + 2.2), (16.0, 9.0, 4.4))
    for i in range(5):
        ss.box(black, (-2.0 + 5.0 * (i % 3), 47.0 + 5.0 * (i // 3), g + 1.5), (3.2, 3.8, 3.0))
    ss.box(bldg, (76.0, 58.0, g + 4.5), (36.0, 17.0, 9.0))

    # Propellant farm
    x0 = 106.0
    ss.box(conc, (x0 + 80.0, -4.0, g + 2.2), (160.0, 0.8, 4.4))
    ss.box(conc, (x0, 0.0, g + 2.2), (0.8, 8.0, 4.4))
    for y in (8.0, 27.0):                                    # two banks of pumps on black skids
        _rack(black, x0 + 4.0, x0 + 40.0, y, y + 8.5, g, 1, 3.6)
        for i in range(10):
            x = x0 + 5.8 + 3.6 * i
            ss.box(black, (x, y + 4.2, g + 1.4), (2.2, 6.8, 2.2))
            tube(white, (x, y + 1.6, g + 2.9), (x, y + 3.8, g + 2.9), 0.75, 14)
            tube(pipe, (x + 0.7, y + 3.8, g + 2.9), (x + 0.7, y + 7.8, g + 3.4), 0.25, 8)
        tube(pipe, (x0 + 4, y + 8.0, g + 3.4), (x0 + 48, y + 8.0, g + 3.4), 0.42, 14)
    for i in range(12):
        _tank(cream if i >= 4 else white, x0 + 58.0 + 5.0 * i, 0.5, 42.0, g + 3.6, 2.15)
    for y in (6.0, 21.0, 36.0):
        ss.box(conc, (x0 + 85.5, y, g + 0.9), (60.0, 0.9, 1.8))
    for x, y, h in ((44.0, 4.0, 14.0), (48.6, 4.0, 14.0), (52.0, 46.0, 14.0), (66.0, 49.0, 13.0), (128.0, 50.0, 15.0)):
        _upright(cream if x < 50 else white, x0 + x, y, 1.7, h, g)
    for cx in (74.0, 112.0):                                 # vaporisers: tall black finned towers
        for i in range(8):
            ss.box(black, (x0 + cx + 2.4 * (i % 4), 50.0 + 2.6 * (i // 4), g + 5.5), (1.9, 2.1, 11.0))
    _rack(black, x0 + 44.0, x0 + 250.0, 44.0, 47.5, g + 1.0, 2, 6.0)
    for i in range(6):
        tube(black, (x0 + 44.0, 44.3 + 0.55 * i, g + 5.7), (x0 + 250.0, 44.3 + 0.55 * i, g + 5.7), 0.24, 8)
    for i in range(7):
        _tank(white if i < 4 else cream, x0 + 170.0 + 5.2 * i, 2.0, 42.0, g + 3.6, 2.2)
    objs = [put("DelugeFarmTanks", white, weathered("TankWhite", (0.72, 0.72, 0.69), (0.42, 0.38, 0.31), 0.3), m, True),
            put("TankFarm", cream, weathered("TankCream", (0.66, 0.60, 0.46), (0.40, 0.33, 0.22), 0.3), m, True),
            put("FarmSteel", black, paint("FarmBlack", (0.022, 0.022, 0.025), 0.55, 0.4), m),
            put("FarmWalls", conc, weathered("FarmConcrete", (0.36, 0.35, 0.32), (0.18, 0.16, 0.13), 0.5), m),
            put("FarmPipes", pipe, paint("PipeWhite", (0.62, 0.62, 0.60), 0.4, 0.3), m, True),
            put("FarmSheds", bldg, paint("ShedGrey", (0.50, 0.50, 0.48), 0.6, 0.1), m),
            put("FarmValves", redb, paint("ValveRed", (0.42, 0.03, 0.025), 0.5, 0.2), m)]
    return objs


APRON = [(-54.0, 104.0), (-54.0, -66.0), (14.0, -60.0), (55.0, -44.0), (66.0, 0.0), (72.0, 16.0), (330.0, -53.0), (330.0, 104.0)]


def build_ground_plan(grade, reach=175.0):
    """Bare ground laid over the square slab wherever the real apron stops, a kerb along the apron's edge, the sign on
    its west side and the old Starhopper across the road."""
    z = grade + 0.12
    bm = bmesh.new()
    R, S = 260.0, 520.0                                     # S: south past the wide shot's camera, which would see the edge
    quads = [[(-R, -S), (APRON[1][0], -S), (APRON[0][0], R), (-R, R)],
             [(APRON[1][0], -S), (APRON[2][0], -S), APRON[2], APRON[1]],
             [(APRON[2][0], -S), (APRON[3][0], -S), APRON[3], APRON[2]],
             [(APRON[3][0], -S), (R, -S), (R, -60.0), APRON[3]],
             [APRON[3], (R, -60.0), (R, -34.0), APRON[5], APRON[4]],
             [(APRON[0][0], APRON[0][1]), (R, APRON[0][1]), (R, R), (APRON[0][0], R)]]
    for q in quads:
        bm.faces.new([bm.verts.new((x, y, z)) for x, y in q])
    objs = [put("BareGround", bm, sky.mat_coast())]
    k = bmesh.new()
    for a, b in zip(APRON[:6], APRON[1:6]):
        ss.beam(k, (*a, grade + 0.35), (*b, grade + 0.35), 0.7)
    objs.append(put("ApronKerb", k, weathered("FarmConcrete", (0.36, 0.35, 0.32), (0.18, 0.16, 0.13), 0.5)))
    # GATEWAY TO MARS, on the apron's west edge
    s = bmesh.new()
    ss.box(s, (-55.0, 72.0, grade + 2.2), (1.2, 46.0, 4.6))
    objs.append(put("SignWall", s, paint("SignBlack", (0.03, 0.03, 0.033), 0.6, 0.1)))
    cu = bpy.data.curves.new("SignText", "FONT")
    cu.body, cu.size, cu.extrude, cu.align_x, cu.align_y = "GATEWAY TO MARS", 3.5, 0.12, "CENTER", "CENTER"
    tx = bpy.data.objects.new("SignText", cu)
    tx.data.materials.append(paint("SignWhite", (0.85, 0.85, 0.83), 0.5, 0.0))
    tx.rotation_euler = (math.pi / 2, 0.0, -math.pi / 2)
    tx.location = (-55.75, 72.0, grade + 2.2)
    bpy.context.collection.objects.link(tx)
    objs.append(tx)
    h = bmesh.new()                                          # Starhopper: a 9 m barrel on three legs
    _upright(h, 60.0, 190.0, 4.5, 14.0, grade + 4.0)
    for i in range(3):
        a = 2 * math.pi * i / 3
        tube(h, (60 + 4.3 * math.cos(a), 190 + 4.3 * math.sin(a), grade + 14.0),
             (60 + 8.0 * math.cos(a), 190 + 8.0 * math.sin(a), grade), 0.7)
    objs.append(put("Starhopper", h, paint("HopperSteel", (0.42, 0.42, 0.42), 0.4, 0.8), None, True))
    return objs


def mat_vapour(name, density, scale, edge):
    """Thin cold cloud in a unit sphere. Noise at `scale` per metre tears its edge; a low `edge` leaves it wispy."""
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.node_tree.nodes.clear()
    m["exhaust"] = True                                     # exhaust.animate churns it with the rest
    g = sky._G(m.node_tree)
    n = g.node("ShaderNodeTexNoise")
    n.noise_dimensions, n.name = "4D", "Churn"
    m["churn_node"] = "Churn"
    n.inputs["Scale"].default_value, n.inputs["Detail"].default_value, n.inputs["Roughness"].default_value = scale, 8.0, 0.65
    g.put(n.inputs["Vector"], g.node("ShaderNodeNewGeometry").outputs["Position"])
    v = g.math("SUBTRACT", 1.0, g.vmath("LENGTH", g.node("ShaderNodeTexCoord").outputs["Object"]))
    v = g.math("ADD", v, g.math("MULTIPLY", g.math("SUBTRACT", n.outputs["Fac"], 0.5), 2.4))
    d = g.smooth(v, edge, edge + 0.5, 0.0, density)
    vol = g.node("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value, vol.inputs["Anisotropy"].default_value = (0.98, 0.98, 0.99, 1.0), 0.3
    vol.inputs["Emission Color"].default_value = (0.42, 0.46, 0.52, 1.0)      # skylight the few bounces miss
    g.put(vol.inputs["Density"], d)
    g.put(vol.inputs["Emission Strength"], g.math("MULTIPLY", d, 0.55))
    g.nt.links.new(vol.outputs[0], g.node("ShaderNodeOutputMaterial").inputs["Volume"])
    return m


def build_farm_vapour(grade, seed=3):
    """Cold vapour from the farm: a low white bank rolling off the propellant farm's wall, and a vent plume."""
    rnd = random.Random(seed)
    mat = mat_vapour("FarmVapour", 0.16, 0.10, 0.30)
    out = []
    for i in range(12):
        p = farm_point(88.0 + 15.0 * i + rnd.uniform(-4, 4), -20.0 - 9.0 * (i % 2) - rnd.uniform(0, 6))
        r = rnd.uniform(15.0, 21.0)
        out.append((exhaust._puff(f"FarmVapour{i}", mat), Vector((p.x, p.y, grade + 2.0)), (r * 1.6, r * 1.15, r * 0.42), rnd.random()))
    for i in range(3):
        p = farm_point(150.0, 30.0)
        r = 4.5 + 2.5 * i
        out.append((exhaust._puff(f"FarmVent{i}", mat), Vector((p.x - 4.0 * i, p.y, grade + 12.0 + 8.0 * i)), (r, r, r * 1.3), 0.0))
    return out


class LoadingBank:
    """The site while propellant is loading: cold vapour pours off the farm in one huge white bank that rolls over the
    apron and past the pad, hiding the mount and the lower third of the booster (Flight 16 webcast, T-15:48 to T-3:23).
    Puffs for flight16_cloud."""

    def __init__(self, grade, seed=12, n=110, keep=None):
        rnd = random.Random(seed)
        self.grade, self.puffs = grade, []
        src = farm_point(118.0, 14.0)
        for i in range(n):
            f = i / (n - 1)                                        # 0 at the farm's pumps, 1 far downwind of the pad
            x = src.x + (-185.0 - src.x) * f + rnd.uniform(-12, 12)
            y = src.y * (1 - f) + rnd.uniform(-32.0, 44.0) * f + rnd.uniform(-16, 16)
            r = 11.0 + 7.0 * math.sin(math.pi * min(1.0, f * 1.25)) + rnd.uniform(-3, 5)
            up = rnd.uniform(0.0, 1.0) ** 1.5 * 27.0 * (1.15 - 0.6 * f)
            if not keep or keep(x, y, r):
                self.puffs.append((x, y, grade + up, r, f, rnd.uniform(0, 6.28), i))

    def at(self, s, k=1.0):
        """s: film seconds, for the roll. k: how far the bank has spread, 0 to 1."""
        out = []
        for x, y, z, r, f, ph, i in self.puffs:
            g = min(1.0, max(0.0, (k * 1.35 - f) / 0.35))
            g = g * g * (3 - 2 * g)
            if g < 0.03:
                continue
            q = r * (0.25 + 0.75 * g)
            out.append((x - 2.4 * s + 9.0 * (1 - g), y + 1.5 * math.sin(0.5 * s + ph), z + 0.3 * r * g + 1.2 * math.sin(0.8 * s + ph),
                        q * 1.35, q * 1.15, q * 0.85, i))
        return out


class Sheath:
    """Cold air and vapour sliding down one side of the loaded booster and off its foot (the webcast's last half
    minute). The wind carries it to the camera's left. Puffs for flight16_cloud, in the booster's own frame."""

    def __init__(self, hull_r, z_lo, z_hi, wind=(-0.92, -0.40), n=56, seed=6, k=1.0):
        rnd = random.Random(seed)
        self.lo, self.hi, self.r, self.k = z_lo, z_hi, hull_r, k
        self.w = Vector((wind[0], wind[1], 0.0)).normalized()
        self.bits = [(i / n + rnd.uniform(-0.01, 0.01), rnd.uniform(-1.0, 1.0), rnd.uniform(0.65, 1.35), i) for i in range(n)]

    def at(self, s, base=0.0):
        side, out = Vector((-self.w.y, self.w.x, 0.0)), []
        for ph, off, size, i in self.bits:
            f = (ph + s * 0.075) % 1.0                              # 0 at the top, 1 at the booster's foot
            r = (1.3 + 4.2 * f ** 1.2) * size * self.k * min(1.0, 9.0 * f, 7.0 * (1.0 - f) + 0.25)
            if r < 0.2:
                continue
            away = self.r + 0.1 + 0.35 * r + 9.0 * f ** 2.0 * (0.4 + 0.6 * abs(off))
            p = self.w * away + side * (off * (2.8 + 2.5 * f))
            out.append((p.x, p.y, base + self.hi + (self.lo - self.hi) * f, r, r, r * 1.7, i))
        return out


class Slipstream:
    """Vapour torn off the falling booster: it leaves the engine end, clings to the sheltered side and streams away past
    the top, in rags (Flight 16 webcast, T+6:05). Puffs for flight16_cloud, in the booster's own frame."""

    def __init__(self, hull_r, length, lee=(1.0, 0.0), n=60, seed=23):
        rnd = random.Random(seed)
        self.r, self.len, self.lee = hull_r, length, Vector((lee[0], lee[1], 0.0)).normalized()
        self.bits = [(rnd.uniform(0, 1), rnd.uniform(-1, 1), rnd.uniform(0.6, 1.4), rnd.uniform(0.85, 1.3), i) for i in range(n)]

    def at(self, s, k=1.0):
        """s: film seconds. k: how much of it there is, 0 to 1."""
        side, out = Vector((-self.lee.y, self.lee.x, 0.0)), []
        for ph, off, size, speed, i in self.bits:
            f = (ph + s * 1.1 * speed) % 1.0
            r = (0.7 + 2.6 * f) * size * k * min(1.0, 8.0 * f, 5.0 * (1.0 - f))
            if r < 0.25:
                continue
            p = self.lee * (self.r + 0.4 * r + 5.0 * f * f) + side * off * (3.6 + 3.0 * f)
            out.append((p.x, p.y, 3.0 + self.len * f, r, r, r * 2.4, i))
        return out


def drift(vapour, t):
    for ob, p, s, ph in vapour:
        ob.location = p + Vector((-1.6 * t % 6.0 - 3.0, -0.4 * math.sin(t * 0.3 + 6.28 * ph), 0.0))
        ob.scale = s


# --- Deluge ----------------------------------------------------------------------------------------------------------------
def mat_sheet():
    """White water torn into streaks along its flow. UV x runs across the flow and y along it, in metres; the
    colour layer's red is how solid the water is there."""
    m = bpy.data.materials.get("WaterSheet")
    if m:
        return m
    m = bpy.data.materials.new("WaterSheet")
    m.use_nodes = True
    m.node_tree.nodes.clear()
    g = sky._G(m.node_tree)
    uv = g.node("ShaderNodeUVMap").outputs[0]
    sep = g.node("ShaderNodeSeparateXYZ", Vector=uv)
    flow = g.node("ShaderNodeValue")
    flow.name = "Flow"
    v = g.math("SUBTRACT", sep.outputs["Y"], flow.outputs[0])
    streak = g.noise(g.node("ShaderNodeCombineXYZ", X=g.math("MULTIPLY", sep.outputs["X"], 1.7),
                            Y=g.math("MULTIPLY", v, 0.16)).outputs[0], 1.0, 7.0, 0.62)
    lump = g.noise(g.node("ShaderNodeCombineXYZ", X=g.math("MULTIPLY", sep.outputs["X"], 0.35),
                          Y=g.math("MULTIPLY", v, 0.22), Z=3.0).outputs[0], 1.0, 5.0, 0.6)
    att = g.node("ShaderNodeVertexColor")
    att.layer_name = "solid"
    solid = g.node("ShaderNodeSeparateColor", Color=att.outputs["Color"]).outputs[0]
    n = g.math("ADD", g.math("MULTIPLY", streak, 0.55), g.math("MULTIPLY", lump, 0.45))
    a = g.smooth(g.math("ADD", n, g.math("MULTIPLY", g.math("SUBTRACT", solid, 0.5), 1.1)), 0.42, 0.62)
    b = g.node("ShaderNodeBsdfPrincipled", Roughness=0.55)
    g.put(b.inputs["Base Color"], g.mix(g.smooth(n, 0.36, 0.60), (0.64, 0.70, 0.73), (0.94, 0.96, 0.97)))
    bump = g.node("ShaderNodeBump", Strength=0.7, Distance=0.35, Height=n)
    g.nt.links.new(bump.outputs[0], b.inputs["Normal"])
    for k in ("Subsurface Weight",):
        if k in b.inputs:
            b.inputs[k].default_value = 0.25
    mix = g.node("ShaderNodeMixShader")
    g.put(mix.inputs[0], a)
    g.nt.links.new(g.node("ShaderNodeBsdfTransparent").outputs[0], mix.inputs[1])
    g.nt.links.new(b.outputs[0], mix.inputs[2])
    g.nt.links.new(mix.outputs[0], g.node("ShaderNodeOutputMaterial").inputs["Surface"])
    return m


def _grid(name, nu, nv, fn):
    """A sheet from fn(i / nu, j / nv) -> (point, uv, solid)."""
    bm = bmesh.new()
    uvl, col = bm.loops.layers.uv.new("UVMap"), bm.loops.layers.color.new("solid")
    pts = [[fn(i / nu, j / nv) for j in range(nv + 1)] for i in range(nu + 1)]
    vs = [[bm.verts.new(p[0]) for p in row] for row in pts]
    for i in range(nu):
        for j in range(nv):
            q = ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))
            f = bm.faces.new([vs[a][b] for a, b in q])
            for lp, (a, b) in zip(f.loops, q):
                lp[uvl].uv = pts[a][b][1]
                k = pts[a][b][2]
                lp[col] = (k, k, k, 1.0)
    return ss.new_obj(name, bm, mat_sheet(), smooth=True)


class Deluge:
    """The water as the drone sees it: it bursts out of both trench mouths first, then a ring of nozzles on the deck
    throws a flat sheet outward all round, torn into petals at the deck's corners and behind the two hoods."""

    SPEED = 21.0                                             # m/s off the ring
    REACH = (17.0, 30.0)                                     # shortest and longest petal, m past the ring

    def __init__(self, trench_ang, deck_z, hole, grade, floor, half_width, trench_end=45.0, hoods=(-79.0, -18.0)):
        self.a0, self.deck, self.hole, self.grade = trench_ang, deck_z, hole, grade
        self.floor, self.half, self.end, self.hoods = floor, half_width, trench_end, hoods
        self.objs = []
        rnd = random.Random(8)
        self.phase = [(rnd.uniform(0, 6.28), rnd.uniform(0.6, 1.0)) for _ in range(12)]
        self.mist = []
        mat = mat_vapour("DelugeSpray", 0.10, 0.22, 0.35)
        for s in (-1, 1):
            for i in range(5):
                self.mist.append((exhaust._puff("DelugeSpray", mat), s, i, rnd.uniform(0.8, 1.2)))

    def _petal(self, a, seed):
        """How far the sheet gets in direction a (radians in the trench's frame), 0 to 1."""
        k = 1.0
        for c in (45.0, 135.0, 225.0, 315.0):                # creases toward the deck's corners
            d = abs((math.degrees(a) - c + 180.0) % 360.0 - 180.0)
            k = min(k, 0.45 + 0.55 * min(1.0, d / 14.0))
        for h in self.hoods:                                 # nothing passes the hoods
            d = abs((math.degrees(a) - h + 180.0) % 360.0 - 180.0)
            k = min(k, max(0.0, (d - 15.0) / 12.0))
        rag = sum(w * math.sin(a * n + p) for (p, w), n in zip(self.phase[seed:seed + 5], (3, 5, 9, 17, 31))) / 5
        return max(0.0, min(1.0, k * (0.80 + 0.35 * rag)))

    def set(self, t_ring, t_trench, fade=1.0):
        """Rebuild the water for t_ring seconds after the deck ring opens and t_trench after the trench runs."""
        for o in self.objs:
            me = o.data
            bpy.data.objects.remove(o, do_unlink=True)
            bpy.data.meshes.remove(me)
        self.objs = []
        flow = bpy.data.materials.get("WaterSheet") or mat_sheet()
        flow.node_tree.nodes["Flow"].outputs[0].default_value = max(t_ring, t_trench) * self.SPEED
        ca, sa = math.cos(self.a0), math.sin(self.a0)
        turn = lambda x, y, z: (x * ca - y * sa, x * sa + y * ca, z)  # noqa: E731
        if t_ring > 0.02 and fade > 0.02:
            for lay, (rise, seed) in enumerate(((3.4, 0), (2.0, 3), (5.2, 6))):
                def fn(u, v, rise=rise, seed=seed, lay=lay):
                    a = 2 * math.pi * u
                    full = self.REACH[0] + (self.REACH[1] - self.REACH[0]) * self._petal(a, seed)
                    full *= (self._petal(a, seed) > 0.02) * (1.0 - 0.12 * lay)
                    front = min(1.0, t_ring * self.SPEED / max(1.0, full)) ** 0.8 * full
                    r = self.hole + 0.9 + front * v
                    f = front * v / max(1.0, full)
                    z = self.deck + 0.25 + rise * 4 * f * (0.62 - f) if f < 0.62 else self.deck + 0.25 - (f - 0.62) ** 2 * 85.0
                    ground = self.grade + 0.3
                    if max(abs(r * math.cos(a)), abs(r * math.sin(a))) < 11.0:
                        ground = self.deck + 0.15
                    z = max(z, ground)
                    solid = (1.0 - 0.75 * v ** 2.2) * (0.35 + 0.65 * min(1.0, front / 4.0)) * fade
                    solid *= 0.0 if front < 0.3 else 1.0
                    return turn(r * math.cos(a), r * math.sin(a), z), (a * 11.0, front * v), solid - 0.1 * lay
                self.objs.append(_grid("RingSheet", 300, 26, fn))
        if t_trench > 0.02 and fade > 0.02:
            for s in (-1, 1):
                for lay in range(3):
                    def fn(u, v, s=s, lay=lay):
                        front = 4.0 + min(self.end + 17.0 - 6.0 * lay, 24.0 * t_trench)
                        wob = 1.5 * math.sin(9.0 * u + 2.0 * lay + s) + 0.8 * math.sin(23.0 * u + lay)
                        x = max(0.0, (front + wob) * v)
                        out = max(0.0, x - self.end)
                        w = (self.half(min(x, self.end)) - 0.15 + 0.45 * out) * (2 * u - 1)
                        z = (self.floor(s * x) if x < self.end else self.grade) + 0.3 + (0.25 + 0.8 * lay) * (1 - 0.6 * v) \
                            * (0.75 + 0.25 * math.sin(7 * u + 11 * v + 5 * t_trench + lay))
                        return turn(s * x, w, z), (w * 1.1 + 40 * lay, x), (0.96 - 0.55 * v ** 3 - 0.20 * lay) * fade
                    self.objs.append(_grid("TrenchSheet", 40, 46, fn))
        for ob, s, i, k in self.mist:                        # spray hanging over the outflow
            g = min(1.0, max(0.0, (t_trench - 0.35 * i) / 1.6)) * fade
            ob.hide_render = g < 0.03
            x = s * (15.0 + 12.0 * i * min(1.0, 0.5 + 0.5 * g))
            ob.location = turn(x, 0.0, (self.floor(x) if abs(x) < self.end else self.grade) + 1.5 + 2.5 * g)
            ob.scale = (13.0 * k * g + 0.1, (9.5 + 1.5 * i) * g + 0.1, (4.0 + 0.9 * i) * g + 0.1)
            ob.rotation_euler.z = self.a0


# --- Liftoff ----------------------------------------------------------------------------------------------------------------
class IceFall:
    """Frost shaken off the tanks as the engines come up to thrust, falling past the climbing stack."""

    def __init__(self, hull_r, z_lo, z_hi, n=260, seed=21):
        rnd = random.Random(seed)
        mat = paint("IceFlake", (0.86, 0.89, 0.92), 0.6, 0.0)
        self.bits = []
        me = None
        for _ in range(n):
            if me is None:
                bm = bmesh.new()
                hull(bm, [(rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(-0.25, 0.25)) for _ in range(9)])
                ob = ss.new_obj("IceFlake", bm, mat, smooth=False)
                me = ob.data
            else:
                ob = bpy.data.objects.new("IceFlake", me)
                bpy.context.collection.objects.link(ob)
            a = rnd.uniform(0, 2 * math.pi)
            self.bits.append((ob, a, hull_r + 0.1, rnd.uniform(z_lo, z_hi), rnd.uniform(-1.5, 5.0), rnd.uniform(0.4, 2.6),
                              rnd.uniform(0.05, 0.24), rnd.uniform(-5, 5)))

    def set(self, t, height, floor):
        """height(t) is the stack's rise; each flake leaves the hull at its own moment and falls at up to 28 m/s."""
        for ob, a, r, z, t0, out, size, spin in self.bits:
            dt = t - t0
            fall = 0.0 if dt <= 0 else (4.9 * dt * dt if dt < 2.85 else 39.8 + 28.0 * (dt - 2.85))
            v0 = 3.6 * max(0.0, t0)                          # it starts with the stack's own speed
            zz = z + height(t0) + (v0 * dt if dt > 0 else 0.0) - fall
            ob.hide_render = dt <= 0 or zz < floor
            rr = r + out * max(0.0, dt)
            ob.location = (rr * math.cos(a), rr * math.sin(a), zz)
            ob.scale = (size, size, size)
            ob.rotation_euler = (spin * dt, spin * 0.7 * dt, a)
