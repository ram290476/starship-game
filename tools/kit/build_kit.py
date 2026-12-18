#!/usr/bin/env python3
"""Offline standard-library GLB kit generator for Starbase towers and mounts.

Reads unreal/StarshipLanding/Content/Data/Kit/kit_dims.json and writes GLB parts
plus kit_report.json into the git-ignored unreal/ExternalMedia/kit/ directory.
No Blender and no third-party Python packages required.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from geom import MeshBuilder  # noqa: E402
from glb import write_glb  # noqa: E402

DEFAULT_DIMS = REPO / "unreal" / "StarshipLanding" / "Content" / "Data" / "Kit" / "kit_dims.json"
DEFAULT_OUT = REPO / "unreal" / "ExternalMedia" / "kit"


def val(entry: dict) -> float:
    return float(entry["value"])


def build_axis_probe(dims: dict) -> MeshBuilder:
    """Asymmetric 3-axis calibration probe (+X=10 m, +Y=6 m, +Z=14 m) for UE glTF import verification."""
    p = dims["axis_probe"]
    xm, ym, zm = val(p["x_m"]), val(p["y_m"]), val(p["z_m"])
    mb = MeshBuilder()
    mb.add_box_minmax((0.0, 0.0, 0.0), (1.0, 1.0, 1.0), "MI_KitConcrete")
    mb.add_box_minmax((0.0, 0.0, 0.0), (xm, 0.8, 0.8), "MI_KitSteel_Dark")
    mb.add_box_minmax((0.0, 0.0, 0.0), (0.8, ym, 0.8), "MI_KitSteel_Painted")
    mb.add_box_minmax((0.0, 0.0, 0.0), (0.8, 0.8, zm), "MI_KitHeatStain")
    mb.add_box_minmax((xm * 0.6, 0.8, 0.0), (xm * 0.8, ym * 0.5, 1.5), "MI_KitEmissive_Red")
    return mb


def build_truss_section(dims: dict) -> MeshBuilder:
    """One prefabricated Starbase tower lattice section (stacked 9x via HISM, Z-scaled per OSM height)."""
    sh = dims["shared"]
    t2_h = val(dims["variants"]["starbase_t2_asbuilt"]["tower_height_m"])
    n_sec = int(val(sh["truss_section_count"]))
    sec_h = t2_h / n_sec  # ~16.0556 m nominal
    w = val(sh["tower_width_m"])
    hs = w * 0.5
    col = val(sh["column_width_m"])
    bd = val(sh["brace_diameter_m"])

    mb = MeshBuilder()
    # 4 heavy corner columns with flange ribs
    corners = [(-hs + col * 0.5, -hs + col * 0.5), (hs - col * 0.5, -hs + col * 0.5),
               (hs - col * 0.5, hs - col * 0.5), (-hs + col * 0.5, hs - col * 0.5)]
    for cx, cy in corners:
        mb.add_box((cx, cy, sec_h * 0.5), (col, col, sec_h), "MI_KitSteel_Dark")
        # Corner splice flange plates at top and bottom of section
        mb.add_box((cx, cy, 0.25), (col + 0.25, col + 0.25, 0.5), "MI_KitSteel_Painted")
        mb.add_box((cx, cy, sec_h - 0.25), (col + 0.25, col + 0.25, 0.5), "MI_KitSteel_Painted")

    # Double-bay horizontal ties and X-bracing on all 4 faces
    z_levels = [0.4, sec_h * 0.5, sec_h - 0.4]
    face_pairs = [(0, 1), (1, 2), (2, 3), (3, 0)]
    for z in z_levels:
        for i, j in face_pairs:
            p0 = (corners[i][0], corners[i][1], z)
            p1 = (corners[j][0], corners[j][1], z)
            mb.add_beam(p0, p1, bd * 1.15, bd * 1.15, "MI_KitSteel_Dark")

    # X-braces in both lower and upper sub-bays of each section
    for z0, z1 in ((0.4, sec_h * 0.5), (sec_h * 0.5, sec_h - 0.4)):
        for i, j in face_pairs:
            a0 = (corners[i][0], corners[i][1], z0)
            b0 = (corners[j][0], corners[j][1], z0)
            a1 = (corners[i][0], corners[i][1], z1)
            b1 = (corners[j][0], corners[j][1], z1)
            mb.add_beam(a0, b1, bd, bd, "MI_KitSteel_Dark")
            mb.add_beam(b0, a1, bd, bd, "MI_KitSteel_Dark")

    # Walkways, steel grating decks and perimeter handrails at bottom and mid-deck of each section
    deck_w = w - col * 1.5
    for deck_z in (0.18, sec_h * 0.5):
        mb.add_box((0.0, 0.0, deck_z), (deck_w, deck_w, 0.20), "MI_KitSteel_Painted")
        # Perimeter safety handrails (top rail +1.1 m, mid rail +0.55 m) and stanchions
        hr = deck_w * 0.48
        for rz in (deck_z + 0.55, deck_z + 1.10):
            mb.add_beam((-hr, -hr, rz), (hr, -hr, rz), 0.08, 0.08, "MI_KitSteel_Painted")
            mb.add_beam((-hr, +hr, rz), (hr, +hr, rz), 0.08, 0.08, "MI_KitSteel_Painted")
            mb.add_beam((-hr, -hr, rz), (-hr, +hr, rz), 0.08, 0.08, "MI_KitSteel_Painted")
            mb.add_beam((+hr, -hr, rz), (+hr, +hr, rz), 0.08, 0.08, "MI_KitSteel_Painted")
        for sx in (-hr, 0.0, hr):
            for sy in (-hr, hr):
                mb.add_box((sx, sy, deck_z + 0.55), (0.08, 0.08, 1.1), "MI_KitSteel_Painted")

    # Vertical cryogenic propellant (LOX, LCH4, LN2) and water deluge standpipes + clamp collars
    pipe_specs = [
        (-hs + col + 0.45, -hs + col + 1.2, 0.34, "MI_KitSteel_Painted"),  # LOX riser
        (-hs + col + 0.45, -hs + col + 2.2, 0.34, "MI_KitSteel_Painted"),  # LCH4 riser
        (-hs + col + 0.45, +hs - col - 1.2, 0.28, "MI_KitSteel_Dark"),     # Water deluge riser
        (-hs + col + 0.45, +hs - col - 2.1, 0.22, "MI_KitSteel_Painted"),  # LN2 / purge line
    ]
    for px, py, rad, pmat in pipe_specs:
        mb.add_tube((px, py, 0.0), (px, py, sec_h), rad, pmat, segments=8)
        for cz in (4.0, 8.0, 12.0):
            mb.add_box((px, py, cz), (rad * 2.5, rad * 2.5, 0.28), "MI_KitSteel_Dark")

    # Twin slatted cable trays and electrical junction boxes along back (-X) corners
    for sy in (-1.0, 1.0):
        ty = sy * (hs - col - 0.45)
        mb.add_box((-hs + col + 0.25, ty, sec_h * 0.5), (0.42, 0.62, sec_h), "MI_KitSteel_Painted")
        mb.add_box((-hs + col + 0.55, ty, sec_h * 0.5 + 1.4), (0.55, 0.85, 1.1), "MI_KitHeatStain")

    # Section-joint floodlight brackets on pad-facing (+X) and side faces
    for sy in (-1.0, 1.0):
        mb.add_box((hs + 0.35, sy * (hs - 1.2), sec_h - 0.8), (0.7, 0.9, 0.45), "MI_KitSteel_Dark")
        mb.add_box((hs + 0.72, sy * (hs - 1.2), sec_h - 0.8), (0.12, 0.75, 0.32), "MI_KitEmissive_White")

    return mb


def build_tower_crown(dims: dict) -> MeshBuilder:
    """Top crown pulley deck, draw-works housing, floodlight clusters, aviation lights, and lightning mast."""
    sh = dims["shared"]
    w = val(sh["tower_width_m"])
    hs = w * 0.5
    mast_h = val(sh["lightning_mast_height_m"])

    mb = MeshBuilder()
    # Heavy crown deck plate & cantilevered steel rim
    mb.add_box((0.0, 0.0, 0.6), (w + 1.4, w + 1.4, 1.2), "MI_KitSteel_Dark")
    # Pulley / sheave housings on pad-facing (+X) edge for carriage hoist cables
    for sy in (-1.0, 1.0):
        mb.add_box((hs + 0.5, sy * (hs - 1.5), 2.1), (2.4, 1.6, 2.2), "MI_KitSteel_Painted")
        mb.add_tube((hs + 1.1, sy * (hs - 1.5) - 0.55, 2.4), (hs + 1.1, sy * (hs - 1.5) + 0.55, 2.4), 0.75, "MI_KitSteel_Dark", 12)
    # Central crown machinery enclosure
    mb.add_box((-1.2, 0.0, 2.3), (w * 0.55, w * 0.65, 2.4), "MI_KitSteel_Painted")

    # Tapered lightning mast (2 stacked tube segments + spire)
    mb.add_tube((0.0, 0.0, 3.5), (0.0, 0.0, 3.5 + mast_h * 0.5), 0.42, "MI_KitSteel_Painted", 10)
    mb.add_tube((0.0, 0.0, 3.5 + mast_h * 0.5), (0.0, 0.0, mast_h), 0.20, "MI_KitSteel_Painted", 10)
    # Aviation obstruction light at mast tip + 4 crown corners
    mb.add_box((0.0, 0.0, mast_h + 0.25), (0.55, 0.55, 0.55), "MI_KitEmissive_Red")
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            mb.add_box((sx * (hs + 0.5), sy * (hs + 0.5), 1.6), (0.45, 0.45, 0.45), "MI_KitEmissive_Red")
            mb.add_box((sx * (hs + 0.6), sy * (hs - 1.0), 1.0), (0.5, 1.1, 0.5), "MI_KitEmissive_White")

    return mb


def build_carriage_rails(dims: dict) -> MeshBuilder:
    """Vertical carriage guide rails and hoist cables along the pad-facing (+X) columns."""
    sh = dims["shared"]
    hs = val(sh["tower_width_m"]) * 0.5
    col = val(sh["column_width_m"])
    z0 = val(sh["carriage_rail_min_z_m"])
    z1 = val(sh["carriage_rail_max_z_m"])
    h = z1 - z0
    zc = 0.5 * (z0 + z1)

    mb = MeshBuilder()
    for sy in (-1.0, 1.0):
        y = sy * (hs - col * 0.5)
        # Main vertical guide rail proud of +X column face
        mb.add_box((hs + 0.35, y, zc), (0.55, 0.65, h), "MI_KitSteel_Painted")
        # Hoist cable run beside rail
        mb.add_tube((hs + 0.85, y - sy * 0.6, z0), (hs + 0.85, y - sy * 0.6, z1 + 10.0), 0.12, "MI_KitSteel_Dark", 8)
        # Mounting brackets every 8 m
        z = z0
        while z <= z1:
            mb.add_box((hs + 0.1, y, z), (0.45, 0.9, 0.4), "MI_KitSteel_Dark")
            z += 8.0
    return mb


def build_elevator_shaft(dims: dict) -> MeshBuilder:
    """Exterior elevator/stair lattice shaft on the back (-X) face, with stairs, handrails, and base enclosure."""
    sh = dims["shared"]
    hs = val(sh["tower_width_m"]) * 0.5
    ew = val(sh["elevator_width_m"])
    shaft_h = 136.0
    x_inner = -hs
    x_outer = -hs - ew
    x_mid = 0.5 * (x_inner + x_outer)

    mb = MeshBuilder()
    # Concrete/steel lower tower base machinery enclosure & stabilizer struts (matches real base silhouette)
    mb.add_box((0.0, 0.0, 3.2), (hs * 2.55, hs * 2.55, 6.4), "MI_KitConcrete")
    mb.add_box((-hs * 0.2, 0.0, 8.5), (hs * 2.15, hs * 2.15, 4.2), "MI_KitSteel_Dark")
    for sy in (-1.0, 1.0):
        mb.add_beam((-hs * 1.45, sy * (hs * 0.9), 0.0), (-hs, sy * (hs * 0.9), 11.5), 0.55, 0.55, "MI_KitSteel_Dark")
        mb.add_beam((+hs * 1.35, sy * (hs * 0.9), 0.0), (+hs, sy * (hs * 0.9), 10.0), 0.55, 0.55, "MI_KitSteel_Dark")

    # 4 corner posts of elevator & stair shaft
    posts = [(x_inner, -ew * 0.5), (x_outer, -ew * 0.5), (x_outer, ew * 0.5), (x_inner, ew * 0.5)]
    for px, py in posts:
        mb.add_box((px, py, shaft_h * 0.5), (0.34, 0.34, shaft_h), "MI_KitSteel_Painted")

    # Landings every 8 m with handrails and zigzagging stair flights between landings
    step_z = 8.0
    z = 8.0
    flip = 1.0
    while z <= shaft_h:
        mb.add_box((x_mid, 0.0, z), (ew, ew, 0.24), "MI_KitSteel_Dark")
        mb.add_beam((x_outer, -ew * 0.48, z + 1.05), (x_outer, +ew * 0.48, z + 1.05), 0.08, 0.08, "MI_KitSteel_Painted")
        if z + step_z <= shaft_h:
            y0, y1 = flip * (ew * 0.36), -flip * (ew * 0.36)
            # Twin stair stringers + handrail along flight
            mb.add_beam((x_outer + 0.35, y0, z), (x_outer + 0.35, y1, z + step_z), 0.22, 0.38, "MI_KitSteel_Painted")
            mb.add_beam((x_mid + 0.25, y0, z), (x_mid + 0.25, y1, z + step_z), 0.22, 0.38, "MI_KitSteel_Painted")
            mb.add_beam((x_outer + 0.35, y0, z + 1.0), (x_outer + 0.35, y1, z + step_z + 1.0), 0.07, 0.07, "MI_KitSteel_Painted")
            flip = -flip
        z += step_z
    return mb


def build_elevator_car(dims: dict) -> MeshBuilder:
    """Separate moving elevator car node."""
    sh = dims["shared"]
    hs = val(sh["tower_width_m"]) * 0.5
    ew = val(sh["elevator_width_m"])
    mb = MeshBuilder()
    mb.add_box((-hs - ew * 0.5, 0.0, 1.8), (ew * 0.82, ew * 0.82, 3.6), "MI_KitSteel_Painted")
    mb.add_box((-hs - ew * 0.92, 0.0, 2.4), (0.12, ew * 0.5, 0.9), "MI_KitEmissive_White")
    return mb


def build_carriage(dims: dict) -> MeshBuilder:
    """Chopstick carriage C-frame with origin at landing-rail altitude (Z=0 local -> 100 m world at catch)."""
    sh = dims["shared"]
    w = val(sh["tower_width_m"])
    hs = w * 0.5
    ch = val(sh["carriage_height_m"])
    cd = val(sh["carriage_depth_m"])
    piv_y = val(sh["chopstick_pivot_half_span_m"])

    mb = MeshBuilder()
    # Heavy pad-facing (+X) carriage spine beam (spans Z from -ch*0.55 to +ch*0.45 around rail line)
    zc = -ch * 0.05
    mb.add_box((hs + cd * 0.5, 0.0, zc), (cd, w + 1.8, ch * 0.35), "MI_KitSteel_Dark")
    mb.add_box((hs + cd * 0.45, 0.0, zc + ch * 0.38), (cd * 0.85, w + 2.2, 1.6), "MI_KitSteel_Dark")
    mb.add_box((hs + cd * 0.45, 0.0, zc - ch * 0.38), (cd * 0.85, w + 2.2, 1.6), "MI_KitSteel_Dark")

    # Side wrap arms + rail guide shoes gripping the +X columns
    for sy in (-1.0, 1.0):
        mb.add_box((hs - 1.2, sy * (hs + 0.75), zc), (4.8, 1.3, ch), "MI_KitSteel_Dark")
        # Upper and lower rail guide shoes
        mb.add_box((hs + 0.35, sy * (hs - 0.7), zc + ch * 0.42), (1.3, 1.5, 2.0), "MI_KitSteel_Painted")
        mb.add_box((hs + 0.35, sy * (hs - 0.7), zc - ch * 0.42), (1.3, 1.5, 2.0), "MI_KitSteel_Painted")
        # Chopstick hinge clevis / knuckle at (+6.4, +-6.4, 0)
        mb.add_tube((hs + 0.4, sy * piv_y, -2.5), (hs + 0.4, sy * piv_y, 2.5), 1.15, "MI_KitSteel_Painted", 12)
        # Diagonal gussets tying hinge knuckle to carriage spine
        mb.add_beam((hs + cd * 0.5, 0.0, zc + ch * 0.38), (hs + 0.4, sy * piv_y, 1.8), 0.75, 0.75, "MI_KitSteel_Dark")
        mb.add_beam((hs + cd * 0.5, 0.0, zc - ch * 0.38), (hs + 0.4, sy * piv_y, -1.8), 0.75, 0.75, "MI_KitSteel_Dark")

    return mb


def build_chopstick(dims: dict, variant_key: str, side: str) -> MeshBuilder:
    """Tapered Mechazilla catch arm truss with origin at carriage hinge, extending along +X.

    side: 'L' (-Y side, inner landing rail on +Y edge) or 'R' (+Y side, inner landing rail on -Y edge).
    """
    sh = dims["shared"]
    var = dims["variants"][variant_key]
    length = val(var["chopstick_length_m"])
    d_root = val(sh["chopstick_root_depth_m"])
    d_tip = val(sh["chopstick_tip_depth_m"])
    w = val(sh["chopstick_width_m"])
    inner_sign = 1.0 if side == "L" else -1.0
    is_pad_b = variant_key == "starbase_t2_asbuilt"

    mb = MeshBuilder()
    n_bays = max(6, int(round(length / 3.2)))
    xs = [length * i / n_bays for i in range(n_bays + 1)]

    def z_bot(x: float) -> float:
        t = x / length
        return -(d_root * (1.0 - t) + d_tip * t)

    # Top chords (twin parallel box beams along Z=0) + tapered bottom chord
    z_top = 0.0
    mb.add_beam((0.0, -w * 0.45, z_top), (length, -w * 0.45, z_top), 0.48, 0.52, "MI_KitSteel_Dark")
    mb.add_beam((0.0, +w * 0.45, z_top), (length, +w * 0.45, z_top), 0.48, 0.52, "MI_KitSteel_Dark")
    mb.add_beam((0.0, 0.0, z_bot(0.0)), (length, 0.0, z_bot(length)), 0.58, 0.58, "MI_KitSteel_Dark")

    # Root hinge collar
    mb.add_tube((0.0, 0.0, z_bot(0.0) - 0.3), (0.0, 0.0, 0.8), 0.95, "MI_KitSteel_Painted", 12)

    # Warren truss verticals and diagonals on both inner and outer faces
    for i in range(n_bays):
        x0, x1 = xs[i], xs[i + 1]
        zb0, zb1 = z_bot(x0), z_bot(x1)
        for sy in (-1.0, 1.0):
            y = sy * w * 0.45
            mb.add_beam((x0, y, z_top), (x0, 0.0, zb0), 0.32, 0.32, "MI_KitSteel_Dark")
            if i % 2 == 0:
                mb.add_beam((x0, y, z_top), (x1, 0.0, zb1), 0.30, 0.30, "MI_KitSteel_Dark")
            else:
                mb.add_beam((x0, 0.0, zb0), (x1, y, z_top), 0.30, 0.30, "MI_KitSteel_Dark")
        # Top lateral cross-tie
        mb.add_beam((x1, -w * 0.45, z_top), (x1, +w * 0.45, z_top), 0.30, 0.30, "MI_KitSteel_Dark")

    # End cap bumper at tip
    mb.add_box((length, 0.0, 0.5 * z_bot(length)), (0.6, w, abs(z_bot(length)) + 0.5), "MI_KitSteel_Painted")

    # Top-inner catch/landing rail (smaller lip on Pad B per Wikipedia ship-catch capability)
    rail_y = inner_sign * (w * 0.52)
    lip_h = 0.28 if is_pad_b else 0.48
    mb.add_box((length * 0.52, rail_y, 0.35), (length * 0.82, 0.42, lip_h), "MI_KitSteel_Painted")
    # Translation trolley / shock-absorber track box along inner top
    mb.add_box((length * 0.50, inner_sign * (w * 0.25), 0.20), (length * 0.75, 0.35, 0.35), "MI_KitHeatStain")

    # Hydraulic swing actuator cylinder near root
    mb.add_tube((1.2, -inner_sign * (w * 0.65), -1.4), (7.5, -inner_sign * (w * 0.55), -1.4), 0.28, "MI_KitSteel_Painted", 10)
    return mb


def build_ship_qd(dims: dict, variant_key: str) -> MeshBuilder:
    """Ship quick-disconnect lattice boom hinged at origin, extending along +X toward the pad."""
    sh = dims["shared"]
    length = val(sh["ship_qd_length_m"])
    is_pad_b = variant_key == "starbase_t2_asbuilt"
    w = 2.0 if is_pad_b else 2.4
    h = 2.2 if is_pad_b else 2.6

    mb = MeshBuilder()
    # 4 longitudinal chords
    for sy in (-0.5, 0.5):
        for sz in (-0.5, 0.5):
            mb.add_beam((0.0, sy * w, sz * h), (length, sy * w * 0.7, sz * h * 0.7), 0.26, 0.26, "MI_KitSteel_Painted")
    n_bays = 7
    for i in range(n_bays):
        t0, t1 = i / n_bays, (i + 1) / n_bays
        x0, x1 = length * t0, length * t1
        w0 = w * (1.0 - 0.3 * t0)
        h0 = h * (1.0 - 0.3 * t0)
        w1 = w * (1.0 - 0.3 * t1)
        h1 = h * (1.0 - 0.3 * t1)
        for sy in (-0.5, 0.5):
            mb.add_beam((x0, sy * w0, -0.5 * h0), (x1, sy * w1, 0.5 * h1), 0.18, 0.18, "MI_KitSteel_Dark")
        mb.add_beam((x1, -0.5 * w1, 0.5 * h1), (x1, 0.5 * w1, 0.5 * h1), 0.18, 0.18, "MI_KitSteel_Dark")
        mb.add_beam((x1, -0.5 * w1, -0.5 * h1), (x1, 0.5 * w1, -0.5 * h1), 0.18, 0.18, "MI_KitSteel_Dark")

    # QD head plate & claw hood at tip
    mb.add_box((length + 0.6, 0.0, 0.0), (1.2, w * 1.1, h * 1.05), "MI_KitHeatStain")
    # Twin cryogenic umbilical pipes routed along the boom
    for sy in (-0.35, 0.35):
        mb.add_tube((0.5, sy, -0.2), (length + 0.3, sy, -0.2), 0.22, "MI_KitSteel_Painted", 8)
    # Hinge pin at origin
    mb.add_tube((0.0, 0.0, -h * 0.7), (0.0, 0.0, h * 0.7), 0.45, "MI_KitSteel_Dark", 10)
    return mb




def build_olm_pad_b(dims: dict) -> MeshBuilder:
    """Starbase Pad B (OLP-2) Orbital Launch Mount — as built.

    Includes: concrete flame trench, split water-cooled deflector (two buckets + ridge cap),
    OLM deck ring, 20 hold-down clamps, water-cooled deluge plate & outlets, split LOX/LCH4
    booster QDs opposite the tower (+X), and side service structure.
    """
    sh = dims["shared"]
    r_out = val(sh["olm_ring_outer_radius_m"])
    r_in = val(sh["olm_ring_inner_radius_m"])
    deck_z = val(sh["olm_deck_height_m"])
    clamps = int(val(sh["olm_clamp_count"]))
    tr_l = val(sh["trench_length_m"])
    tr_w = val(sh["trench_width_m"])
    tr_h = val(sh["trench_wall_height_m"])

    mb = MeshBuilder()
    # Concrete pad apron slab (58 m x 58 m, base at Z=-0.5 m to anchor into terrain)
    mb.add_box((0.0, 0.0, -0.25), (58.0, 58.0, 1.0), "MI_KitConcrete")

    # Flame trench retaining walls (trench runs along Y so exhaust vents perpendicular to tower-pad X axis)
    wall_t = 3.2
    for sx in (-1.0, 1.0):
        mb.add_box((sx * (tr_w * 0.5 + wall_t * 0.5), 0.0, tr_h * 0.5), (wall_t, tr_l, tr_h), "MI_KitConcrete")
        # Sloped outer concrete berm buttresses supporting the OLM deck
        mb.add_box((sx * (tr_w * 0.5 + wall_t + 3.0), 0.0, tr_h * 0.35), (6.0, tr_l * 0.72, tr_h * 0.7), "MI_KitConcrete")

    # Split water-cooled flame deflector inside trench (ridge cap + two angled water-cooled buckets)
    mb.add_box((0.0, 0.0, 6.2), (tr_w * 0.85, 2.2, 2.6), "MI_KitHeatStain")  # central ridge cap
    for sy in (-1.0, 1.0):
        # Angled bucket ramp deflecting exhaust toward +-Y
        mb.add_beam((0.0, sy * 0.8, 6.8), (0.0, sy * 15.0, 1.0), tr_w * 0.82, 1.4, "MI_KitHeatStain")
        # Deflector side cheek plates
        for sx in (-1.0, 1.0):
            mb.add_box((sx * (tr_w * 0.43), sy * 7.5, 3.6), (0.8, 13.0, 4.8), "MI_KitSteel_Dark")

    # Heavy OLM deck piers spanning from trench walls up to deck_z
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            mb.add_box((sx * (r_out * 0.78), sy * (r_out * 0.62), deck_z * 0.5), (4.6, 4.6, deck_z), "MI_KitConcrete")

    # Main OLM annular ring deck (thickness 3.0 m, top at deck_z)
    mb.add_ring((0.0, 0.0, deck_z - 3.0), r_in, r_out, 3.0, "MI_KitSteel_Dark", segments=24)
    # Water-cooled steel deck plate collar + deluge manifold ring around aperture
    mb.add_ring((0.0, 0.0, deck_z), r_in - 0.3, r_in + 1.8, 0.55, "MI_KitHeatStain", segments=24)

    # 20 Booster hold-down clamps + deluge outlet nozzles arrayed around inner ring
    for i in range(clamps):
        ang = 2.0 * math.pi * i / clamps
        ca, sa = math.cos(ang), math.sin(ang)
        rc = r_in + 0.85
        mb.add_box((rc * ca, rc * sa, deck_z + 1.0), (1.1, 0.75, 1.8), "MI_KitSteel_Painted", yaw_deg=math.degrees(ang))
        # Radial water deluge outlet pipe every 2nd clamp
        if i % 2 == 0:
            mb.add_tube(((r_out - 0.8) * ca, (r_out - 0.8) * sa, deck_z - 1.2),
                        ((r_in + 0.2) * ca, (r_in + 0.2) * sa, deck_z - 0.6), 0.26, "MI_KitSteel_Painted", 8)

    # Split LOX and LCH4 Booster Quick Disconnects (BQDs) opposite the tower (+X side of mount)
    for sy in (-1.0, 1.0):
        # Armoured BQD housing & retractable hood on +X deck edge
        mb.add_box((r_out + 1.6, sy * 3.8, deck_z + 1.8), (3.6, 2.8, 4.4), "MI_KitSteel_Painted")
        mb.add_box((r_in + 1.8, sy * 3.2, deck_z + 2.2), (3.8, 1.9, 2.8), "MI_KitHeatStain")
        # Cryogenic riser pipes from pad apron up to BQD
        mb.add_tube((r_out + 2.4, sy * 3.8, 0.5), (r_out + 2.4, sy * 3.8, deck_z + 1.5), 0.45, "MI_KitSteel_Painted", 10)

    # High-pressure water deluge ring header pipe beneath OLM deck + 20 vertical feed risers
    hdr_r = r_out - 1.4
    hdr_z = deck_z - 3.9
    for i in range(20):
        a0 = 2.0 * math.pi * i / 20
        a1 = 2.0 * math.pi * (i + 1) / 20
        p0 = (hdr_r * math.cos(a0), hdr_r * math.sin(a0), hdr_z)
        p1 = (hdr_r * math.cos(a1), hdr_r * math.sin(a1), hdr_z)
        mb.add_tube(p0, p1, 0.42, "MI_KitSteel_Painted", segments=8)
        mb.add_tube(p0, (p0[0], p0[1], deck_z - 0.5), 0.20, "MI_KitSteel_Dark", segments=6)

    # Diagonal structural steel gussets bracing OLM ring deck to concrete piers
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            mb.add_beam((sx * (r_out * 0.82), sy * (r_out * 0.65), deck_z - 7.5),
                        (sx * (r_out * 0.95), sy * (r_out * 0.30), deck_z - 2.6), 0.65, 0.65, "MI_KitSteel_Dark")

    # Horizontal cryogenic propellant feed lines across pad apron into split BQDs
    for sy in (-1.0, 1.0):
        mb.add_tube((r_out + 2.4, sy * 3.8, 1.4), (27.5, sy * 3.8, 1.4), 0.42, "MI_KitSteel_Painted", segments=8)
        mb.add_tube((r_out + 2.4, sy * 5.1, 1.4), (27.5, sy * 5.1, 1.4), 0.34, "MI_KitSteel_Dark", segments=8)

    # Side service structure beside mount (+Y flank) with roof handrails
    mb.add_box((0.0, r_out + 5.5, deck_z * 0.48), (11.0, 5.2, deck_z * 0.96), "MI_KitSteel_Dark")
    mb.add_box((0.0, r_out + 5.5, deck_z + 0.6), (11.4, 5.6, 0.8), "MI_KitSteel_Painted")
    for sy_r in (r_out + 2.9, r_out + 8.1):
        mb.add_beam((-5.4, sy_r, deck_z + 2.0), (5.4, sy_r, deck_z + 2.0), 0.08, 0.08, "MI_KitSteel_Painted")

    return mb


def build_olm_pad_a(dims: dict) -> MeshBuilder:
    """Starbase Pad A (OLP-1) — Under V3 upgrade (dated Dec 2026).

    OLP-1 was decommissioned Oct 14, 2025 for a V3 upgrade (flame trench + diverter + water-cooled deck).
    Models concrete foundation, open trench walls, and staged pier stubs; uninstalled OLM ring and
    diverter are omitted and flagged as under construction / not visible in references.
    """
    sh = dims["shared"]
    tr_l = val(sh["trench_length_m"]) * 0.92
    tr_w = val(sh["trench_width_m"])
    tr_h = val(sh["trench_wall_height_m"]) * 0.72

    mb = MeshBuilder()
    # Concrete pad apron slab
    mb.add_box((0.0, 0.0, -0.25), (56.0, 56.0, 1.0), "MI_KitConcrete")
    # Open V3 upgrade trench retaining walls (no finished OLM deck installed yet as of Dec 2026)
    wall_t = 3.0
    for sx in (-1.0, 1.0):
        mb.add_box((sx * (tr_w * 0.5 + wall_t * 0.5), 0.0, tr_h * 0.5), (wall_t, tr_l, tr_h), "MI_KitConcrete")
    # Staged concrete foundation pier stubs for upcoming V3 OLM
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            mb.add_box((sx * 9.0, sy * 7.2, tr_h * 0.65), (4.2, 4.2, tr_h * 1.3), "MI_KitConcrete")
    # Construction crane/service pad marker strip on apron edge
    mb.add_box((18.0, 0.0, 0.6), (4.0, 14.0, 0.5), "MI_KitSteel_Painted")
    return mb


BUILDERS = {
    "SM_AxisProbe": build_axis_probe,
    "SM_TrussSection": build_truss_section,
    "SM_TowerCrown": build_tower_crown,
    "SM_CarriageRails": build_carriage_rails,
    "SM_ElevatorShaft": build_elevator_shaft,
    "SM_ElevatorCar": build_elevator_car,
    "SM_Carriage": build_carriage,
    "SM_Chopstick_T1_L": lambda d: build_chopstick(d, "starbase_t1_upgrade", "L"),
    "SM_Chopstick_T1_R": lambda d: build_chopstick(d, "starbase_t1_upgrade", "R"),
    "SM_Chopstick_T2_L": lambda d: build_chopstick(d, "starbase_t2_asbuilt", "L"),
    "SM_Chopstick_T2_R": lambda d: build_chopstick(d, "starbase_t2_asbuilt", "R"),
    "SM_ShipQD_T1": lambda d: build_ship_qd(d, "starbase_t1_upgrade"),
    "SM_ShipQD_T2": lambda d: build_ship_qd(d, "starbase_t2_asbuilt"),
    "SM_OLM_PadA": build_olm_pad_a,
    "SM_OLM_PadB": build_olm_pad_b,
}


def build_all(dims_path: Path = DEFAULT_DIMS, out_dir: Path = DEFAULT_OUT, only: str | None = None) -> dict:
    dims = json.loads(dims_path.read_text(encoding="utf-8"))
    out_dir.mkdir(parents=True, exist_ok=True)
    report: dict = {"schemaVersion": dims["schemaVersion"], "parts": {}}
    names = [only] if only else list(BUILDERS.keys())
    total_tris = 0
    for name in names:
        if name not in BUILDERS:
            raise SystemExit(f"Unknown kit part: {name}")
        mb = BUILDERS[name](dims)
        glb_path = out_dir / f"{name}.glb"
        data = write_glb(glb_path, mb.primitives(), node_name=name)
        mn, mx = mb.bounds()
        tris = mb.triangle_count()
        total_tris += tris
        report["parts"][name] = {
            "glb": glb_path.name,
            "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "triangles": tris,
            "bounds_min_m": [round(v, 4) for v in mn],
            "bounds_max_m": [round(v, 4) for v in mx],
        }
    report["total_triangles"] = total_tris
    # Compute full-scene instanced triangles for both Starbase towers (9 HISM sections each) + both mounts
    p = report["parts"]
    if "SM_TrussSection" in p and "SM_OLM_PadB" in p:
        per_tower_static = p["SM_TrussSection"]["triangles"] * 9 + p["SM_TowerCrown"]["triangles"] + p["SM_CarriageRails"]["triangles"] + p["SM_ElevatorShaft"]["triangles"]
        t1_tris = per_tower_static + p["SM_Carriage"]["triangles"] + p["SM_ElevatorCar"]["triangles"] + p["SM_Chopstick_T1_L"]["triangles"] + p["SM_Chopstick_T1_R"]["triangles"] + p["SM_ShipQD_T1"]["triangles"] + p["SM_OLM_PadA"]["triangles"]
        t2_tris = per_tower_static + p["SM_Carriage"]["triangles"] + p["SM_ElevatorCar"]["triangles"] + p["SM_Chopstick_T2_L"]["triangles"] + p["SM_Chopstick_T2_R"]["triangles"] + p["SM_ShipQD_T2"]["triangles"] + p["SM_OLM_PadB"]["triangles"]
        report["scene_instanced_triangles"] = t1_tris + t2_tris
        report["triangle_budget"] = 1500000
    (out_dir / "kit_report.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dims", type=Path, default=DEFAULT_DIMS)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--only", type=str, default=None)
    args = ap.parse_args()
    rep = build_all(args.dims, args.out, args.only)
    for name, info in rep["parts"].items():
        print(f"[KitBuild] {name}: {info['triangles']} tris, {info['bytes']} B, bounds {info['bounds_min_m']}..{info['bounds_max_m']}")
    print(f"[KitBuild] TOTAL: {rep['total_triangles']} triangles across {len(rep['parts'])} parts")


if __name__ == "__main__":
    main()
