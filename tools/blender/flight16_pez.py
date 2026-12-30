"""Pez payload door, dispenser and Starlink V3 geometry for the Flight 16 film.

Built in code from the separate Pez / Starlink V3 Blender script. Geometry is generated at
render time. The film keeps its own ship from starship_scene.build_ship; this module
cuts the payload opening and parents the door, bay, dispenser and satellites to that ship.

Axes, metres, ship frame: +Z nose, +X windward (tiles), -X leeward (payload door).

ASSUMED, not published figures (kept labelled):
  DOOR   opening 7.0 m wide x 0.95 m high, centred 30.6 m up the ship
  SAT    folded 6.6 x 3.3 m, stacked every 0.25 m
  WING   two folding blankets of 24 folds, 4.2 m wide and about 25 m long, so about 60 m tip to tip (HEO's figure
         for a V3 it photographed in orbit); SpaceX publishes no overall size
  N_STACK  24, the full load Ram asked to see deployed (Flight 14 reportedly carried 26)
  DEPLOY   film timing: one satellite every 0.75 s at 8.5 m/s, so the train spaces out ~6.4 m apart;
           real Starlink releases are about 68 s apart, so this is compressed for the film
  door motion: in 0.30 m, then up 1.10 m behind the skin
  orbit shots: curved Earth at the film's 275 km, not the stills' 250 km
"""
from __future__ import annotations

import math
import random

import bmesh
import bpy
from mathutils import Matrix, Vector

import starship_scene as ss

R = ss.VEHICLE["diameter"] / 2
H = ss.VEHICLE["ship_h"]
Z_OG = H * 0.68
Z_SKIRT = 0.02
DOOR = {"z": 30.6, "w": 7.0, "h": 0.95, "rc": 0.14, "in": 0.30, "up": 1.10}   # ASSUMED; w is the straight-line width
SAT = {"w": 6.6, "d": 3.3, "body": 0.15, "pitch": 0.25, "dish_r": 0.52, "dish_y": 2.68}   # ASSUMED stowed size (w across the slot)
WING = {"n": 24, "len": 1.0, "w": 4.2, "boom": 2.2}   # folds, each fold's length and width, boom reach: read off photos
N_STACK = 24                                  # the full load Ram asked to see go out, one after another
TRACK_Z = 30.46                               # underside of the satellite that is next out
BAY = (27.6, 41.0)                            # the part of the hull given an inside
CUT = (119.0, 241.0, 31.42, 39.2)             # cutaway window: degrees, degrees, z, z
U_DOOR = R * math.asin(DOOR["w"] / 2 / R)     # half the door's width along the skin


# --- Materials ----------------------------------------------------------------------------------------------------
def principled(name, color, rough, metallic=0.0, coat=0.0):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    nt, out = ss._nodes(m)
    b = nt.nodes.new("ShaderNodeBsdfPrincipled")
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metallic
    b.inputs["Coat Weight"].default_value = coat
    nt.links.new(b.outputs[0], out.inputs["Surface"])
    return m


def mat_grid(name, c1, c2, line, bw, bh, mortar, rough, metallic=0.0, coat=0.0):
    """A flat panel ruled into cells; UVs are in metres."""
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = principled(name, c1, rough, metallic, coat)
    nt = m.node_tree
    b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    uv = nt.nodes.new("ShaderNodeUVMap")
    br = nt.nodes.new("ShaderNodeTexBrick")
    br.offset = 0.0
    for k, v in (("Color1", (*c1, 1)), ("Color2", (*c2, 1)), ("Mortar", (*line, 1)), ("Scale", 1.0),
                 ("Mortar Size", mortar), ("Mortar Smooth", 0.1), ("Brick Width", bw), ("Row Height", bh)):
        br.inputs[k].default_value = v
    nt.links.new(uv.outputs[0], br.inputs["Vector"])
    nt.links.new(br.outputs["Color"], b.inputs["Base Color"])
    return m


def M(k):
    return {
        "alu": lambda: principled("SatAluminium", (0.62, 0.63, 0.65), 0.38, 1.0),
        "dark": lambda: principled("SatDark", (0.03, 0.032, 0.036), 0.5),
        "white": lambda: principled("SatWhite", (0.52, 0.53, 0.54), 0.5),
        "lens": lambda: principled("SatLens", (0.01, 0.01, 0.015), 0.08, 0.0, 1.0),
        "cells": lambda: mat_grid("SolarCells", (0.005, 0.007, 0.022), (0.007, 0.010, 0.030), (0.07, 0.08, 0.10),
                                  0.2, 0.1, 0.0035, 0.30, 0.0, 0.2),
        "antenna": lambda: mat_grid("PhasedArray", (0.50, 0.51, 0.53), (0.56, 0.57, 0.58), (0.12, 0.12, 0.13),
                                    0.4, 0.4, 0.008, 0.45),
        "blanket": lambda: principled("ArrayBlanket", (0.10, 0.11, 0.14), 0.5),
        "board": lambda: principled("ArrayBoard", (0.62, 0.58, 0.44), 0.5),
        "silver": lambda: principled("SatDeck", (0.80, 0.81, 0.82), 0.35, 0.35),
        "frame": lambda: ss.mat_metal("DispenserSteel", (0.42, 0.42, 0.43), 0.42, 1.0),
        "inner": lambda: ss.mat_metal("BayWall", (0.50, 0.50, 0.51), 0.45, 1.0),
        "retain": lambda: principled("RetentionFrame", (0.55, 0.36, 0.06), 0.45, 0.3),
        "seal": lambda: principled("DoorSeal", (0.02, 0.02, 0.022), 0.7),
        "cutedge": lambda: principled("CutEdge", (0.55, 0.10, 0.05), 0.5),
    }[k]()


