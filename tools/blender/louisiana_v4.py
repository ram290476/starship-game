"""Starship V4 for the Flight 92 film, and the paths it flies (Ram's asks, Dec 31, 2026).

V4 is the V3 of starship_scene.py with a longer booster and 18 m more tank in the ship: about 80.5 m + 70 m = 150 m. Musk
gave "~70m" for the ship, three more vacuum Raptors (nine in all) and "probably closer to 150m" for the stack (X, Nov 16,
2025). SpaceX's Louisiana video agrees with that split: the ship is 46% of the stack in it. SpaceX has published no V4
drawing, so the booster's length, its 33 engines and three grid fins, and the ring of six vacuum engines are assumptions.

Paths: neither SpaceX nor the FAA has published a trajectory for Louisiana. The headings are those worked out from the target
orbits (southeast over the open Gulf for 53 degrees, just west of south for a sun-synchronous orbit). Heights are the Flight 16
film's; the distances downrange are estimates.
"""
from __future__ import annotations

import bisect
import math

import bmesh
import bpy
import numpy as np

import starship_scene as ss

SHIP_H = 70.0
GROW = SHIP_H - 52.0             # on top of the V3 ship
BAND = (17.9, 26.9)              # a plain stretch of tank, one seam band long; two copies of it make the extra length
SATS_V3, PAYLOAD_V3, PAYLOAD_V4 = 60, 100.0, 200.0     # satellites (Ram), tonnes to low orbit (SpaceX's targets)
SATS = round(SATS_V3 * PAYLOAD_V4 / PAYLOAD_V3)


def ship_layout():
    """Three sea-level Raptors in the middle and six vacuum ones round them."""
    sl = [(math.cos(2 * math.pi * i / 3), math.sin(2 * math.pi * i / 3), False) for i in range(3)]
    return sl + [(3.1 * math.cos(math.pi * i / 3 + math.pi / 6), 3.1 * math.sin(math.pi * i / 3 + math.pi / 6), True) for i in range(6)]


def lengthen(root, down=False):
    """Give a finished V3 ship its longer tanks. Above BAND everything moves up by GROW; or, with `down`, everything
    below it moves down, so the payload bay stays where flight16_pez put it."""
    lo, hi = BAND
    step = GROW / 2
    for o in root.children_recursive:
        if o.parent is not root:
            continue
        z = o.location.z
        if o.type != "MESH":                                      # hinges and lamps move with what they are fixed to
            if o.type == "EMPTY" or z > 1.0:
                if down and z < lo:
                    o.location.z -= GROW
                elif not down and z > hi:
                    o.location.z += GROW
            continue
        if abs(z) > 0.01 or not len(o.data.vertices):
            continue
        zs = np.empty(3 * len(o.data.vertices), np.float32)
        o.data.vertices.foreach_get("co", zs)
        zs = zs[2::3]
        if (down and zs.min() > hi) or (not down and zs.max() < lo):
            continue
        bm = bmesh.new()
        bm.from_mesh(o.data)
        seen, copies = set(), []
        for v0 in bm.verts:
            if v0 in seen:
                continue
            island, todo = [], [v0]
            seen.add(v0)
            while todo:
                v = todo.pop()
                island.append(v)
                for e in v.link_edges:
                    w = e.other_vert(v)
                    if w not in seen:
                        seen.add(w)
                        todo.append(w)
            a, b = min(v.co.z for v in island), max(v.co.z for v in island)
            if b - a > 7.0:                                       # a hull or a pipe: it stretches
                for v in island:
                    if down and v.co.z < lo:
                        v.co.z -= GROW
                    elif not down and v.co.z > hi:
                        v.co.z += GROW
            elif lo < (a + b) / 2 <= hi:                          # a tile, a weld or a clamp in the band: repeat it
                copies += island
            elif down and (a + b) / 2 <= lo:
                for v in island:
                    v.co.z -= GROW
            elif not down and (a + b) / 2 > hi:
                for v in island:
                    v.co.z += GROW
        if copies:
            faces = {f for v in copies for f in v.link_faces}
            edges = {e for v in copies for e in v.link_edges}
            for k in (1, 2):
                got = bmesh.ops.duplicate(bm, geom=copies + list(edges) + list(faces))["geom"]
                bmesh.ops.translate(bm, vec=(0, 0, (-k if down else k) * step), verts=[g for g in got if isinstance(g, bmesh.types.BMVert)])
        bm.to_mesh(o.data)
        bm.free()


_v3_ship = ss.build_ship
long = True                      # False while a scene needs the V3 ship first, to cut its payload bay


def build_ship(*a, **k):
    root = _v3_ship(*a, **k)
    if long:
        lengthen(root)
    return root


ss.ship_layout, ss.build_ship = ship_layout, build_ship