def hull_steel():
    """The film's "Stainless", with each 1.8 m ring a slightly different sheen and a faint waviness for close shots."""
    m = bpy.data.materials["Stainless"]
    nt = m.node_tree
    if nt.nodes.get("ring"):
        return m
    b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    old_r = b.inputs["Roughness"].links[0].from_socket
    old_n = b.inputs["Normal"].links[0].from_socket
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs[0])

    def math_(op, a, b_=0.0, c=0.0):
        n = nt.nodes.new("ShaderNodeMath")
        n.operation = op
        for i, v in enumerate((a, b_, c)):
            if hasattr(v, "is_output"):
                nt.links.new(v, n.inputs[i])
            else:
                n.inputs[i].default_value = v
        return n.outputs[0]
    ring = math_("FLOOR", math_("DIVIDE", math_("SUBTRACT", sep.outputs["Z"], Z_SKIRT), 1.8))
    wn = nt.nodes.new("ShaderNodeTexWhiteNoise")
    wn.name = "ring"
    wn.noise_dimensions = "1D"
    nt.links.new(ring, wn.inputs["W"])
    nt.links.new(math_("ADD", old_r, math_("MULTIPLY_ADD", wn.outputs["Value"], 0.10, -0.02)), b.inputs["Roughness"])
    wav = nt.nodes.new("ShaderNodeTexNoise")
    wav.inputs["Scale"].default_value = 0.9
    wav.inputs["Detail"].default_value = 1.0
    nt.links.new(tc.outputs["Object"], wav.inputs["Vector"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.35
    bump.inputs["Distance"].default_value = 0.02
    nt.links.new(wav.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(old_n, bump.inputs["Normal"])
    nt.links.new(bump.outputs["Normal"], b.inputs["Normal"])
    return m


# --- Skin geometry: u runs along the skin from the door's centre line, z up the ship -----------------------------------
def skin(u, z, r):
    a = math.pi + u / R
    return Vector((r * math.cos(a), r * math.sin(a), z))


def half_h(u, U, hh, rc):
    """Half height of a rounded rectangle (half width U, half height hh) at u."""
    d = abs(u) - (U - rc)
    return hh if d <= 0 else hh - rc + math.sqrt(max(0.0, rc * rc - d * d))


def cols(U, rc):
    n = 72
    c = [-(U - rc) + 2 * (U - rc) * i / n for i in range(n + 1)]
    e = [U - rc + rc * math.sin(math.pi / 2 * i / 8) for i in range(1, 9)]
    return [-x for x in reversed(e)] + c + e


def rim(U, hh, rc, z):
    c = cols(U, rc)
    return [(u, z - half_h(u, U, hh, rc)) for u in c] + [(u, z + half_h(u, U, hh, rc)) for u in reversed(c)]


def loop_strip(bm, a, b):
    va, vb = [bm.verts.new(p) for p in a], [bm.verts.new(p) for p in b]
    for i in range(len(a)):
        j = (i + 1) % len(a)
        bm.faces.new((va[i], va[j], vb[j], vb[i]))


def quad(bm, *pts):
    return bm.faces.new([bm.verts.new(p) for p in pts])


def in_cut(ang, z, cut):
    return bool(cut) and CUT[0] < ang < CUT[1] and CUT[2] < z < CUT[3]


def shell(bm, r_of, zs, cut, hole=True, a0=90.0, a1=270.0):
    """A skin from a0 to a1 degrees over the levels zs, with the door opening and the cutaway window left out."""
    cs = cols(U_DOOR, DOOR["rc"])
    d0 = math.degrees(U_DOOR / R)
    lee = a0 <= 90
    angs = sorted(set([180 + math.degrees(u / R) for u in cs if lee]
                      + [x for x in [a0 + (a1 - a0) * i / 192 for i in range(193)] if not lee or abs(x - 180) > d0 + 0.05]
                      + ([c for c in CUT[:2]] if lee else [])))
    angs = [a for i, a in enumerate(angs) if i == 0 or a - angs[i - 1] > 1e-4]
    levels = sorted(set(zs) | ({CUT[2], CUT[3]} if zs[0] < CUT[2] < zs[-1] else set())
                    | ({CUT[3]} if zs[0] < CUT[3] < zs[-1] else set()))
    lo_d, hi_d = DOOR["z"] - DOOR["h"] / 2, DOOR["z"] + DOOR["h"] / 2
    cache = {}

    def v(a, z):
        k = (round(a, 5), round(z, 5))
        if k not in cache:
            t = math.radians(a)
            cache[k] = bm.verts.new((r_of(z) * math.cos(t), r_of(z) * math.sin(t), z))
        return cache[k]
    for a, b in zip(angs, angs[1:]):
        for z0, z1 in zip(levels, levels[1:]):
            mid, zm = (a + b) / 2, (z0 + z1) / 2
            if in_cut(mid, zm, cut):
                continue
            if hole and z0 < lo_d and z1 > hi_d and abs(mid - 180) < d0:
                ha, hb = (half_h(math.radians(x - 180) * R, U_DOOR, DOOR["h"] / 2, DOOR["rc"]) for x in (a, b))
                bm.faces.new((v(a, z0), v(b, z0), v(b, DOOR["z"] - hb), v(a, DOOR["z"] - ha)))
                bm.faces.new((v(a, DOOR["z"] + ha), v(b, DOOR["z"] + hb), v(b, z1), v(a, z1)))
            else:
                bm.faces.new((v(a, z0), v(b, z0), v(b, z1), v(a, z1)))


def ogr(z):
    return ss.ogive_r(z, R, H, Z_OG)


def arc_box(bm, r0, r1, z0, z1, a0, a1, step=3.0):
    """A hoop segment of rectangular section."""
    n = max(1, int(math.ceil((a1 - a0) / step)))
    secs = []
    for i in range(n + 1):
        t = math.radians(a0 + (a1 - a0) * i / n)
        c, s = math.cos(t), math.sin(t)
        secs.append([bm.verts.new((r * c, r * s, z)) for r, z in ((r0, z0), (r1, z0), (r1, z1), (r0, z1))])
    for p, q in zip(secs, secs[1:]):
        for i in range(4):
            j = (i + 1) % 4
            bm.faces.new((p[i], p[j], q[j], q[i]))
    bm.faces.new(secs[0])
    bm.faces.new(list(reversed(secs[-1])))


# --- The ship with a working door ------------------------------------------------------------------------------------
def _ship_mesh(ship_root, suffix):
    for o in ship_root.children_recursive:
        if o.type == "MESH" and o.name.endswith(suffix):
            return o
    raise KeyError(f"ship mesh *{suffix} not under {ship_root.name}")


def open_up_ship(ship_root, cut=False):
    """Cut the payload opening into the film kit's ship and add the door, bay and dispenser.

    The ship itself stays the film's build_ship: same stainless, tiles, flaps and catch pins.
    Door size and position are ASSUMED (see DOOR).
    """
    steel_ob = _ship_mesh(ship_root, "_Steel")
    eng_ob = _ship_mesh(ship_root, "_Engines")
    root = steel_ob.parent
    # The kit's painted-on door (a dark box) goes, and the raceway stops below the real opening.
    ob = eng_ob
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if 20 < v.co.z < 38], context="VERTS")
    bm.to_mesh(ob.data)
    bm.free()
    ob = steel_ob
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.faces.ensure_lookup_table()
    kill = [f for f in bm.faces if len(f.verts) == 4 and all(abs(v.co.xy.length - R) < 0.002 for v in f.verts)
            and min(v.co.z for v in f.verts) < 1.0 and max(v.co.z for v in f.verts) > Z_OG - 0.1]
    seams = [f for f in bm.faces if all(abs(v.co.xy.length - R - 0.012) < 0.002 for v in f.verts)]
    nose = [f for f in bm.faces if all(v.co.z >= Z_OG - 0.01 and abs(v.co.xy.length - ogr(v.co.z)) < 0.002
                                       for v in f.verts)]
    a_rw = math.radians(-145)
    top = Vector((math.cos(a_rw) * (R + 0.18), math.sin(a_rw) * (R + 0.18)))
    for v in bm.verts:
        if abs(v.co.z - Z_OG) < 0.01 and (v.co.xy - top).length < 0.36 and not any(f in nose for f in v.link_faces):
            v.co.z = 29.2
    # The raceway's clamps above that go with it, or they would float across the opening.
    clamps = [v for v in bm.verts if v.co.z > 29.3 and (v.co.xy - top).length < 0.50 and v.co.xy.length > R + 0.02
              or v.co.z > 29.3 and v.co.z < Z_OG - 0.05 and (v.co.xy - top).length < 0.50 and v.co.xy.length < R - 0.02]
    bmesh.ops.delete(bm, geom=clamps, context="VERTS")
    bmesh.ops.delete(bm, geom=list(set(kill + seams + nose)), context="FACES")
    for f in bm.faces:
        f.smooth = False                      # only flat plates are left here: flaps, fairings, raceway
    bm.to_mesh(ob.data)
    bm.free()
    steel = bpy.data.materials["Stainless"]

    bm = bmesh.new()                                                    # leeward skin, with the opening
    zs = [Z_SKIRT, 27.0, 29.8, 31.42, Z_OG] + [Z_OG + (H - Z_OG) * k / 72 for k in range(1, 72)] + [H - 0.02]
    shell(bm, ogr, zs, cut)
    ss.new_obj("Hull", bm, steel).parent = root

    bm = bmesh.new()                                                    # weld rings, and one upright weld per ring
    rnd = random.Random(4)
    z, k = Z_SKIRT + 1.8, 0
    door_a = math.degrees((U_DOOR + 0.17) / R)            # no weld may cross the opening

    def spans(zz):
        if in_cut(180, zz, cut):
            return [(90, CUT[0]), (CUT[1], 270)]
        if abs(zz - DOOR["z"]) < DOOR["h"] / 2 + 0.17:
            return [(90, 180 - door_a), (180 + door_a, 270)]
        return [(90, 270)]
    while z < Z_OG + 9:
        for a0, a1 in spans(z):
            rr = ogr(z)
            arc_box(bm, rr - 0.02, rr + 0.006, z - 0.014, z + 0.014, a0, a1, 1.5)
        a = 105 + rnd.random() * 150
        if z < Z_OG - 2 and not (abs(z + 0.9 - DOOR["z"]) < 1 and abs(a - 180) < 60) and not in_cut(a, z + 0.9, cut):
            t = math.radians(a)
            ss.box(bm, (R * math.cos(t), R * math.sin(t), z + 0.9), (0.008, 0.022, 1.8), Matrix.Rotation(t, 3, "Z"))
        z += 1.8
        k += 1
    ss.new_obj("Welds", bm, ss.mat_metal("Weld", (0.55, 0.54, 0.53), 0.38, 1.0), smooth=False).parent = root

    # Opening: a doubler plate round it, the frame's inner wall and a dark seal.
    hh, rc = DOOR["h"] / 2, DOOR["rc"]
    bm = bmesh.new()
    in_, out_ = rim(U_DOOR, hh, rc, DOOR["z"]), rim(U_DOOR + 0.17, hh + 0.17, rc + 0.17, DOOR["z"])
    t = 0.014
    loop_strip(bm, [skin(u, z, R + t) for u, z in in_], [skin(u, z, R + t) for u, z in out_])
    loop_strip(bm, [skin(u, z, R + t) for u, z in out_], [skin(u, z, R - 0.01) for u, z in out_])
    loop_strip(bm, [skin(u, z, R - 0.20) for u, z in in_], [skin(u, z, R + t) for u, z in in_])
    ss.new_obj("DoorDoubler", bm, steel, smooth=False).parent = root
    bm = bmesh.new()                                                    # fasteners in the doubler
    mid = rim(U_DOOR + 0.095, hh + 0.095, rc + 0.095, DOOR["z"])
    pts = [skin(u, z, R + t) for u, z in mid]
    acc = 0.0
    for p, q in zip(pts, pts[1:] + pts[:1]):
        seg = (q - p).length
        while acc < seg:
            c = p.lerp(q, acc / seg)
            n = Vector((c.x, c.y, 0)).normalized()
            bmesh.ops.create_cone(bm, cap_ends=True, segments=10, radius1=0.017, radius2=0.013, depth=0.014,
                                  matrix=Matrix.Translation(c + n * 0.006) @ n.to_track_quat("Z", "Y").to_matrix().to_4x4())
            acc += 0.17
        acc -= seg
    ss.new_obj("DoorFasteners", bm, M("frame"), smooth=False).parent = root
    bm = bmesh.new()
    s_in = rim(U_DOOR - 0.05, hh - 0.05, rc, DOOR["z"])
    loop_strip(bm, [skin(u, z, R - 0.115) for u, z in in_], [skin(u, z, R - 0.115) for u, z in s_in])
    ss.new_obj("DoorSeal", bm, M("seal"), smooth=False).parent = root

    build_bay(root, cut)
    door = build_door(root)
    if cut:
        door.hide_render = door.hide_viewport = True
        for c in door.children:
            c.hide_render = True
        bm = bmesh.new()                                                # the cut edge, painted so it reads as a section
        for a in CUT[:2]:
            t_ = math.radians(a)
            zz = [CUT[2] + (CUT[3] - CUT[2]) * i / 24 for i in range(25)]
            for z0, z1 in zip(zz, zz[1:]):
                quad(bm, *[((ogr(z_) + dr) * math.cos(t_), (ogr(z_) + dr) * math.sin(t_), z_)
                           for z_, dr in ((z0, 0.012), (z0, -0.09), (z1, -0.09), (z1, 0.012))])
        for z_, s in ((CUT[2], 1), (CUT[3], -1)):
            arc_box(bm, ogr(z_) - 0.09, ogr(z_) + 0.012, z_ - 0.012, z_ + 0.012, CUT[0], CUT[1], 1.0)
        ss.new_obj("CutEdge", bm, M("cutedge"), smooth=False).parent = root
    return root, door


def build_door(root):
    """The door: a curved plate that fills the opening, with stiffeners inside. pose_door moves it."""
    g = 0.014
    U, hh, rc = U_DOOR - g, DOOR["h"] / 2 - g, DOOR["rc"] - g / 2
    bm = bmesh.new()
    cs = cols(U, rc)
    for r, flip in ((R, False), (R - 0.05, True)):
        rows = [[bm.verts.new(skin(u, s * half_h(u, U, hh, rc), r)) for s in (-1, 1)] for u in cs]
        for p, q in zip(rows, rows[1:]):
            f = (p[0], q[0], q[1], p[1])
            bm.faces.new(tuple(reversed(f)) if flip else f)
    door = ss.new_obj("PezDoor", bm, bpy.data.materials["Stainless"])
    bm = bmesh.new()
    rm = rim(U, hh, rc, 0)
    loop_strip(bm, [skin(u, z, R - 0.05) for u, z in rm], [skin(u, z, R) for u, z in rm])
    rib0, rib1 = R - 0.11, R - 0.05
    span = math.degrees(U / R) - 2
    for z in (-hh + 0.1, 0.0, hh - 0.1):
        arc_box(bm, rib0, rib1, z - 0.02, z + 0.02, 180 - span, 180 + span)
    ss.new_obj("PezDoorRibs", bm, M("inner"), smooth=False).parent = door
    bm = bmesh.new()                                                    # flush fastener rows where the ribs attach
    for z in (-hh + 0.1, hh - 0.1):
        for i in range(-20, 21):
            c = skin(i * U * 0.95 / 20, z, R)
            n = Vector((c.x, c.y, 0)).normalized()
            bmesh.ops.create_cone(bm, cap_ends=True, segments=10, radius1=0.012, radius2=0.010, depth=0.006,
                                  matrix=Matrix.Translation(c + n * 0.002) @ n.to_track_quat("Z", "Y").to_matrix().to_4x4())
    ss.new_obj("PezDoorFasteners", bm, M("frame"), smooth=False).parent = door
    door.parent = root
    return door


def pose_door(door, f):
    """0 closed, 1 open. First straight in, then up behind the hull above the slot (ASSUMED path)."""
    a, b = min(1.0, f / 0.35), max(0.0, (f - 0.35) / 0.65)
    e = lambda x: x * x * (3 - 2 * x)
    s = 1 - e(a) * DOOR["in"] / R                    # shrinking slightly stands in for a door folding as it goes in
    door.scale = (s, s, 1)
    door.location = (0, 0, DOOR["z"] + DOOR["up"] * e(b))


def build_bay(root, cut):
    lo, hi = BAY
    r_in = lambda z: ogr(z) - 0.05
    bm = bmesh.new()
    zs = [lo, 29.8, 31.42, Z_OG] + [Z_OG + (hi - Z_OG) * k / 8 for k in range(1, 9)]
    shell(bm, r_in, zs, cut)
    shell(bm, r_in, zs, False, hole=False, a0=270.0, a1=450.0)
    ss.new_obj("BayWall", bm, M("inner")).parent = root
    bm = bmesh.new()
    d_ang = math.degrees(U_DOOR / R) + 3
    hoops = [28.4, 29.75, 31.62, 33.3, 35.0, 36.8, 38.6, 40.4]
    for z in hoops:
        for a0, a1 in ([(-90, CUT[0]), (CUT[1] - 0, 270)] if in_cut(180, z, cut) else [(-90, 270)]):
            arc_box(bm, r_in(z) - 0.10, r_in(z), z - 0.03, z + 0.03, a0, a1)
    for i in range(48):
        a = i * 7.5
        t = math.radians(a)
        near = abs(a - 180) < d_ang
        for z0, z1 in zip(hoops, hoops[1:]):
            if (near and z0 < DOOR["z"] < z1) or in_cut(a, (z0 + z1) / 2, cut):
                continue
            rr = min(r_in(z0), r_in(z1)) - 0.035        # upright, so set by the narrower end
            ss.box(bm, (rr * math.cos(t), rr * math.sin(t), (z0 + z1) / 2), (0.06, 0.05, z1 - z0),
                   Matrix.Rotation(t, 3, "Z"))
    ss.new_obj("BayFrames", bm, M("inner"), smooth=False).parent = root
    bm = bmesh.new()                                                   # forward dome, and a lid out of sight above
    ss.lathe(bm, [(4.44 * math.cos(x), 27.6 + 1.7 * math.sin(x)) for x in [math.pi / 2 * i / 12 for i in range(12)]]
             + [(0.01, 29.3)], segs=96)
    ss.lathe(bm, [(r_in(hi), hi), (0.01, hi + 0.8)], segs=96)
    ss.new_obj("ForwardDome", bm, M("inner")).parent = root

    # Dispenser: truss base on the dome, track, side posts, retention frame on top of the stack.
    bm = bmesh.new()
    zt = TRACK_Z - 0.10
    dome_z = lambda x, y: 27.6 + 1.7 * math.sqrt(max(0.0, 1 - (x * x + y * y) / 4.44 ** 2))
    xs, ys = (-1.75, 0.0, 1.75), (-3.3, -1.6, 0.0, 1.6, 3.3)
    zb = 29.55
    for y in ys:
        for zz in (zb, zt - 0.08):
            ss.beam(bm, (xs[0], y, zz), (xs[-1], y, zz), 0.10)
        for x in xs:
            ss.beam(bm, (x, y, dome_z(x, y) - 0.05), (x, y, zt - 0.08), 0.10)
        ss.beam(bm, (xs[0], y, zb), (0, y, zt - 0.08), 0.07)
        ss.beam(bm, (0, y, zt - 0.08), (xs[-1], y, zb), 0.07)
    for x in xs:
        for zz in (zb, zt - 0.08):
            ss.beam(bm, (x, ys[0], zz), (x, ys[-1], zz), 0.10)
        for y0, y1 in zip(ys, ys[1:]):
            ss.beam(bm, (x, y0, zb), (x, y1, zt - 0.08), 0.06)
    top = TRACK_Z + N_STACK * SAT["pitch"]
    for y in (-3.52, 3.52):
        for x in (-1.15, 1.15):
            ss.box(bm, (x, y, (zb + top + 1.2) / 2), (0.16, 0.12, top + 1.2 - zb))
            for i in range(N_STACK + 4):                               # the posts' notches, one per satellite
                ss.box(bm, (x, y - math.copysign(0.075, y), TRACK_Z + (i + 0.5) * SAT["pitch"]), (0.10, 0.05, 0.035))
        ss.beam(bm, (-1.15, y, top + 1.15), (1.15, y, top + 1.15), 0.12)
    for x in (-1.15, 1.15):
        ss.beam(bm, (x, -3.52, top + 1.15), (x, 3.52, top + 1.15), 0.12)
    ss.new_obj("Dispenser", bm, M("frame"), smooth=False).parent = root
    bm = bmesh.new()                                                   # track rails out to the slot, with rollers
    for y in (-2.4, -0.8, 0.8, 2.4):
        x_out = -math.sqrt((R - 0.47) ** 2 - y * y)      # short of the door's path
        ss.box(bm, ((x_out + 1.8) / 2, y, TRACK_Z - 0.07), (1.8 - x_out, 0.12, 0.08))
        x = x_out + 0.12
        while x < 1.7:
            bmesh.ops.create_cone(bm, cap_ends=True, segments=16, radius1=0.035, radius2=0.035, depth=0.16,
                                  matrix=Matrix.Translation((x, y, TRACK_Z - 0.035)) @ Matrix.Rotation(math.pi / 2, 4, "X"))
            x += 0.3
    ss.new_obj("Track", bm, M("alu"), smooth=False).parent = root
    bm = bmesh.new()
    for y in (-3.0, 0.0, 3.0):
        ss.beam(bm, (-1.5, y, 0.08), (1.5, y, 0.08), 0.12)
    for x in (-1.5, -0.5, 0.5, 1.5):
        ss.beam(bm, (x, -3.4, 0.08), (x, 3.4, 0.08), 0.12)
    fr = ss.new_obj("RetentionFrame", bm, M("retain"), smooth=False)
    fr.parent = root
    fr.location = (0, 0, top)


# --- Starlink V3 --------------------------------------------------------------------------------------------------------
def slab(bm, uvl, c, size, mat_i, uv_off=(0, 0)):
    """An axis-aligned box whose UVs are in metres (x along v, y along u)."""
    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation(c) @ Matrix.Diagonal((*size, 1.0)))
    for f in {f for v in ret["verts"] for f in v.link_faces}:
        f.material_index = mat_i
        for l in f.loops:
            p = l.vert.co - Vector(c)
            l[uvl].uv = (p.y + size[1] / 2 + uv_off[0], p.x + size[0] / 2 + uv_off[1])
    return ret["verts"]


SAT_MATS = ("alu", "dark", "white", "lens", "cells", "antenna", "blanket", "board", "silver")


def disc(bm, uvl, c, r, h, mat_i, seg=40, tilt=None):
    """An upright cylinder: round openings, hubs and dish rims."""
    m = Matrix.Translation(c) @ (tilt or Matrix.Identity(4))
    ret = bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r, depth=h, matrix=m)
    for f in {f for v in ret["verts"] for f in v.link_faces}:
        f.material_index = mat_i


def sat_mesh(kind):
    """kind: 'bus', 'fold' (one fold of a solar blanket), 'board' (a pale end board), 'dish', 'boom', 'stowed' (all in one).

    Shape read off Starlink's and HEO's photos of V3s in orbit: a bright flat bus in three bays, round dishes on short
    arms at the corners, and two long dark blankets with many cross folds, a pale board at each end, on thin booms."""
    me = bpy.data.meshes.get("V3_" + kind)
    if me:
        return me
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    A, D_, W_, L, C, P, B_, E, S = range(9)
    w, d, b = SAT["w"], SAT["d"], SAT["body"]
    ln, pw = WING["len"], WING["w"]
    if kind == "fold":                        # origin on the hinge line, runs +X, cells up
        slab(bm, uv, (ln / 2, 0, 0.0), (ln - 0.02, pw, 0.0016), B_)
        n = 4                                 # each blanket is stitched from strips, so four cell strips across
        for i in range(n):
            y = (i + 0.5) / n * pw - pw / 2
            slab(bm, uv, (ln / 2, y, 0.0012), (ln - 0.07, pw / n - 0.05, 0.0010), C)
    elif kind == "board":
        slab(bm, uv, (ln / 2, 0, 0.0), (ln - 0.02, pw + 0.10, 0.0025), E)
        for y in (-pw / 3, 0.0, pw / 3):      # three fittings along the board
            slab(bm, uv, (ln / 2, y, 0.0), (0.42, 0.34, 0.0036), A)
        for x in (0.03, ln - 0.03):
            slab(bm, uv, (x, 0, 0.0), (0.03, pw + 0.10, 0.0036), A)
    elif kind == "boom":                      # a unit length along +X, stretched as it goes out
        ss.beam(bm, (0, 0, 0), (1, 0, 0), 0.045)
        for f in bm.faces:
            f.material_index = A
    elif kind == "dish":                      # hinge line at the origin, dish out along +X, open side up
        r, x0 = SAT["dish_r"], SAT["dish_r"] + 0.10
        rows = []
        for i in range(9):
            q = r * i / 8
            rows.append([bm.verts.new((x0 + q * math.cos(k / 48 * math.tau), q * math.sin(k / 48 * math.tau),
                                       0.012 + 0.036 * (i / 8) ** 2)) for k in range(48)] if i
                        else [bm.verts.new((x0, 0, 0.012))])
        for i in range(8):
            for k in range(48):
                j = (k + 1) % 48
                f = (rows[0][0], rows[1][k], rows[1][j]) if i == 0 else (rows[i][k], rows[i + 1][k], rows[i + 1][j], rows[i][j])
                bm.faces.new(f).material_index = W_
        disc(bm, uv, (x0, 0, 0.004), 0.16, 0.014, D_)
        disc(bm, uv, (x0, 0, 0.040), 0.06, 0.022, D_)                                      # feed
        for s in (-1, 1):
            ss.beam(bm, (x0 + 0.02, s * 0.03, 0.03), (x0 - r * 0.9, s * r * 0.35, 0.036), 0.012)
        slab(bm, uv, (x0 / 2, 0, 0.004), (x0, 0.12, 0.016), A)                             # arm
        slab(bm, uv, (0, 0, 0.004), (0.07, 0.36, 0.04), A)                                 # hinge
    elif kind == "bus":
        slab(bm, uv, (0, 0, b / 2), (d - 0.06, w - 0.06, b * 0.80), W_)                    # flat body
        for sx in (-1, 1):                                                                 # edge rails, corner fittings
            slab(bm, uv, (sx * (d / 2 - 0.02), 0, b / 2), (0.05, w, b), A)
            for y in (-w / 2 + 0.07, -1.4, 1.4, w / 2 - 0.07):
                slab(bm, uv, (sx * (d / 2 - 0.03), y, 0.12), (0.10, 0.12, SAT["pitch"] - 0.012), A)
            for y in (-2.35, -0.7, 0.7, 2.35):                                             # dark avionics along the edge
                slab(bm, uv, (sx * (d / 2 + 0.002), y, b / 2), (0.02, 1.15, b * 0.5), D_)
        for sy in (-1, 1):
            slab(bm, uv, (0, sy * (w / 2 - 0.02), b / 2), (d, 0.05, b), A)
            slab(bm, uv, (0, sy * (w / 2 + 0.004), b / 2), (d * 0.8, 0.02, b * 0.6), D_)
        for i in range(4):                                                                 # antenna panels underneath
            slab(bm, uv, (0, -w / 2 + 0.85 + i * (w - 1.7) / 3, 0.012), (d - 0.36, 1.48, 0.03), P)
        bay = (w - 0.24) / 3                                                               # the deck: three bright bays
        for i in (-1, 0, 1):
            for sx in (-1, 1):
                slab(bm, uv, (sx * (d - 0.2) / 4, i * bay, b - 0.004), ((d - 0.2) / 2 - 0.05, bay - 0.13, 0.016), S)
        for y in (-bay / 2, bay / 2):
            slab(bm, uv, (0, y, b - 0.002), (d - 0.12, 0.10, 0.012), D_)
        slab(bm, uv, (0, 0, b), (0.05, w - 0.3, 0.018), A)
        for x, y, r in ((-0.55, 0.45, 0.26), (0.55, 0.45, 0.26), (0.0, -0.75, 0.20)):      # round dark openings
            disc(bm, uv, (x, y, b + 0.006), r + 0.04, 0.010, A)
            disc(bm, uv, (x, y, b + 0.008), r, 0.012, L)
        for sx, sy in ((-1, -1), (1, 1)):                                                  # laser terminals
            slab(bm, uv, (sx * (d / 2 - 0.22), sy * 1.85, b + 0.03), (0.22, 0.26, 0.08), D_)
            slab(bm, uv, (sx * (d / 2 - 0.10), sy * 1.85, b + 0.035), (0.03, 0.14, 0.06), L)
    elif kind == "stowed":                                                                 # one mesh, for the full stack
        for part, m in _sat_parts(0.0):
            tmp = sat_mesh(part).copy()
            tmp.transform(m)
            bm.from_mesh(tmp)
            bpy.data.meshes.remove(tmp)
    else:
        raise KeyError(kind)
    me = bpy.data.meshes.new("V3_" + kind)
    if kind not in ("stowed", "dish"):
        bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    for k in SAT_MATS:
        me.materials.append(M(k))
    return me