# --- Paths ----------------------------------------------------------------------------------------------------------------
def smooth(keys):
    """A curve through (x, y) keys without overshoot (Fritsch-Carlson)."""
    xs, ys = [k[0] for k in keys], [k[1] for k in keys]
    d = [(ys[i + 1] - ys[i]) / (xs[i + 1] - xs[i]) for i in range(len(xs) - 1)]
    m = [d[0]] + [0.0 if a * b <= 0 else 2 * a * b / (a + b) for a, b in zip(d, d[1:])] + [d[-1]]

    def at(x):
        x = min(max(x, xs[0]), xs[-1])
        i = min(len(d) - 1, max(0, bisect.bisect_right(xs, x) - 1))
        h = xs[i + 1] - xs[i]
        u = (x - xs[i]) / h
        return ((1 + 2 * u) * (1 - u) ** 2 * ys[i] + u * (1 - u) ** 2 * h * m[i]
                + u * u * (3 - 2 * u) * ys[i + 1] + u * u * (u - 1) * h * m[i + 1])
    return at


CLIMB = 24.0                     # until then flight16_film.liftoff_height gives the height
_up = smooth([(CLIMB, 1057.4), (30, 1620), (40, 2950), (60, 7200), (100, 26000), (140, 56000), (200, 95000), (300, 130000), (400, 150000), (488, 163000)])
_out = smooth([(140, 60.0), (200, 170.0), (300, 420.0), (400, 800.0), (488, 1300.0)])
_back = smooth([(140, 60.0), (168, 91.0), (200, 108.0), (230, 98.0), (260, 74.0), (298, 42.0), (326, 19.0), (345, 6.5), (366, 0.35), (380, 0.0), (386, 0.0)])
_fall = smooth([(140, 56000), (190, 88000), (230, 98000), (260, 92000), (298, 61100), (312, 49800), (326, 37400), (340, 22000), (366, 2300)])
# Low down the way over the ground follows the height, so the line has no corner where the landing burn slows the fall.
_slant = smooth([(55, 0), (100, 0.5), (300, 20), (650, 90), (1050, 205), (2700, 700), (5900, 1700), (9800, 3050), (17709, 6500)])
AZIMUTH = {"southeast": 136.0, "south": 189.0}


def heading(name):
    a = math.radians(AZIMUTH[name])
    return math.sin(a), math.cos(a)                               # +x is east and +y north


def climb(t, height):
    """(downrange, height) in metres of a launch at T+ t. `height`: the film's height near the pad."""
    out = 60000.0 * (max(0.0, t) / 140.0) ** 3.2 if t < 140.0 else 1000.0 * _out(t)
    return out, height(t) if t < CLIMB else _up(t)


def home(t, height):
    """The same for the booster on its way back, down to `height` from its landing burn on."""
    k = min(1.0, max(0.0, (t - 340.0) / 26.0))
    z = height(t) if t >= 366.0 else _fall(t) + (height(366.0) - 2300.0) * k * k
    return (1000.0 * _back(t) if t < 345.0 else _slant(z)), z


def mat_line(name, rgb, strength=1.6):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m["no_haze"] = True
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    em, out = nt.nodes.new("ShaderNodeEmission"), nt.nodes.new("ShaderNodeOutputMaterial")
    em.inputs["Color"].default_value, em.inputs["Strength"].default_value = (*rgb, 1.0), strength
    nt.links.new(em.outputs[0], out.inputs["Surface"])
    return m


UP, BACK = (0.10, 0.55, 1.0), (1.0, 0.33, 0.02)


class Line:
    """A path as a glowing line that keeps the same width on screen however far off it runs."""

    def __init__(self, pts, rgb, name):
        self.pts = pts
        cu = bpy.data.curves.new(name, "CURVE")
        cu.dimensions, cu.bevel_depth, cu.bevel_resolution, cu.use_fill_caps = "3D", 1.0, 2, True
        self.sp = cu.splines.new("POLY")
        self.sp.points.add(len(pts) - 1)
        for p, q in zip(self.sp.points, pts):
            p.co = (*q, 1.0)
        cu.materials.append(mat_line(name, rgb))
        self.ob = bpy.data.objects.new(name, cu)
        for ray in ("diffuse", "glossy", "shadow", "volume_scatter", "transmission"):
            setattr(self.ob, f"visible_{ray}", False)
        bpy.context.collection.objects.link(self.ob)

    def view(self, eye, lens, pixels=3.0, show=1.0):
        k = 0.5 * pixels * 24.89 / lens / 1920.0
        for p, q in zip(self.sp.points, self.pts):
            p.radius = k * math.dist(q, eye)
        self.ob.data.bevel_factor_end = max(0.0001, min(1.0, show))