def link(me, name, parent=None):
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    o.parent = parent
    return o


def sat_stowed(loc, rot=(0, 0, 0)):
    o = link(sat_mesh("stowed"), "StarlinkV3")
    o.location, o.rotation_euler = loc, [math.radians(a) for a in rot]
    return o


def _ease(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3.0 - 2.0 * x)


# How one opens, as fractions of the whole: the dishes swing out at the corners, the two folded blankets ride out on
# their booms and tip up, then both blankets stretch out together. The order follows the film Ram linked (a concept
# film); SpaceX hasn't shown the sequence.
UNFOLD = {"dish": (0.0, 0.20), "boom": (0.12, 0.34), "tip": (0.28, 0.42), "wing": (0.40, 1.0)}


def unfold_stage(u, k):
    a, b = UNFOLD[k]
    return _ease((u - a) / (b - a))


def wing_folds(open_):
    """(x, z, angle) of each fold of a wing in its own frame, the first board's middle at the origin. Pure maths."""
    a = math.radians(89.8 - 82.8 * open_)               # each fold's angle off flat: 7 degrees when open, so folds show
    ln = WING["len"]
    x, z, out = -ln / 2 * math.cos(a), -ln / 2 * math.sin(a), []
    for k in range(WING["n"] + 2):
        s = a if k % 2 == 0 else -a
        out.append((x, z, s))
        x, z = x + ln * math.cos(s), z + ln * math.sin(s)
    return out


def _sat_parts(u):
    """Every part of one satellite as (mesh kind, matrix) with u 0 folded .. 1 open, bus frame."""
    T, Rt = Matrix.Translation, Matrix.Rotation
    b, d = SAT["body"], SAT["d"]
    parts = [("bus", Matrix.Identity(4))]
    swing = unfold_stage(u, "dish")
    for sx in (-1, 1):
        side = Matrix.Identity(4) if sx > 0 else Rt(math.pi, 4, "Z")
        for sy in (-1, 1):                              # folded, the dish lies inboard on the deck; it hinges over the edge
            parts.append(("dish", side @ T((d / 2 - 0.02, sy * SAT["dish_y"], b + 0.020)) @ Rt(-math.pi + math.radians(155) * swing, 4, "Y")
                          @ Rt(math.pi, 4, "X")))
        out, tip, open_ = (unfold_stage(u, k) for k in ("boom", "tip", "wing"))
        x = 0.56 + (d / 2 + WING["boom"] - 0.56) * out
        z = b + 0.045 + 0.10 * out
        for y in (-0.55, 0.55):
            parts.append(("boom", side @ T((0.10, y, b + 0.022)) @ Rt(-math.atan2(z - b - 0.022, x - 0.10) * out, 4, "Y")
                          @ Matrix.Diagonal((x - 0.10, 1, 1, 1))))
        frame = side @ T((x, 0, z)) @ Rt(-math.pi / 2 * (1.0 - tip), 4, "Y")
        folds = wing_folds(open_)
        for k, (fx, fz, a) in enumerate(folds):
            kind = "board" if k in (0, len(folds) - 1) else "fold"
            parts.append((kind, frame @ T((fx, 0, fz)) @ Rt(-a, 4, "Y")))
    return parts


_PARTS = {}     # satellite name -> its part objects, in _sat_parts order


def sat_deployed(loc, rot=(0, 0, 0), unfold=1.0):
    """A satellite made of moving parts; set_unfold opens it."""
    root = link(None, "StarlinkV3_deployed")
    root.location, root.rotation_euler = loc, [math.radians(a) for a in rot]
    _PARTS[root.name] = [link(sat_mesh(kind), "V3Part_" + kind, root) for kind, _ in _sat_parts(0.0)]
    set_unfold(root, unfold)
    return root


def set_unfold(root, unfold):
    """0 folded flat .. 1 dishes out and both solar blankets stretched."""
    for o, (_, m) in zip(_PARTS[root.name], _sat_parts(min(1.0, max(0.0, unfold)))):
        o.matrix_basis = m


def stack_in_dispenser(first_out=0.0, n=N_STACK):
    """The stack on the track; the lowest has slid out toward -X by first_out metres."""
    sats = []
    for i in range(n):
        sats.append(sat_stowed((-first_out if i == 0 else 0, 0, TRACK_Z + i * SAT["pitch"])))
    return sats


# --- Space: the Earth, thin blue limb, sun and fill ------------------------------------------------------------------------
def orbit_world(down, sun_from, alt=275e3, sun=6.0, seed=0.0, limb=1.0):
    """down: direction to the Earth's centre. sun_from: direction toward the sun. The sky, curved Earth and sun come
    from flight16_sky.altitude_world, the same background as the film's high-altitude shots: a black sky, a thin
    limb that glows toward the sun and fades on the far side. Film altitude is 275 km (mission assumption);
    the separate stills used 250 km, which is also ASSUMED."""
    import flight16_sky as sky                                # Ram's v2 notes: limb lit on the sun side, dark away
    return sky.altitude_world(alt, sun_from, down=down, seed=seed, sun=sun, glow=limb)


def mat_orbit_earth(seed):
    """The film's ocean, coast and cloud colours, with the noise at true scale and broken into weather systems."""
    m = bpy.data.materials.new("OrbitEarth")
    nt, out = ss._nodes(m)
    N, Lk = nt.nodes.new, nt.links.new
    geo = N("ShaderNodeTexCoord")
    mp = N("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1e-6,) * 3             # to thousands of km
    mp.inputs["Location"].default_value = (seed, seed * 0.7, -seed)
    Lk(geo.outputs["Object"], mp.inputs[0])

    def noise(scale, detail, rough, vec, dist=0.0):
        n = N("ShaderNodeTexNoise")
        for k, v in (("Scale", scale), ("Detail", detail), ("Roughness", rough), ("Distortion", dist)):
            n.inputs[k].default_value = v
        Lk(vec, n.inputs["Vector"])
        return n.outputs[0]

    def rng(v, a, b, c=0.0, d=1.0):
        n = N("ShaderNodeMapRange")
        n.interpolation_type = "SMOOTHSTEP"
        for k, x in (("From Min", a), ("From Max", b), ("To Min", c), ("To Max", d)):
            n.inputs[k].default_value = x
        Lk(v, n.inputs["Value"])
        return n.outputs[0]

    def mul(a, b):
        n = N("ShaderNodeMath")
        n.operation = "MULTIPLY"
        Lk(a, n.inputs[0])
        Lk(b, n.inputs[1])
        return n.outputs[0]

    def mix(f, a, b):
        n = N("ShaderNodeMix")
        n.data_type = "RGBA"
        ins = {i.identifier: i for i in n.inputs}
        Lk(f, ins["Factor_Float"])
        for k, x in (("A_Color", a), ("B_Color", b)):
            if isinstance(x, tuple):
                ins[k].default_value = (*x, 1)
            else:
                Lk(x, ins[k])
        return next(o for o in n.outputs if o.identifier == "Result_Color")
    v = mp.outputs[0]
    land = rng(noise(2.2, 12, 0.55, v), 0.575, 0.585)
    ground = mix(rng(noise(14, 8, 0.6, v), 0.4, 0.6), (0.20, 0.17, 0.11), (0.07, 0.10, 0.05))
    base = mix(land, mix(rng(noise(3, 4, 0.5, v), 0.35, 0.65), (0.008, 0.030, 0.085), (0.012, 0.050, 0.11)), ground)
    systems = rng(noise(3.0, 4, 0.55, v, 0.2), 0.40, 0.62)
    cloud = mul(systems, rng(noise(17, 15, 0.66, v, 0.25), 0.42, 0.66))
    base = mix(cloud, base, (0.80, 0.82, 0.85))
    lw = N("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.5
    base = mix(rng(lw.outputs["Facing"], 0.35, 1.0, 0.05, 0.85), base, (0.20, 0.36, 0.70))
    d = N("ShaderNodeBsdfDiffuse")
    Lk(base, d.inputs[0])
    Lk(d.outputs[0], out.inputs["Surface"])
    return m


def area(name, loc, target, size, watts, color=(1, 1, 1), camera=False):
    l = bpy.data.lights.new(name, "AREA")
    l.shape, l.size, l.size_y = "RECTANGLE", size[0], size[1]
    l.energy, l.color = watts, color
    o = bpy.data.objects.new(name, l)
    bpy.context.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    o.visible_camera = camera
    return o


def bay_lights(watts=60.0):
    """Work lights inside the bay, as in the onboard views of the slot."""
    for y in (-3.0, 3.0):
        area("BayLight", (-3.05, y * 0.8, 34.5), (-2.2, y * 0.4, 30.5), (0.15, 1.2), watts, (1.0, 0.95, 0.88))
        area("BayLightAft", (2.9, y * 0.8, 33.5), (0.5, y * 0.3, 30.5), (0.4, 1.6), watts * 2, (1.0, 0.95, 0.88))
    area("SlotLight", (2.6, 0, 30.1), (-4, 0, 30.6), (4.5, 0.25), watts, (1.0, 0.95, 0.88))


def look(pos, target, lens, up=(0, 0, 1), fstop=0.0, focus=None):
    cam = ss.camera(pos, target, lens, fstop, focus)
    f = (Vector(target) - Vector(pos)).normalized()
    x = f.cross(Vector(up)).normalized()
    cam.rotation_euler = Matrix((x, x.cross(f), -f)).transposed().to_euler()
    cam.data.clip_start, cam.data.clip_end = 0.1, 2.0e7
    return cam




# --- Film integration ------------------------------------------------------------------------------------------------
ASSUMPTIONS = {
    "door_m": (DOOR["w"], DOOR["h"], DOOR["z"]),
    "sat_folded_m": (SAT["w"], SAT["d"], SAT["pitch"]),
    "wing_folds": (WING["n"], WING["len"], WING["w"]),
    "stack": N_STACK,
    "stack_basis": "24 deployed, as Ram asked; ASSUMED for Flight 16",
    "deploy_timing": "one every 0.75 s at 8.5 m/s (film timing; real releases ~68 s apart)",
    "orbit_km": 275,
    "door_motion": "in 0.30 m then up 1.10 m behind the skin (ASSUMED)",
}


def attach_payload_hardware(ship_root, cut=False, lights=True):
    """Open the film ship and add the Pez door, bay and dispenser. Returns the hardware dict."""
    root, door = open_up_ship(ship_root, cut=cut)
    sats = stack_in_dispenser(0.0, N_STACK)
    for ob in sats:
        ob.parent = root
    if lights:
        bay_lights(70.0)
    return {
        "root": root,
        "door": door,
        "hinge": door,
        "sats": sats,
        "deployed": {},
        "cut": cut,
        "placeholder": False,
        "assumptions": ASSUMPTIONS,
        "note": "ASSUMED door 7.0 x 0.95 m at z=30.6; stack of 24",
    }


def set_door_open(hardware, frac):
    """0 closed .. 1 open. Path is ASSUMED: straight in, then up behind the hull."""
    pose_door(hardware["door"], min(1.0, max(0.0, frac)))


def attach_starlink(index, ship_root):
    """One stowed Starlink V3, parented to the ship. Size is ASSUMED (SAT)."""
    ob = sat_stowed((0.0, 0.0, TRACK_Z + index * SAT["pitch"]))
    # Parent to the same root the door uses, so the sat stays in ship axes.
    steel = _ship_mesh(ship_root, "_Steel")
    ob.parent = steel.parent
    ob.name = f"StarlinkV3_{index:02d}"
    return ob


def stack_in_bay(sats, first_out=0.0):
    """Park the stack on the dispenser track. first_out slides the lowest sat toward the slot."""
    for i, ob in enumerate(sats):
        ob.hide_render = False
        ob.location = (-first_out if i == 0 else 0.0, 0.0, TRACK_Z + i * SAT["pitch"])
        ob.rotation_euler = (0.0, 0.0, 0.0)


def _deployed_for(hardware, index, parent):
    got = hardware["deployed"].get(index)
    if got is None:
        got = sat_deployed((0.0, 0.0, 0.0), unfold=0.0)
        got.parent = parent
        hardware["deployed"][index] = got
    return got


def _set_hidden(ob, hidden):
    ob.hide_render = hidden
    for c in ob.children_recursive:
        c.hide_render = hidden


# Film timing for the deploy, ASSUMED. Real Starlink releases are about 68 s apart; the film compresses that so the
# whole stack of 24 goes out in one shot. Each satellite leaves the slot at SPEED and keeps drifting, so the ones out
# first are furthest away and the stack reads as a train in a line, ~GAP * SPEED apart, never on top of each other.
DEPLOY = {
    "gap": 0.75,          # s between releases
    "speed": 11.0,        # m/s out of the slot (film timing), never slowing: 8 m between one and the next
    "rise": 0.30,         # m/s slow climb, the same for all, so the line stays straight
    "scatter": 0.015,     # m/s of random sideways drift per satellite: they hold the line
    "spin": 3.0,          # deg/s of random tumble at most, as the onboard cameras show
    "drop": (0.46, 0.70), # s after a release: the stack steps down one satellite onto the track
    "unfold": False,      # they leave folded and stay folded near the ship, as on the Flight 14 to 16 cameras
    "unfold_at": 1.9,     # s after release the arrays start to open, when "unfold" is on
    "unfold_for": 1.7,    # s to open fully
}


def deploy_state(i, t, t0):
    """Where satellite i is at time t (deploy starts at t0), in ship axes: (released, location, rotation, unfold).

    Pure maths, no Blender, so tests can check the spacing."""
    rel = t0 + i * DEPLOY["gap"]
    age = t - rel
    if age < 0.0:
        return False, None, None, 0.0
    rng = random.Random(1000 + i)
    side, rise = rng.uniform(-1, 1) * DEPLOY["scatter"], DEPLOY["rise"]
    spin = [rng.uniform(-1, 1) * DEPLOY["spin"] for _ in range(3)]
    x0 = -0.35 if i == 0 else 0.0                                # the first one waits part-way out on the track
    if age < 0.12:                                               # the dispenser's push: up to speed in 0.12 s
        x = x0 - DEPLOY["speed"] * age * age / 0.24
    else:
        x = x0 - DEPLOY["speed"] * (age - 0.06)
    drift = max(0.0, age - 0.5)                                  # free of the slot, the drift starts
    loc = (x, side * drift, TRACK_Z + rise * drift)
    rot = tuple(math.radians(w * drift) for w in spin)
    if not DEPLOY["unfold"]:
        return True, loc, rot, 0.0
    unfold = (age - DEPLOY["unfold_at"]) / DEPLOY["unfold_for"]
    unfold = min(1.0, max(0.0, unfold))
    return True, loc, rot, unfold * unfold * (3.0 - 2.0 * unfold)


def stack_drop(t, t0, n):
    """How many satellites the waiting stack has stepped down by at time t (smoothly)."""
    d0, d1 = DEPLOY["drop"]
    k = 0.0
    for j in range(n):
        u = (t - (t0 + j * DEPLOY["gap"] + d0)) / (d1 - d0)
        if u <= 0.0:
            break
        u = min(1.0, u)
        k += u * u * (3.0 - 2.0 * u)
    return k


def deploy_duration(n=N_STACK):
    """Seconds from the first release until the last satellite is well clear (or its arrays are open)."""
    if not DEPLOY["unfold"]:
        return (n - 1) * DEPLOY["gap"] + 2.0
    return (n - 1) * DEPLOY["gap"] + DEPLOY["unfold_at"] + DEPLOY["unfold_for"]


def pose_deployed_sats(sats, t, t0, interval=None, hardware=None):
    """Release the stack one satellite at a time through the slot; each drifts out in a line and then opens its arrays.

    interval is kept for older callers; DEPLOY["gap"] sets the film timing."""
    parent = sats[0].parent if sats else None
    drop = stack_drop(t, t0, len(sats))
    n_out = 0
    for i, ob in enumerate(sats):
        out, loc, rot, unfold = deploy_state(i, t, t0)
        dep = hardware["deployed"].get(i) if hardware is not None else None
        if not out:                                              # still in the stack, which steps down as each leaves
            _set_hidden(ob, False)
            ob.location = (-0.35 if i == 0 else 0.0, 0.0, TRACK_Z + max(0.0, i - drop) * SAT["pitch"])
            ob.rotation_euler = (0.0, 0.0, 0.0)
            if dep is not None:
                _set_hidden(dep, True)
            continue
        n_out += 1
        if unfold <= 0.0 or hardware is None:                    # flat and folded, sliding out
            _set_hidden(ob, False)
            ob.location, ob.rotation_euler = loc, rot
            if dep is not None:
                _set_hidden(dep, True)
            continue
        _set_hidden(ob, True)
        bus = _deployed_for(hardware, i, parent)
        _set_hidden(bus, False)
        bus.location, bus.rotation_euler = loc, rot
        set_unfold(bus, unfold)
    return n_out


# --- Signal links to ground gateways (optional, film dressing) ----------------------------------------------------------
def _beam_material():
    m = bpy.data.materials.get("SignalBeam")
    if m:
        return m
    m = bpy.data.materials.new("SignalBeam")
    nt, out = ss._nodes(m)
    N, Lk = nt.nodes.new, nt.links.new
    tc, info = N("ShaderNodeTexCoord"), N("ShaderNodeObjectInfo")
    sep = N("ShaderNodeSeparateXYZ")
    Lk(tc.outputs["Object"], sep.inputs[0])                      # z runs 0 at the satellite to 1 at the gateway
    phase = N("ShaderNodeValue")
    phase.name = "Phase"
    def math_(op, a, b):
        n = N("ShaderNodeMath")
        n.operation = op
        for k, v in enumerate((a, b)):
            if isinstance(v, (int, float)):
                n.inputs[k].default_value = v
            else:
                Lk(v, n.inputs[k])
        return n.outputs[0]
    # A pulse travels down each beam toward the Earth; a log scale keeps it visible near the satellite.
    z = math_("POWER", sep.outputs["Z"], 0.18)
    u = math_("FRACT", math_("SUBTRACT", math_("ADD", z, info.outputs["Random"]), phase.outputs[0]), 0.0)
    pulse = math_("POWER", math_("SUBTRACT", 1.0, math_("ABSOLUTE", math_("SUBTRACT", u, 0.5), 0.0)), 18.0)
    bw = N("ShaderNodeRGBToBW")
    Lk(info.outputs["Color"], bw.inputs[0])                      # object colour carries the fade in
    strength = math_("MULTIPLY", math_("ADD", 0.35, math_("MULTIPLY", pulse, 7.0)), bw.outputs[0])
    # Tail 1 (black-sky deploy): a short shaft of light that fades out below the satellite instead of reaching the
    # ground. Tail 0 keeps the full beam to the gateway.
    tail = N("ShaderNodeValue")
    tail.name = "Tail"
    tail.outputs[0].default_value = 0.0
    fade = math_("POWER", math_("MAXIMUM", math_("SUBTRACT", 1.0, sep.outputs["Z"]), 0.0), 2.0)
    keep = math_("ADD", math_("MULTIPLY", tail.outputs[0], math_("SUBTRACT", fade, 1.0)), 1.0)   # 1 - tail*(1-fade)
    strength = math_("MULTIPLY", strength, keep)
    em = N("ShaderNodeEmission")
    em.inputs["Color"].default_value = (0.18, 0.62, 1.0, 1)
    Lk(strength, em.inputs["Strength"])
    tr = N("ShaderNodeBsdfTransparent")
    add = N("ShaderNodeAddShader")
    Lk(tr.outputs[0], add.inputs[0])
    Lk(em.outputs[0], add.inputs[1])
    Lk(add.outputs[0], out.inputs["Surface"])
    return m


def _camera_only(ob):
    for k in ("visible_diffuse", "visible_glossy", "visible_shadow", "visible_transmission", "visible_volume_scatter"):
        ss.setp(ob, k, False)


GATEWAYS = [(-140e3, 30e3), (-60e3, -70e3), (-190e3, -120e3), (20e3, 60e3), (-100e3, 140e3), (-230e3, 10e3)]
# Ground gateway sites, ASSUMED film dressing: metres across the ground from the deploy's nadir point (x, y in
# ship axes), so their beams fall inside the deploy shot's frame. Not real SpaceX gateway locations.


BEAM_TAIL = {"len": 40.0, "end_r": 1.6}   # m: the short shaft under each satellite on the black-sky deploy (ASSUMED)


def add_gateway_links(hardware, earth_name="Earth", centre=None, show_gateways=True, tail=False):
    """Thin beams from each opened satellite to a ground gateway, and a glow at each gateway. Film dressing only.

    centre: the Earth's centre when no Earth object is in the scene (the black-sky deploy). show_gateways False keeps
    the ground glows out of frame, so only the beams leaving the satellites show. tail True draws each beam as a
    short shaft of light (BEAM_TAIL) that fades out below its satellite, pointed at its gateway."""
    earth = bpy.data.objects.get(earth_name)
    c = Vector(centre) if centre is not None else earth.location.copy()
    re = 6.371e6
    nadir = -c.normalized()                                      # up at the deploy point
    ax = Vector((1, 0, 0))
    ax = (ax - nadir * ax.dot(nadir)).normalized()
    ay = nadir.cross(ax)
    gws = []
    for k, (gx, gy) in enumerate(GATEWAYS):
        p = c + (nadir * re + ax * gx + ay * gy).normalized() * re
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=8, radius=1800.0)
        g = ss.new_obj(f"Gateway_{k}", bm, _beam_material())
        g.location, g.color = p, (0, 0, 0, 1)
        _camera_only(g)
        gws.append(g)
    beams = []
    for i in range(N_STACK):
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=False, segments=10, radius1=0.03, radius2=110.0, depth=1.0,
                              matrix=Matrix.Translation((0, 0, 0.5)))
        b = ss.new_obj(f"SignalBeam_{i:02d}", bm, _beam_material())
        b.color = (0, 0, 0, 1)
        b.hide_render = True
        _camera_only(b)
        beams.append(b)
    bpy.data.materials["SignalBeam"].node_tree.nodes["Tail"].outputs[0].default_value = 1.0 if tail else 0.0
    hardware["links"] = {"beams": beams, "gateways": gws, "show_gateways": show_gateways, "tail": tail}
    return hardware["links"]


def pose_gateway_links(hardware, t, t0, period=1.6):
    """Beams fade in after a satellite's arrays are open; each locks onto one gateway."""
    links = hardware.get("links")
    if not links:
        return
    bpy.context.view_layer.update()
    nodes = bpy.data.materials["SignalBeam"].node_tree.nodes
    nodes["Phase"].outputs[0].default_value = (t / period) % 1.0
    glow = [0.0] * len(links["gateways"])
    for i, beam in enumerate(links["beams"]):
        out, _, _, unfold = deploy_state(i, t, t0)
        bus = hardware["deployed"].get(i)
        fade = 0.0
        if out and unfold >= 1.0 and bus is not None:
            age_open = t - (t0 + i * DEPLOY["gap"] + DEPLOY["unfold_at"] + DEPLOY["unfold_for"])
            fade = min(1.0, max(0.0, (age_open - 0.2) / 0.8))
        if fade <= 0.0:
            beam.hide_render = True
            continue
        g = links["gateways"][i % len(links["gateways"])]
        s = bus.matrix_world.translation
        d = g.location - s
        beam.hide_render = False
        beam.location = s
        beam.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
        if links.get("tail"):
            r = BEAM_TAIL["end_r"] / 110.0                       # the cone opens to 110 m at full length
            beam.scale = (r, r, BEAM_TAIL["len"])
        else:
            beam.scale = (1.0, 1.0, d.length)
        beam.color = (fade, fade, fade, 1)
        glow[i % len(glow)] = max(glow[i % len(glow)], fade)
    for g, f in zip(links["gateways"], glow):
        g.color = (f, f, f, 1)
        g.hide_render = f <= 0.0 or not links.get("show_gateways", True)


def light_orbit(down=(-0.42, 0.28, -0.87), sun_from=(-0.50, -0.58, 0.64), seed=2.1):
    """Curved Earth and sun for the orbital shots. Altitude 275 km is the film assumption."""
    orbit_world(down=down, sun_from=sun_from, alt=275e3, seed=seed)
    area("Fill", (-28, -22, 48), (-8, 0, 30), (22, 22), 4200, (0.85, 0.91, 1.0))


def light_black_sky(sun_from=(-0.48, -0.58, 0.66), sun=6.0):
    """The deploy's light (Ram's v2 note): the black of the sky with no Earth in frame, the sun on Starship and the
    satellites, and a soft neutral fill so the ship's shadow side still reads against the black."""
    import flight16_sky as sky
    so = sky.black_sky_world(sun_from, sun=sun)
    area("Fill", (-28, -22, 48), (-8, 0, 30), (22, 22), 1600, (0.95, 0.96, 1.0))
    return so


# --- Light from the satellites (deploy on a black sky) ------------------------------------------------------------------
BEACON = {
    "radius": 0.10,        # m, the glowing light on top of each bus (film dressing, ASSUMED)
    "strength": 400.0,     # emission strength, so each reads as a bright point against the black
    "watts": 60.0,         # a small lamp at each beacon, so its light falls on the satellite's own arrays
    "color": (0.80, 0.92, 1.0),
    "fade": 0.5,           # s to come on after the satellite leaves the slot
    "offset": 0.07,        # m above the bus
}


def _beacon_material():
    m = bpy.data.materials.get("SatBeacon")
    if m:
        return m
    m = bpy.data.materials.new("SatBeacon")
    nt, out = ss._nodes(m)
    info = nt.nodes.new("ShaderNodeObjectInfo")
    bw = nt.nodes.new("ShaderNodeRGBToBW")                        # object colour carries the fade in
    nt.links.new(info.outputs["Color"], bw.inputs[0])
    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    nt.links.new(bw.outputs[0], mul.inputs[0])
    mul.inputs[1].default_value = BEACON["strength"]
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*BEACON["color"], 1)
    nt.links.new(mul.outputs[0], em.inputs["Strength"])
    nt.links.new(em.outputs[0], out.inputs["Surface"])
    return m


def add_sat_beacons(hardware):
    """A glowing light on each satellite, with a small lamp, so the satellites light up against the black sky."""
    beacons = []
    for i in range(N_STACK):
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=8, radius=BEACON["radius"])
        b = ss.new_obj(f"SatBeacon_{i:02d}", bm, _beacon_material())
        b.color = (0, 0, 0, 1)
        b.hide_render = True
        ss.setp(b, "visible_shadow", False)
        lamp = bpy.data.objects.new(f"SatBeaconLamp_{i:02d}", bpy.data.lights.new(f"SatBeaconLamp_{i:02d}", "POINT"))
        bpy.context.collection.objects.link(lamp)
        lamp.data.color, lamp.data.energy = BEACON["color"], 0.0
        ss.setp(lamp.data, ("shadow_soft_size", "radius"), BEACON["radius"])
        lamp.hide_render = True
        beacons.append((b, lamp))
    hardware["beacons"] = beacons
    return beacons


def beacon_level(i, t, t0):
    """0..1: how far satellite i's light has come on at time t. Pure maths, for the tests."""
    rel = t0 + i * DEPLOY["gap"]
    return min(1.0, max(0.0, (t - rel) / BEACON["fade"]))


def pose_sat_beacons(hardware, sats, t, t0):
    """Each satellite's light comes on as it leaves the slot and rides on top of it, stowed or open."""
    beacons = hardware.get("beacons")
    if not beacons:
        return
    bpy.context.view_layer.update()
    for i, (b, lamp) in enumerate(beacons):
        level = beacon_level(i, t, t0)
        bus = hardware["deployed"].get(i)
        host = bus if (bus is not None and not bus.hide_render) else sats[i]
        if level <= 0.0 or host.hide_render:
            b.hide_render = lamp.hide_render = True
            continue
        p = host.matrix_world @ Vector((0.0, 0.0, SAT["body"] + BEACON["offset"]))
        b.location = lamp.location = p
        b.color = (level, level, level, 1)
        lamp.data.energy = BEACON["watts"] * level
        b.hide_render = lamp.hide_render = False
