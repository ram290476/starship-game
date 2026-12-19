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




def _add_pad_b_deluge_deflector(mb: MeshBuilder, dims: dict) -> None:
    """Add Pad 2 (OLP-2) stainless-clad flame trench liners, double-sided water-cooled split
    flame deflector (water-cooled ridge cap + two curved/ribbed angled flame buckets + side
    cheek plates), internal bucket water-supply headers, and twin high-pressure supply mains.
    """
    sh = dims["shared"]
    dg = dims["deluge"]
    tr_l = val(sh["trench_length_m"])
    tr_w = val(sh["trench_width_m"])
    tr_h = val(sh["trench_wall_height_m"])
    ridge_h = val(dg["pad2_deflector_ridge_height_m"])
    ridge_w = val(dg["pad2_deflector_ridge_width_m"])
    bucket_run = val(dg["pad2_deflector_bucket_run_m"])
    clad_t = val(dg["pad2_trench_cladding_thickness_m"])
    main_r = val(dg["pad2_supply_main_diameter_m"]) * 0.5

    # Stainless steel flame trench floor cladding and lower trench wall liners (NSF Pad 2 design)
    mb.add_box((0.0, 0.0, 0.25 + clad_t * 0.5), (tr_w - 0.1, tr_l, clad_t), "MI_KitDeluge_Steel")
    for sx in (-1.0, 1.0):
        mb.add_box((sx * (tr_w * 0.5 - clad_t * 0.5), 0.0, tr_h * 0.42), (clad_t, tr_l - 0.4, tr_h * 0.82), "MI_KitDeluge_Steel")

    # Central water-cooled ridge cap (apex at ridge_h) + longitudinal spray manifold bars
    mb.add_box((0.0, 0.0, ridge_h - 1.3), (ridge_w, 2.4, 2.6), "MI_KitHeatStain")
    mb.add_box((0.0, 0.0, ridge_h - 0.08), (ridge_w * 0.96, 1.5, 0.36), "MI_KitDeluge_Steel")
    # Longitudinal water-cooled ridge spray manifold pipes along X
    for sy_m in (-0.55, 0.55):
        mb.add_tube((-ridge_w * 0.48, sy_m, ridge_h - 0.25), (ridge_w * 0.48, sy_m, ridge_h - 0.25), 0.18, "MI_KitDeluge_WaterTank", segments=8)

    # Double-sided water-cooled flame buckets curving/sloping out along +-Y
    for sy in (-1.0, 1.0):
        # Upper steep deflector ramp (from central ridge down to mid-bucket)
        mb.add_beam((0.0, sy * 0.9, ridge_h - 0.6), (0.0, sy * (bucket_run * 0.52), ridge_h * 0.42), ridge_w * 0.96, 1.35, "MI_KitHeatStain")
        # Lower flared exit bucket sweeping exhaust horizontally out the trench mouth
        mb.add_beam((0.0, sy * (bucket_run * 0.50), ridge_h * 0.40), (0.0, sy * bucket_run, 1.05), ridge_w * 0.98, 1.25, "MI_KitDeluge_Steel")
        # Transverse water-cooling manifold ribs across each bucket face (4 ribs per side)
        for k in range(1, 5):
            frac = k / 5.0
            ry = sy * (1.2 + frac * (bucket_run - 1.8))
            rz = (1.0 - frac) * (ridge_h - 1.0) + frac * 1.15
            mb.add_tube((-ridge_w * 0.47, ry, rz + 0.55), (ridge_w * 0.47, ry, rz + 0.55), 0.16, "MI_KitDeluge_Steel", segments=8)
        # Deflector side cheek plates sealing the buckets to the trench walls
        for sx in (-1.0, 1.0):
            mb.add_box((sx * (ridge_w * 0.5 + 0.35), sy * (bucket_run * 0.5), ridge_h * 0.48), (0.8, bucket_run * 0.88, ridge_h * 0.64), "MI_KitSteel_Dark")

    # Internal high-pressure water-supply headers beneath the central ridge feeding both buckets & ridge
    for sx in (-1.0, 1.0):
        mb.add_tube((sx * (ridge_w * 0.36), -bucket_run * 0.35, 1.6), (sx * (ridge_w * 0.36), bucket_run * 0.35, 1.6), 0.38, "MI_KitDeluge_WaterTank", segments=10)
        mb.add_tube((sx * (ridge_w * 0.36), 0.0, 1.6), (sx * (ridge_w * 0.36), 0.0, ridge_h - 1.2), 0.34, "MI_KitDeluge_WaterTank", segments=10)

    # Twin high-pressure water deluge supply mains entering from the -X/+X pad apron into the deflector & OLM risers
    for sy_p in (-2.4, 2.4):
        mb.add_tube((-28.0, sy_p, 1.1), (-tr_w * 0.5 - 3.0, sy_p, 1.1), main_r, "MI_KitDeluge_WaterTank", segments=10)
        mb.add_box((-tr_w * 0.5 - 4.2, sy_p, 1.4), (1.8, 1.8, 2.2), "MI_KitSteel_Dark")  # isolation valve vault


def build_deluge_deflector_pad_b(dims: dict) -> MeshBuilder:
    """Standalone modular Starbase Pad B (OLP-2) flame deflector & deluge manifold assembly.

    Contains the stainless-clad flame trench floor/walls, split water-cooled deflector
    (ridge cap + two ribbed flame buckets + cheek plates), internal bucket water headers,
    and twin high-pressure deluge supply mains.
    """
    mb = MeshBuilder()
    _add_pad_b_deluge_deflector(mb, dims)
    return mb


def build_olm_pad_b(dims: dict) -> MeshBuilder:
    """Complete Starbase Pad B (OLP-2) Orbital Launch Mount — as built (Issue #40).

    Includes: concrete flame trench with stainless cladding, split water-cooled deflector
    (two ribbed buckets + water-cooled ridge cap + supply mains), four reinforced trench-bridge
    piers & cross-girders, OLM annular ring deck (OSM way/1486752423 10.8 m inner aperture),
    20 hold-down clamps, water-cooled deluge plate & 20 radial outlets, beneath-deck ring header,
    split LOX/LCH4 booster QDs with blast hoods & umbilical arms opposite the tower (+X),
    perimeter service catwalk + handrails, 2 steel access stair towers with landings, and
    multi-level +Y side service structure.
    """
    sh = dims["shared"]
    dg = dims["deluge"]
    p2 = dims["pad2_olm"]
    r_out = val(p2["deck_outer_radius_m"])
    r_in = val(p2["deck_inner_radius_m"])
    deck_z = val(p2["deck_top_height_m"])
    ring_t = val(p2["deck_ring_thickness_m"])
    clamps = int(val(p2["hold_down_clamp_count"]))
    tr_l = val(sh["trench_length_m"])
    tr_w = val(sh["trench_width_m"])
    tr_h = val(sh["trench_wall_height_m"])
    pier_w = val(p2["pier_width_m"])
    bridge_x = val(p2["trench_bridge_span_x_m"])
    bqd_w = val(p2["bqd_hood_width_m"])
    bqd_d = val(p2["bqd_hood_depth_m"])
    bqd_h = val(p2["bqd_hood_height_m"])
    cat_r = val(p2["catwalk_outer_radius_m"])
    svc_l = val(p2["service_structure_length_m"])
    svc_w = val(p2["service_structure_width_m"])
    plate_r_out = val(dg["pad2_deluge_plate_outer_radius_m"])
    plate_t = val(dg["pad2_deluge_plate_thickness_m"])
    hdr_r = val(dg["pad2_deluge_header_radius_m"])
    hdr_pipe_r = val(dg["pad2_deluge_header_pipe_diameter_m"]) * 0.5
    outlets = int(val(dg["pad2_deluge_outlet_count"]))

    mb = MeshBuilder()
    # Concrete pad apron slab (58 m x 58 m, base at Z=-0.5 m to anchor into terrain)
    mb.add_box((0.0, 0.0, -0.25), (58.0, 58.0, 1.0), "MI_KitConcrete")

    # Flame trench retaining walls (trench runs along Y so exhaust vents perpendicular to tower-pad X axis)
    wall_t = 3.2
    for sx in (-1.0, 1.0):
        mb.add_box((sx * (tr_w * 0.5 + wall_t * 0.5), 0.0, tr_h * 0.5), (wall_t, tr_l, tr_h), "MI_KitConcrete")
        # Sloped outer concrete berm buttresses supporting the OLM deck
        mb.add_box((sx * (tr_w * 0.5 + wall_t + 3.0), 0.0, tr_h * 0.35), (6.0, tr_l * 0.72, tr_h * 0.7), "MI_KitConcrete")

    # Stainless-clad flame trench liners, split water-cooled deflector, and twin supply mains
    _add_pad_b_deluge_deflector(mb, dims)

    # Four heavy reinforced concrete trench-bridge piers spanning from apron/trench walls up to deck_z
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            mb.add_box((sx * (r_out * 0.78), sy * (r_out * 0.62), deck_z * 0.5), (pier_w, pier_w, deck_z), "MI_KitConcrete")
    # Heavy trench-bridge concrete/steel cross-girders spanning X across the flame trench under the ring deck
    for sy in (-1.0, 1.0):
        mb.add_box((0.0, sy * (r_out * 0.62), deck_z - ring_t - 1.1), (bridge_x * 0.84, 2.2, 2.2), "MI_KitConcrete")
        mb.add_box((0.0, sy * (r_out * 0.62), deck_z - ring_t - 2.3), (bridge_x * 0.76, 1.6, 0.45), "MI_KitSteel_Dark")

    # Main OLM annular ring deck (thickness ring_t, top at deck_z)
    mb.add_ring((0.0, 0.0, deck_z - ring_t), r_in, r_out, ring_t, "MI_KitSteel_Dark", segments=24)
    # Water-cooled steel deck plate collar + deluge manifold ring around exhaust aperture
    mb.add_ring((0.0, 0.0, deck_z), r_in - 0.15, plate_r_out, plate_t, "MI_KitDeluge_Steel", segments=24)
    mb.add_ring((0.0, 0.0, deck_z + plate_t), r_in - 0.12, r_in + 0.55, 0.18, "MI_KitHeatStain", segments=24)

    # Perimeter steel service catwalk deck + safety handrail ring around OLM-2
    mb.add_ring((0.0, 0.0, deck_z - 0.25), r_out, cat_r, 0.25, "MI_KitSteel_Painted", segments=24)
    rail_segs = 24
    for i in range(rail_segs):
        a0 = 2.0 * math.pi * i / rail_segs
        a1 = 2.0 * math.pi * (i + 1) / rail_segs
        p0 = ((cat_r - 0.08) * math.cos(a0), (cat_r - 0.08) * math.sin(a0))
        p1 = ((cat_r - 0.08) * math.cos(a1), (cat_r - 0.08) * math.sin(a1))
        mb.add_beam((p0[0], p0[1], deck_z + 1.10), (p1[0], p1[1], deck_z + 1.10), 0.06, 0.06, "MI_KitSteel_Painted")
        mb.add_beam((p0[0], p0[1], deck_z + 0.55), (p1[0], p1[1], deck_z + 0.55), 0.05, 0.05, "MI_KitSteel_Painted")
        if i % 2 == 0:
            mb.add_beam((p0[0], p0[1], deck_z), (p0[0], p0[1], deck_z + 1.12), 0.07, 0.07, "MI_KitSteel_Dark")

    # 20 Booster hold-down clamps + 20 radial water deluge outlet nozzles arrayed around inner ring
    for i in range(clamps):
        ang = 2.0 * math.pi * i / clamps
        ca, sa = math.cos(ang), math.sin(ang)
        rc = r_in + 0.85
        mb.add_box((rc * ca, rc * sa, deck_z + 1.0), (1.1, 0.75, 1.8), "MI_KitSteel_Painted", yaw_deg=math.degrees(ang))
    for i in range(outlets):
        ang = 2.0 * math.pi * (i + 0.5) / outlets
        ca, sa = math.cos(ang), math.sin(ang)
        mb.add_tube(((r_out - 0.8) * ca, (r_out - 0.8) * sa, deck_z - 1.2),
                    ((r_in + 0.15) * ca, (r_in + 0.15) * sa, deck_z - 0.55), 0.24, "MI_KitDeluge_WaterTank", 8)

    # Split LOX (-Y) and LCH4 (+Y) Booster Quick Disconnects (BQDs) opposite Tower 2 (+X side)
    for sy, cryo_mat in ((-1.0, "MI_KitCryo_LOX"), (1.0, "MI_KitCryo_CH4")):
        # Armored BQD blast hood (top at deck_z + bqd_h)
        mb.add_box((r_out + 1.6, sy * 3.8, deck_z + bqd_h * 0.5), (bqd_d, bqd_w, bqd_h), "MI_KitSteel_Painted")
        # Heat-shielded inner umbilical shroud reaching toward booster skirt
        mb.add_box((r_in + 2.0, sy * 3.2, deck_z + bqd_h * 0.48), (3.8, 1.9, bqd_h * 0.64), "MI_KitHeatStain")
        # Articulated propellant umbilical coupler beam
        mb.add_beam((r_out + 0.4, sy * 3.5, deck_z + 1.6), (r_in + 0.6, sy * 2.8, deck_z + 2.2), 0.55, 0.55, cryo_mat)
        # Vertical insulated cryogenic riser + jacketed feed pipe up into BQD hood
        mb.add_tube((r_out + 2.4, sy * 3.8, 0.5), (r_out + 2.4, sy * 3.8, deck_z + bqd_h * 0.55), 0.48, cryo_mat, 10)
        mb.add_tube((r_out + 3.1, sy * 4.5, 0.5), (r_out + 3.1, sy * 4.5, deck_z + bqd_h * 0.40), 0.26, "MI_KitSteel_Dark", 8)
        # Horizontal cryogenic propellant feed lines across pad apron into split BQDs
        mb.add_tube((r_out + 2.4, sy * 3.8, 1.4), (27.5, sy * 3.8, 1.4), 0.44, cryo_mat, segments=8)
        mb.add_tube((r_out + 2.4, sy * 5.1, 1.4), (27.5, sy * 5.1, 1.4), 0.34, "MI_KitSteel_Dark", segments=8)

    # High-pressure water deluge ring header pipe beneath OLM deck + 20 vertical feed risers
    hdr_z = deck_z - 3.9
    for i in range(outlets):
        a0 = 2.0 * math.pi * i / outlets
        a1 = 2.0 * math.pi * (i + 1) / outlets
        p0 = (hdr_r * math.cos(a0), hdr_r * math.sin(a0), hdr_z)
        p1 = (hdr_r * math.cos(a1), hdr_r * math.sin(a1), hdr_z)
        mb.add_tube(p0, p1, hdr_pipe_r, "MI_KitDeluge_WaterTank", segments=8)
        mb.add_tube(p0, (p0[0], p0[1], deck_z - 0.4), 0.20, "MI_KitDeluge_Steel", segments=6)

    # Twin vertical supply risers connecting trench deluge mains up into the beneath-deck ring header
    for sy_r in (-2.4, 2.4):
        mb.add_tube((-hdr_r, sy_r, 1.1), (-hdr_r, sy_r, hdr_z), 0.44, "MI_KitDeluge_WaterTank", segments=10)

    # Diagonal structural steel gussets bracing OLM ring deck to concrete piers
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            mb.add_beam((sx * (r_out * 0.82), sy * (r_out * 0.65), deck_z - 7.5),
                        (sx * (r_out * 0.95), sy * (r_out * 0.30), deck_z - 2.6), 0.65, 0.65, "MI_KitSteel_Dark")

    # Side service structure beside mount (+Y flank) with mid-level & roof work platforms + handrails
    svc_y = r_out + 5.5
    mb.add_box((0.0, svc_y, deck_z * 0.48), (svc_l, svc_w, deck_z * 0.96), "MI_KitSteel_Dark")
    mb.add_box((0.0, svc_y, deck_z * 0.50), (svc_l + 0.6, svc_w + 0.6, 0.4), "MI_KitSteel_Painted")
    mb.add_box((0.0, svc_y, deck_z + 0.4), (svc_l + 0.4, svc_w + 0.4, 0.8), "MI_KitSteel_Painted")
    # Roof equipment skids & perimeter handrails
    mb.add_box((-2.6, svc_y, deck_z + 1.5), (3.4, 2.4, 1.5), "MI_KitSteel_Dark")
    mb.add_box((2.8, svc_y, deck_z + 1.3), (2.8, 2.2, 1.1), "MI_KitSteel_Painted")
    for sy_r in (svc_y - svc_w * 0.5, svc_y + svc_w * 0.5):
        mb.add_beam((-svc_l * 0.5, sy_r, deck_z + 1.9), (svc_l * 0.5, sy_r, deck_z + 1.9), 0.08, 0.08, "MI_KitSteel_Painted")

    # Two steel access stair flights with intermediate landings climbing from apron to OLM-2 catwalk
    for sx in (-1.0, 1.0):
        st_x = sx * (tr_w * 0.5 + wall_t + 1.8)
        # Lower flight: apron (Y=19.5, Z=0.4) -> mid landing (Y=14.2, Z=deck_z*0.5)
        mb.add_beam((st_x, 19.5, 0.4), (st_x, 14.2, deck_z * 0.5), 1.35, 0.35, "MI_KitSteel_Dark")
        mb.add_beam((st_x - 0.65, 19.5, 1.45), (st_x - 0.65, 14.2, deck_z * 0.5 + 1.05), 0.07, 0.07, "MI_KitSteel_Painted")
        mb.add_beam((st_x + 0.65, 19.5, 1.45), (st_x + 0.65, 14.2, deck_z * 0.5 + 1.05), 0.07, 0.07, "MI_KitSteel_Painted")
        # Intermediate steel landing platform + support columns
        mb.add_box((st_x, 13.5, deck_z * 0.5), (2.2, 2.0, 0.25), "MI_KitSteel_Painted")
        mb.add_beam((st_x, 13.5, 0.0), (st_x, 13.5, deck_z * 0.5), 0.28, 0.28, "MI_KitSteel_Dark")
        # Upper flight: mid landing (Y=12.8, Z=deck_z*0.5) -> OLM-2 catwalk (Y=8.2, Z=deck_z)
        mb.add_beam((st_x, 12.8, deck_z * 0.5), (st_x, 8.2, deck_z), 1.35, 0.35, "MI_KitSteel_Dark")
        mb.add_beam((st_x - 0.65, 12.8, deck_z * 0.5 + 1.05), (st_x - 0.65, 8.2, deck_z + 1.05), 0.07, 0.07, "MI_KitSteel_Painted")
        mb.add_beam((st_x + 0.65, 12.8, deck_z * 0.5 + 1.05), (st_x + 0.65, 8.2, deck_z + 1.05), 0.07, 0.07, "MI_KitSteel_Painted")

    return mb

def build_olm_pad_a(dims: dict) -> MeshBuilder:
    """Starbase Pad 1 (OLP-1) complete 6-legged Orbital Launch Mount (SpaceX Critical Path 09:35-10:00).

    Includes: concrete pad apron (56.0 m x 89.92 m, OSM way/1549519359), under-mount water-cooled
    steel deluge showerhead plate & twin supply manifolds (Flights 2-11), 6 splayed concrete-filled
    cylindrical legs with foundation plinths & blast shields, annular steel OLM ring deck (21.6 m OD,
    10.0 m clear bore, deck top at 21.8 m), 20 armored hold-down clamps, tower-facing (-X) Booster
    Quick Disconnect (BQD) armored hood & cryogenic feed risers, under-deck cryogenic piping ring,
    360-deg cantilevered catwalk with handrails & work lights, and 2 leg-mounted access staircases.
    """
    p1 = dims["pad1_olm"]
    ps = dims["pad1_structures"]
    apron_x = val(ps["apron_width_x_m"])
    apron_y = val(ps["apron_length_y_m"])

    leg_n = int(val(p1["leg_count"]))
    leg_r = val(p1["leg_diameter_m"]) * 0.5
    leg_r_top = val(p1["leg_top_radius_m"])
    leg_r_bot = val(p1["leg_base_radius_m"])
    deck_top_z = val(p1["deck_top_height_m"])
    deck_t = val(p1["deck_ring_thickness_m"])
    deck_bot_z = deck_top_z - deck_t
    r_out = val(p1["deck_outer_radius_m"])
    r_in = val(p1["deck_inner_radius_m"])
    clamp_n = int(val(p1["hold_down_clamp_count"]))
    bqd_w = val(p1["bqd_hood_width_m"])
    bqd_d = val(p1["bqd_hood_depth_m"])
    bqd_h = val(p1["bqd_hood_height_m"])
    deluge_r = val(p1["deluge_plate_radius_m"])
    catwalk_r = val(p1["catwalk_outer_radius_m"])

    mb = MeshBuilder()

    # 1. Concrete pad apron slab (56.0 m x 89.92 m, top at Z=0.25 m, base at Z=-0.75 m)
    mb.add_box((0.0, 0.0, -0.25), (apron_x, apron_y, 1.0), "MI_KitConcrete")
    # Reinforced concrete OLM central foundation mat under the 6 legs
    mb.add_ring((0.0, 0.0, 0.25), 0.1, leg_r_bot + 3.2, 0.35, "MI_KitConcrete", segments=24)

    # 2. Under-mount circular water-cooled steel deluge showerhead plate (Flights 2-11)
    mb.add_ring((0.0, 0.0, 0.60), 0.15, deluge_r, 0.45, "MI_KitDeluge_Steel", segments=24)
    # Perimeter steel containment curb & radial structural ribs on deluge plate
    mb.add_ring((0.0, 0.0, 0.60), deluge_r, deluge_r + 0.85, 0.75, "MI_KitSteel_Dark", segments=24)
    for k in range(12):
        ang = k * (2.0 * math.pi / 12.0)
        p0 = (math.cos(ang) * 0.8, math.sin(ang) * 0.8, 1.08)
        p1_pt = (math.cos(ang) * (deluge_r - 0.15), math.sin(ang) * (deluge_r - 0.15), 1.08)
        mb.add_beam(p0, p1_pt, 0.22, 0.16, "MI_KitDeluge_Steel")
    # Twin high-pressure deluge water supply mains entering from the deluge tank farm (+Y)
    for sx in (-1.4, 1.4):
        mb.add_tube((sx, deluge_r + 0.4, 0.95), (sx, apron_y * 0.46, 0.95), 0.48, "MI_KitDeluge_WaterTank", segments=10)
        for py in (14.0, 24.0, 34.0):
            mb.add_box((sx, py, 0.55), (1.3, 0.7, 0.65), "MI_KitConcrete")

    # 3. Six splayed concrete-filled cylindrical legs (angles 30, 90, 150, 210, 270, 330 deg)
    #    leaves -X (tower/BQD) and +X (seaward) axes clear between leg pairs
    leg_angles = [math.radians(30.0 + i * 60.0) for i in range(leg_n)]
    for ang in leg_angles:
        ca, sa = math.cos(ang), math.sin(ang)
        p_bot = (ca * leg_r_bot, sa * leg_r_bot, 0.55)
        p_top = (ca * leg_r_top, sa * leg_r_top, deck_bot_z + 0.35)
        # Main concrete-filled cylindrical leg shaft
        mb.add_tube(p_bot, p_top, leg_r, "MI_KitSteel_Painted", segments=14)
        # Flared concrete foundation plinth & steel blast-shield collar at base
        mb.add_tube((ca * leg_r_bot, sa * leg_r_bot, 0.25), (ca * (leg_r_bot - 0.35), sa * (leg_r_bot - 0.35), 3.4), leg_r + 0.55, "MI_KitConcrete", segments=12)
        mb.add_tube((ca * (leg_r_bot - 0.35), sa * (leg_r_bot - 0.35), 3.4), (ca * (leg_r_bot - 0.75), sa * (leg_r_bot - 0.75), 6.2), leg_r + 0.28, "MI_KitSteel_Dark", segments=12)
        # Heavy upper radial gusset bracket joining leg top into the OLM ring deck
        mb.add_beam(
            (ca * (leg_r_top + 0.3), sa * (leg_r_top + 0.3), deck_bot_z - 2.4),
            (ca * (r_out - 0.3), sa * (r_out - 0.3), deck_bot_z + 0.4),
            1.4,
            1.6,
            "MI_KitSteel_Dark",
        )
        # Inner exhaust-side heat-shield rib on each leg
        mb.add_beam(
            (ca * (leg_r_bot - leg_r - 0.15), sa * (leg_r_bot - leg_r - 0.15), 2.5),
            (ca * (leg_r_top - leg_r - 0.1), sa * (leg_r_top - leg_r - 0.1), deck_bot_z),
            0.55,
            0.35,
            "MI_KitHeatStain",
        )

    # 4. Main annular steel OLM ring deck (top at deck_top_z = 21.8 m)
    mb.add_ring((0.0, 0.0, deck_bot_z), r_in, r_out, deck_t, "MI_KitSteel_Dark", segments=32)
    # Heat-stained inner exhaust bore liner (faces 33 Raptor plumes)
    mb.add_ring((0.0, 0.0, deck_bot_z - 0.15), r_in - 0.18, r_in + 0.22, deck_t + 0.30, "MI_KitHeatStain", segments=32)
    # Upper deck top steel plate rim & outer armor band
    mb.add_ring((0.0, 0.0, deck_top_z - 0.35), r_in + 0.2, r_out + 0.25, 0.35, "MI_KitSteel_Painted", segments=32)

    # Exterior structural stiffener ribs / blast hoods around the ring (20 bays)
    for i in range(clamp_n):
        ang = i * (2.0 * math.pi / clamp_n)
        ca, sa = math.cos(ang), math.sin(ang)
        mb.add_box(
            (ca * (r_out + 0.32), sa * (r_out + 0.32), deck_bot_z + deck_t * 0.5),
            (0.65, 0.48, deck_t * 0.92),
            "MI_KitSteel_Dark",
            yaw_deg=math.degrees(ang),
        )

    # Under-deck cryogenic piping ring manifold (LOX & CH4 rings beneath deck_bot_z)
    for r_pipe, z_pipe, mat in (
        (r_in + 1.5, deck_bot_z - 0.65, "MI_KitCryo_LOX"),
        (r_in + 2.4, deck_bot_z - 0.85, "MI_KitCryo_CH4"),
    ):
        segs = 24
        for i in range(segs):
            a0 = i * (2.0 * math.pi / segs)
            a1 = (i + 1) * (2.0 * math.pi / segs)
            mb.add_tube(
                (math.cos(a0) * r_pipe, math.sin(a0) * r_pipe, z_pipe),
                (math.cos(a1) * r_pipe, math.sin(a1) * r_pipe, z_pipe),
                0.28,
                mat,
                segments=6,
            )

    # 5. 20 armored hold-down clamps around the inner bore (engaging 9.0 m Super Heavy skirt at r=4.5 m)
    for i in range(clamp_n):
        ang = i * (2.0 * math.pi / clamp_n)
        ca, sa = math.cos(ang), math.sin(ang)
        # Armored clamp housing on top of OLM ring
        mb.add_box(
            (ca * (r_in + 0.95), sa * (r_in + 0.95), deck_top_z + 0.65),
            (1.65, 0.92, 1.30),
            "MI_KitSteel_Dark",
            yaw_deg=math.degrees(ang),
        )
        # Inward-reaching booster hold-down latch arm (tip reaches r=4.50 m)
        mb.add_box(
            (ca * (r_in - 0.15), sa * (r_in - 0.15), deck_top_z + 0.35),
            (0.95, 0.50, 0.55),
            "MI_KitSteel_Painted",
            yaw_deg=math.degrees(ang),
        )

    # 6. Tower-facing (-X) Booster Quick Disconnect (BQD) armored hood & vertical cryogenic risers
    bqd_x = -(r_in + 3.1)
    # Main armored BQD hood housing on deck
    mb.add_box((bqd_x, 0.0, deck_top_z + bqd_h * 0.5), (bqd_d, bqd_w, bqd_h), "MI_KitSteel_Dark")
    # Sloped upper blast cap & umbilical connector nose facing booster (+X toward r=4.5 m)
    mb.add_box((bqd_x + bqd_d * 0.5 + 0.75, 0.0, deck_top_z + bqd_h * 0.42), (1.5, 2.2, 2.6), "MI_KitSteel_Painted")
    mb.add_box((bqd_x - 0.4, 0.0, deck_top_z + bqd_h + 0.45), (bqd_d * 0.85, bqd_w * 0.92, 0.9), "MI_KitSteel_Dark")
    # Vertical armored umbilical chute & twin insulated LOX/CH4 feed risers down -X side to pad apron
    mb.add_box((-(r_out + 1.15), 0.0, deck_bot_z * 0.5 + 1.0), (1.9, 3.0, deck_bot_z + 2.0), "MI_KitSteel_Dark")
    mb.add_tube((-(r_out + 0.6), -1.1, 0.6), (-(r_out + 0.6), -1.1, deck_top_z + 1.2), 0.42, "MI_KitCryo_LOX", segments=8)
    mb.add_tube((-(r_out + 0.6), 1.1, 0.6), (-(r_out + 0.6), 1.1, deck_top_z + 1.2), 0.42, "MI_KitCryo_CH4", segments=8)

    # 7. Full 360-deg cantilevered perimeter catwalk, safety handrails & deck work lights
    cat_z = deck_bot_z + 0.35
    mb.add_ring((0.0, 0.0, cat_z), r_out, catwalk_r, 0.22, "MI_KitSteel_Painted", segments=32)
    rail_segs = 32
    for i in range(rail_segs):
        a0 = i * (2.0 * math.pi / rail_segs)
        a1 = (i + 1) * (2.0 * math.pi / rail_segs)
        # Perimeter catwalk top & mid handrails
        for rz in (cat_z + 0.65, cat_z + 1.20):
            mb.add_beam(
                (math.cos(a0) * catwalk_r, math.sin(a0) * catwalk_r, rz),
                (math.cos(a1) * catwalk_r, math.sin(a1) * catwalk_r, rz),
                0.08,
                0.08,
                "MI_KitSteel_Painted",
            )
        # Upper deck safety handrail ring
        mb.add_beam(
            (math.cos(a0) * (r_out + 0.15), math.sin(a0) * (r_out + 0.15), deck_top_z + 1.15),
            (math.cos(a1) * (r_out + 0.15), math.sin(a1) * (r_out + 0.15), deck_top_z + 1.15),
            0.08,
            0.08,
            "MI_KitSteel_Painted",
        )
        # Vertical stanchions every second segment
        if i % 2 == 0:
            mb.add_box((math.cos(a0) * catwalk_r, math.sin(a0) * catwalk_r, cat_z + 0.65), (0.09, 0.09, 1.3), "MI_KitSteel_Painted")
            mb.add_box((math.cos(a0) * (r_out + 0.15), math.sin(a0) * (r_out + 0.15), deck_top_z + 0.6), (0.09, 0.09, 1.2), "MI_KitSteel_Painted")
    # 6 deck work-light fixtures around upper rim
    for ang in leg_angles:
        ca, sa = math.cos(ang), math.sin(ang)
        mb.add_box((ca * (r_out + 0.35), sa * (r_out + 0.35), deck_top_z + 1.45), (0.45, 0.45, 0.30), "MI_KitEmissive_White")

    # 8. Two leg-mounted inclined steel access staircases with landings & handrails (30 deg & 330 deg legs)
    for stair_ang_deg in (30.0, 330.0):
        ang = math.radians(stair_ang_deg)
        ca, sa = math.cos(ang), math.sin(ang)
        tx, ty = -sa, ca  # tangent vector
        p_s0 = (ca * (leg_r_bot + 1.85), sa * (leg_r_bot + 1.85), 0.35)
        p_s1 = (ca * (catwalk_r - 0.15), sa * (catwalk_r - 0.15), cat_z + 0.15)
        # Twin stair stringers & inclined walkway deck
        for side in (-0.65, 0.65):
            mb.add_beam(
                (p_s0[0] + tx * side, p_s0[1] + ty * side, p_s0[2]),
                (p_s1[0] + tx * side, p_s1[1] + ty * side, p_s1[2]),
                0.18,
                0.35,
                "MI_KitSteel_Dark",
            )
            mb.add_beam(
                (p_s0[0] + tx * side, p_s0[1] + ty * side, p_s0[2] + 1.05),
                (p_s1[0] + tx * side, p_s1[1] + ty * side, p_s1[2] + 1.05),
                0.08,
                0.08,
                "MI_KitSteel_Painted",
            )
        # Stair treads / stepped deck modules & mid-landing platform
        steps = 12
        for s in range(steps):
            frac = (s + 0.5) / steps
            sx = p_s0[0] + (p_s1[0] - p_s0[0]) * frac
            sy = p_s0[1] + (p_s1[1] - p_s0[1]) * frac
            sz = p_s0[2] + (p_s1[2] - p_s0[2]) * frac
            mb.add_box((sx, sy, sz), (0.85, 1.35, 0.14), "MI_KitSteel_Painted", yaw_deg=math.degrees(ang))
        # Mid-height landing platform
        mx = 0.5 * (p_s0[0] + p_s1[0]) + ca * 0.55
        my = 0.5 * (p_s0[1] + p_s1[1]) + sa * 0.55
        mz = 0.5 * (p_s0[2] + p_s1[2])
        mb.add_box((mx, my, mz), (1.8, 2.2, 0.22), "MI_KitSteel_Painted", yaw_deg=math.degrees(ang))

    return mb


def build_pad1_structures(dims: dict) -> MeshBuilder:
    """Remaining Starbase Pad 1 (OLP-1) pad structures (SpaceX Critical Path 09:30-10:00, Test Like You Fly).

    Anchored at the Pad 1 OLM origin (0, 0, 0) so TowerKitActor attaches it directly alongside SM_OLM_PadA.
    Includes: perimeter concrete blast/retaining walls, coastal perimeter berms, heavy concrete GSE blast
    bunker (propellant valves / HPU), service & switchgear shelters, elevated cryogenic supply pipe bridge
    from tank-farm direction, perimeter security fencing, and 4 tall (24 m) LED floodlight masts.
    """
    ps = dims["pad1_structures"]
    apron_x = val(ps["apron_width_x_m"])
    apron_y = val(ps["apron_length_y_m"])
    wall_h = val(ps["blast_wall_height_m"])
    bunk_l = val(ps["gse_bunker_length_m"])
    bunk_w = val(ps["gse_bunker_width_m"])
    bunk_h = val(ps["gse_bunker_height_m"])
    fence_h = val(ps["perimeter_fence_height_m"])
    mast_h = val(ps["floodlight_mast_height_m"])
    berm_h = val(ps["berm_height_m"])

    hx = apron_x * 0.5  # 28.0 m
    hy = apron_y * 0.5  # 44.96 m

    mb = MeshBuilder()

    # 1. Concrete perimeter blast / retaining walls (+X seaward edge & +Y north edge behind OLM-1)
    mb.add_box((hx - 0.8, 0.0, wall_h * 0.5), (1.4, apron_y - 4.0, wall_h), "MI_KitConcrete")
    mb.add_box((4.0, hy - 0.8, wall_h * 0.5), (apron_x - 10.0, 1.4, wall_h), "MI_KitConcrete")
    # Sloped coastal earthen/concrete perimeter berms outside the blast walls
    mb.add_box((hx + 2.4, 0.0, berm_h * 0.5), (5.0, apron_y + 2.0, berm_h), "MI_KitConcrete")
    mb.add_box((2.0, hy + 2.4, berm_h * 0.5), (apron_x + 4.0, 5.0, berm_h), "MI_KitConcrete")
    mb.add_box((2.0, -(hy + 2.4), berm_h * 0.4), (apron_x - 6.0, 4.4, berm_h * 0.8), "MI_KitConcrete")

    # 2. Heavy concrete GSE blast bunker (propellant valve / HPU shelter) on the south-east pad apron
    bx, by = 14.5, -27.5
    mb.add_box((bx, by, bunk_h * 0.5), (bunk_w, bunk_l, bunk_h), "MI_KitConcrete")
    # Blast parapet lip & roof HVAC/vent units
    mb.add_box((bx - bunk_w * 0.45, by, bunk_h + 0.55), (0.85, bunk_l + 0.4, 1.1), "MI_KitConcrete")
    for vy in (-5.0, 0.0, 5.0):
        mb.add_box((bx + 0.8, by + vy, bunk_h + 0.65), (2.2, 2.6, 1.3), "MI_KitSteel_Painted")
    # Blast-rated steel access doors facing away from OLM (+X)
    for dy in (-4.0, 4.0):
        mb.add_box((bx + bunk_w * 0.5 + 0.12, by + dy, 1.4), (0.25, 1.8, 2.6), "MI_KitSteel_Dark")

    # 3. Pad-side service & utility structures (electrical switchgear shelter + HPU cabinet bank)
    # Containerized electrical switchgear & telemetry building near north-west pad apron
    sx, sy = -15.5, 29.0
    mb.add_box((sx, sy, 1.9), (6.5, 13.5, 3.8), "MI_KitSteel_Painted")
    mb.add_box((sx, sy, 3.95), (6.9, 13.9, 0.3), "MI_KitSteel_Dark")
    for cy in (-3.5, 3.5):
        mb.add_box((sx + 3.45, sy + cy, 1.6), (0.5, 1.4, 1.8), "MI_KitSteel_Dark")
    # Hydraulic power unit (HPU) / pneumatic skid bank south-west near tower access road
    mb.add_box((-16.5, -24.0, 1.65), (5.2, 10.5, 3.3), "MI_KitSteel_Dark")
    mb.add_box((-16.5, -24.0, 0.2), (6.2, 11.5, 0.4), "MI_KitConcrete")

    # 4. Elevated cryogenic supply pipe bridge from tank-farm side (-Y/-X) toward OLM-1 (-X) BQD riser
    pipe_x = -19.0
    for z_pipe, mat in ((3.6, "MI_KitCryo_LOX"), (4.5, "MI_KitCryo_CH4")):
        mb.add_tube((pipe_x, -hy + 1.0, z_pipe), (pipe_x, -2.0, z_pipe), 0.36, mat, segments=8)
        mb.add_tube((pipe_x, -2.0, z_pipe), (-12.0, -2.0, z_pipe), 0.36, mat, segments=8)
    # Steel pipe-rack bent frames every 8 m along the supply bridge
    for py in (-40.0, -32.0, -24.0, -16.0, -8.0, -2.0):
        for dx in (-1.2, 1.2):
            mb.add_box((pipe_x + dx, py, 2.5), (0.35, 0.35, 5.0), "MI_KitSteel_Dark")
        mb.add_box((pipe_x, py, 3.2), (2.7, 0.35, 0.35), "MI_KitSteel_Dark")
        mb.add_box((pipe_x, py, 4.9), (2.7, 0.35, 0.35), "MI_KitSteel_Dark")

    # 5. Perimeter security fencing (2.8 m tall) along east, north, and south pad boundaries
    def add_fence_run(p0: tuple[float, float], p1: tuple[float, float]) -> None:
        dx = p1[0] - p0[0]
        dy = p1[1] - p0[1]
        length = math.hypot(dx, dy)
        posts = max(2, int(round(length / 5.5)) + 1)
        for i in range(posts):
            t = i / (posts - 1)
            px = p0[0] + dx * t
            py = p0[1] + dy * t
            mb.add_box((px, py, fence_h * 0.5), (0.14, 0.14, fence_h), "MI_KitSteel_Painted")
        for rz in (0.4, fence_h * 0.55, fence_h - 0.08):
            mb.add_beam((p0[0], p0[1], rz), (p1[0], p1[1], rz), 0.08, 0.08, "MI_KitSteel_Painted")

    add_fence_run((hx + 0.5, -hy), (hx + 0.5, hy))
    add_fence_run((-hx + 2.0, hy + 0.5), (hx + 0.5, hy + 0.5))
    add_fence_run((-hx + 2.0, -hy - 0.5), (hx + 0.5, -hy - 0.5))

    # 6. Four tall (24.0 m) stadium floodlight masts around Pad 1 perimeter with LED lamp banks
    mast_coords = [
        (hx - 2.5, hy - 3.0),
        (hx - 2.5, -hy + 3.0),
        (-hx + 3.0, hy - 3.5),
        (-hx + 3.0, -hy + 3.5),
    ]
    for mx, my in mast_coords:
        # Concrete pedestal base
        mb.add_box((mx, my, 0.6), (1.8, 1.8, 1.2), "MI_KitConcrete")
        # Tapered steel mast pole (two segments)
        mb.add_tube((mx, my, 1.2), (mx, my, mast_h * 0.55), 0.36, "MI_KitSteel_Painted", segments=8)
        mb.add_tube((mx, my, mast_h * 0.55), (mx, my, mast_h - 0.6), 0.24, "MI_KitSteel_Painted", segments=8)
        # Cross-arm rack aimed inward toward OLM-1 (0, 0)
        ang_to_pad = math.atan2(-my, -mx)
        mb.add_box((mx, my, mast_h - 0.6), (0.65, 3.8, 0.45), "MI_KitSteel_Dark", yaw_deg=math.degrees(ang_to_pad))
        # Glowing LED floodlight bank facing pad center
        ca, sa = math.cos(ang_to_pad), math.sin(ang_to_pad)
        mb.add_box(
            (mx + ca * 0.45, my + sa * 0.45, mast_h - 0.35),
            (0.35, 3.4, 0.95),
            "MI_KitEmissive_White",
            yaw_deg=math.degrees(ang_to_pad),
        )

    return mb



def build_pad2_structures(dims: dict) -> MeshBuilder:
    """Remaining Starbase Pad 2 (OLP-2) pad structures (Issue #40).

    Anchored at the Pad 2 OLM origin (0, 0, 0) so TowerKitActor attaches it directly alongside SM_OLM_PadB.
    Includes: extended concrete apron & north/south flame-trench exhaust exit aprons, reinforced
    blast walls, coastal perimeter berms, security perimeter fencing & gate, 4x 24 m floodlight
    masts with emissive luminaire banks, pad-side GSE valve/HPU bunker & Power/Comms switchgear
    shelter, elevated cryogenic propellant pipe bridge, deluge tie-in header vault, and elevated
    steel maintenance walkways.
    """
    ps = dims["pad2_structures"]
    ap_x = val(ps["apron_width_x_m"])
    ap_y = val(ps["apron_length_y_m"])
    bw_h = val(ps["blast_wall_height_m"])
    gse_h = val(ps["gse_bunker_height_m"])
    fence_h = val(ps["perimeter_fence_height_m"])
    mast_h = val(ps["floodlight_mast_height_m"])
    berm_h = val(ps["berm_height_m"])

    mb = MeshBuilder()

    # Extended Pad 2 concrete apron & north/south flame-trench exhaust exit aprons
    mb.add_box((0.0, 0.0, -0.35), (ap_x, ap_y, 0.7), "MI_KitConcrete")
    for sy in (-1.0, 1.0):
        # Reinforced flame-trench exhaust exit slabs beyond the 52 m trench walls
        mb.add_box((0.0, sy * (ap_y * 0.5 - 4.5), 0.12), (24.0, 11.0, 0.24), "MI_KitHeatStain")

    # Reinforced concrete perimeter blast walls protecting GSE shelters & roadway from trench exhaust
    mb.add_box((ap_x * 0.5 - 1.2, 0.0, bw_h * 0.5), (1.3, ap_y * 0.74, bw_h), "MI_KitConcrete")
    for sy in (-1.0, 1.0):
        mb.add_box((14.0, sy * (ap_y * 0.5 - 1.4), bw_h * 0.5), (26.0, 1.2, bw_h), "MI_KitConcrete")
        # Concrete blast wall pilaster buttresses
        for bx in (4.0, 14.0, 24.0):
            mb.add_box((bx, sy * (ap_y * 0.5 - 2.3), bw_h * 0.42), (1.0, 1.6, bw_h * 0.84), "MI_KitConcrete")

    # Pad-side GSE cryogenic valve & HPU blast bunker (+X/+Y quadrant inside blast wall)
    bk_x, bk_y = 22.0, 22.0
    mb.add_box((bk_x, bk_y, gse_h * 0.5), (10.5, 16.0, gse_h), "MI_KitConcrete")
    mb.add_box((bk_x, bk_y, gse_h + 0.35), (11.1, 16.6, 0.7), "MI_KitSteel_Dark")
    # Armored roof vents & HVAC units
    for vy in (-4.2, 0.0, 4.2):
        mb.add_box((bk_x, bk_y + vy, gse_h + 1.15), (2.2, 1.8, 0.9), "MI_KitSteel_Painted")

    # Pad-side Power & Comms / electrical switchgear shelter (+X/-Y quadrant)
    sw_x, sw_y = 22.0, -21.5
    mb.add_box((sw_x, sw_y, gse_h * 0.44), (9.0, 13.5, gse_h * 0.88), "MI_KitSteel_Painted")
    mb.add_box((sw_x, sw_y, gse_h * 0.88 + 0.25), (9.4, 13.9, 0.5), "MI_KitSteel_Dark")
    mb.add_box((sw_x - 4.7, sw_y, 1.4), (0.6, 3.2, 2.8), "MI_KitSteel_Dark")  # blast door

    # Elevated cryogenic propellant pipe bridge (LOX, CH4, GN2) tying OLM-2 +X feed headers to pad edge
    rack_x0, rack_x1 = 27.5, ap_x * 0.5 + 8.0
    for bx in (28.5, 33.5, 37.5):
        for sy_p in (-6.2, 6.2):
            mb.add_beam((bx, sy_p, 0.0), (bx, sy_p, 4.6), 0.34, 0.34, "MI_KitSteel_Dark")
        mb.add_beam((bx, -6.2, 4.4), (bx, 6.2, 4.4), 0.32, 0.32, "MI_KitSteel_Dark")
    mb.add_tube((rack_x0, -3.8, 4.9), (rack_x1, -3.8, 4.9), 0.46, "MI_KitCryo_LOX", segments=10)
    mb.add_tube((rack_x0,  3.8, 4.9), (rack_x1,  3.8, 4.9), 0.46, "MI_KitCryo_CH4", segments=10)
    mb.add_tube((rack_x0,  0.0, 4.85), (rack_x1,  0.0, 4.85), 0.28, "MI_KitSteel_Painted", segments=8)

    # Water deluge tie-in header vault & twin manifold mains on -X flank (linking to Starbase deluge farm)
    dv_x = -26.5
    mb.add_box((dv_x, 0.0, 1.5), (5.0, 10.0, 3.0), "MI_KitConcrete")
    mb.add_box((dv_x, 0.0, 3.15), (5.4, 10.4, 0.35), "MI_KitDeluge_Steel")
    for sy_d in (-2.4, 2.4):
        mb.add_tube((dv_x - 8.0, sy_d, 1.15), (dv_x + 2.5, sy_d, 1.15), 0.56, "MI_KitDeluge_WaterTank", segments=10)

    # Elevated steel maintenance walkways connecting GSE bunker, deluge vault, and OLM-2 stair bases
    mb.add_box((19.5, 11.5, 0.55), (2.2, 10.0, 0.22), "MI_KitSteel_Painted")
    mb.add_box((0.0, 22.8, 0.55), (26.0, 2.0, 0.22), "MI_KitSteel_Painted")
    mb.add_beam((-13.0, 23.7, 1.55), (13.0, 23.7, 1.55), 0.06, 0.06, "MI_KitSteel_Painted")
    mb.add_beam((-13.0, 21.9, 1.55), (13.0, 21.9, 1.55), 0.06, 0.06, "MI_KitSteel_Painted")

    # Coastal earthen/concrete perimeter berms along Pad 2 mudflat boundary
    berm_y = ap_y * 0.5 + 3.2
    for sy in (-1.0, 1.0):
        mb.add_box((0.0, sy * berm_y, berm_h * 0.5), (ap_x + 8.0, 4.6, berm_h), "MI_KitConcrete")
    mb.add_box((ap_x * 0.5 + 3.4, 0.0, berm_h * 0.5), (4.6, ap_y + 4.0, berm_h), "MI_KitConcrete")

    # Security perimeter fencing along +X and +-Y boundaries with steel posts & horizontal rails
    fx = ap_x * 0.5 + 0.8
    fy = ap_y * 0.5 + 0.6
    for sy in (-1.0, 1.0):
        mb.add_beam((-ap_x * 0.5, sy * fy, fence_h), (fx, sy * fy, fence_h), 0.07, 0.07, "MI_KitSteel_Dark")
        mb.add_beam((-ap_x * 0.5, sy * fy, fence_h * 0.5), (fx, sy * fy, fence_h * 0.5), 0.06, 0.06, "MI_KitSteel_Dark")
        for px in range(-28, 32, 6):
            mb.add_beam((float(px), sy * fy, 0.0), (float(px), sy * fy, fence_h), 0.09, 0.09, "MI_KitSteel_Dark")
    mb.add_beam((fx, -fy, fence_h), (fx, fy, fence_h), 0.07, 0.07, "MI_KitSteel_Dark")
    mb.add_beam((fx, -fy, fence_h * 0.5), (fx, fy, fence_h * 0.5), 0.06, 0.06, "MI_KitSteel_Dark")
    for py in range(-36, 40, 6):
        mb.add_beam((fx, float(py), 0.0), (fx, float(py), fence_h), 0.09, 0.09, "MI_KitSteel_Dark")

    # Four 24 m perimeter floodlight masts illuminating Pad 2 (SpaceX Flight 13 night stacking clip)
    mast_coords = [
        (-ap_x * 0.45, -ap_y * 0.44),
        (-ap_x * 0.45,  ap_y * 0.44),
        ( ap_x * 0.45, -ap_y * 0.44),
        ( ap_x * 0.45,  ap_y * 0.44),
    ]
    for mx, my in mast_coords:
        # Concrete plinth + tapered steel floodlight mast + luminaire crossarm
        mb.add_box((mx, my, 0.6), (1.8, 1.8, 1.2), "MI_KitConcrete")
        mb.add_tube((mx, my, 1.2), (mx, my, mast_h - 0.5), 0.30, "MI_KitSteel_Dark", segments=8)
        yaw = math.degrees(math.atan2(-my, -mx))
        mb.add_box((mx, my, mast_h - 0.45), (0.65, 3.6, 0.75), "MI_KitSteel_Painted", yaw_deg=yaw)
        mb.add_box((mx, my, mast_h - 0.45), (0.72, 3.2, 0.55), "MI_KitEmissive_White", yaw_deg=yaw)

    return mb

def build_deluge_farm_starbase(dims: dict) -> MeshBuilder:
    """Modular Starbase water deluge tank & pump farm (OSM ways 1454334531-1454334538, 1527519851-1527519853).

    Models the 11 horizontal water deluge storage tanks (5 long ~39.2 m x 3.41 m + 6 short ~25.96 m x 3.51 m)
    on concrete cradles, high-pressure nitrogen pressurization bottle bank, deluge pump/valve skid house,
    and twin high-pressure discharge manifold headers.
    """
    dg = dims["deluge"]
    long_l = val(dg["deluge_water_tank_long_length_m"])
    long_d = val(dg["deluge_water_tank_long_diameter_m"])
    short_l = val(dg["deluge_water_tank_short_length_m"])
    short_d = val(dg["deluge_water_tank_short_diameter_m"])
    main_r = val(dg["pad2_supply_main_diameter_m"]) * 0.5

    mb = MeshBuilder()
    # Concrete tank farm foundation pad
    mb.add_box((0.0, 0.0, 0.25), (54.0, long_l + 10.0, 0.5), "MI_KitConcrete")

    # 5 long horizontal water deluge tanks (left bank, X = -22..-6 m, pitch 4.0 m)
    pitch = 4.0
    for i in range(5):
        cx = -21.0 + i * pitch
        _add_horizontal_cryo_tank(mb, cx, 0.0, long_l, long_d, 90.0, 1.0, "MI_KitDeluge_WaterTank", commodity="water", segments=14)
        # Drop riser into discharge header at +Y end
        mb.add_tube((cx, long_l * 0.5 - 0.8, 1.3), (cx, long_l * 0.5 + 2.2, 1.3), 0.26, "MI_KitDeluge_Steel", segments=8)

    # 6 short horizontal water deluge tanks (right bank, X = 1..21 m, pitch 4.0 m)
    for i in range(6):
        cx = 1.0 + i * pitch
        cy = (long_l - short_l) * 0.5
        _add_horizontal_cryo_tank(mb, cx, cy, short_l, short_d, 90.0, 1.0, "MI_KitDeluge_WaterTank", commodity="water", segments=14)
        mb.add_tube((cx, long_l * 0.5 - 0.8, 1.3), (cx, long_l * 0.5 + 2.2, 1.3), 0.26, "MI_KitDeluge_Steel", segments=8)

    # Twin high-pressure water deluge collector headers along the +Y manifold edge
    hdr_y = long_l * 0.5 + 2.2
    mb.add_tube((-23.0, hdr_y, 1.3), (23.0, hdr_y, 1.3), main_r, "MI_KitDeluge_WaterTank", segments=10)
    mb.add_tube((-23.0, hdr_y + 1.4, 1.3), (23.0, hdr_y + 1.4, 1.3), main_r * 0.82, "MI_KitDeluge_Steel", segments=10)

    # Deluge pump / high-pressure valve skid house beside the short tank bank
    mb.add_box((11.0, -long_l * 0.5 + 4.5, 2.4), (18.0, 6.2, 3.8), "MI_KitSteel_Dark")
    mb.add_box((11.0, -long_l * 0.5 + 4.5, 4.45), (18.6, 6.6, 0.35), "MI_KitSteel_Painted")
    # High-pressure GN2 pressurization bottle rack (6 vertical pressure bottles)
    for i in range(6):
        bx = 4.0 + i * 2.6
        by = -long_l * 0.5 + 1.0
        mb.add_tube((bx, by, 0.5), (bx, by, 7.2), 0.48, "MI_KitSteel_Painted", segments=10)

    return mb


def _add_horizontal_cryo_tank(
    mb: MeshBuilder,
    cx: float,
    cy: float,
    length: float,
    diameter: float,
    yaw_deg: float,
    clearance: float,
    cladding_mat: str,
    commodity: str = "lox",
    segments: int = 16,
) -> None:
    """Add a horizontal ASME-style cryogenic storage bullet tank with saddles, bands, and vent stack."""
    rad = math.radians(yaw_deg)
    ax, ay = math.cos(rad), math.sin(rad)
    px, py = -ay, ax
    r = diameter * 0.5
    zc = clearance + r
    half_l = length * 0.5

    p0 = (cx - ax * half_l, cy - ay * half_l, zc)
    p1 = (cx + ax * half_l, cy + ay * half_l, zc)
    mb.add_capsule(p0, p1, r, cladding_mat, segments=segments, dome_rings=3, dome_ratio=0.55)

    # Reinforced-concrete cradle saddles along the barrel
    saddle_h = clearance + r * 0.38
    saddle_w = diameter * 0.86
    saddle_t = 0.75
    for frac in (-0.36, -0.18, 0.0, 0.18, 0.36):
        sx = cx + ax * (frac * length)
        sy = cy + ay * (frac * length)
        mb.add_oriented_box(
            (sx, sy, saddle_h * 0.5),
            (ax, ay, 0.0),
            (px, py, 0.0),
            (0.0, 0.0, 1.0),
            saddle_t * 0.5, saddle_w * 0.5, saddle_h * 0.5,
            "MI_KitConcrete",
        )

    # Circumferential cladding/stiffening bands
    band_mat = "MI_KitSteel_Dark" if commodity.startswith("ch4") else "MI_KitSteel_Painted"
    for frac in (-0.27, 0.0, 0.27):
        bx = cx + ax * (frac * length)
        by = cy + ay * (frac * length)
        bp0 = (bx - ax * 0.12, by - ay * 0.12, zc)
        bp1 = (bx + ax * 0.12, by + ay * 0.12, zc)
        mb.add_open_band(bp0, bp1, r + 0.06, band_mat, segments=segments)

    # Top cryogenic pressure-relief / boil-off vent hardware distinguishing LOX vs CH4
    # North end (lower Y in UE South-positive coords -> +axis when yaw ~ -77 deg)
    north_sign = 1.0 if ay < 0 else -1.0
    vx = cx + ax * (north_sign * half_l * 0.72)
    vy = cy + ay * (north_sign * half_l * 0.72)
    z_top = clearance + diameter
    if commodity.startswith("ch4"):
        # CH4 tanks: taller boil-off vent riser + dual pressure-relief dome + darkened flare/vent tip
        mb.add_tube((vx, vy, z_top - 0.1), (vx, vy, z_top + 1.85), 0.22, "MI_KitSteel_Dark", segments=8)
        mb.add_tube((vx, vy, z_top + 1.85), (vx, vy, z_top + 2.35), 0.26, "MI_KitHeatStain", segments=8)
        vx2 = cx - ax * (north_sign * half_l * 0.25)
        vy2 = cy - ay * (north_sign * half_l * 0.25)
        mb.add_tube((vx2, vy2, z_top - 0.1), (vx2, vy2, z_top + 0.95), 0.20, "MI_KitSteel_Dark", segments=8)
    else:
        # LOX / LN2 tanks: compact top pressure-relief vent manifold
        mb.add_tube((vx, vy, z_top - 0.1), (vx, vy, z_top + 1.05), 0.20, "MI_KitSteel_Painted", segments=8)

    # North-end cryogenic manifold stub connecting tank head toward pipe rack
    nx = cx + ax * (north_sign * (half_l - 0.4))
    ny = cy + ay * (north_sign * (half_l - 0.4))
    ex = cx + ax * (north_sign * (half_l + 1.8))
    ey = cy + ay * (north_sign * (half_l + 1.8))
    mb.add_tube((nx, ny, clearance + r * 0.55), (ex, ey, clearance + r * 0.55), 0.24, "MI_KitSteel_Dark", segments=8)
    mb.add_tube((ex, ey, 0.35), (ex, ey, clearance + r * 0.55), 0.24, "MI_KitSteel_Dark", segments=8)


def _add_vertical_cryo_tank(
    mb: MeshBuilder,
    cx: float,
    cy: float,
    diameter: float,
    height: float,
    segments: int = 16,
) -> None:
    """Add a vertical cylindrical commodity / LN2 / vent tank on a concrete plinth."""
    r = diameter * 0.5
    plinth_h = 0.65
    mb.add_box((cx, cy, plinth_h * 0.5), (diameter + 0.7, diameter + 0.7, plinth_h), "MI_KitConcrete")
    mb.add_capsule(
        (cx, cy, plinth_h),
        (cx, cy, height),
        r,
        "MI_KitSteel_Painted",
        segments=segments,
        dome_rings=3,
        dome_ratio=0.5,
    )
    # Side cryogenic riser pipe + top vent collar
    mb.add_tube((cx + r + 0.22, cy, plinth_h), (cx + r + 0.22, cy, height - r * 0.4), 0.14, "MI_KitSteel_Dark", segments=8)
    mb.add_tube((cx, cy, height - 0.15), (cx, cy, height + 0.9), 0.22, "MI_KitHeatStain", segments=8)


def build_tank_farm_lox(dims: dict) -> MeshBuilder:
    """Standalone horizontal LOX cryo bullet tank (OSM way/1240890702, 48.6 m x 5.85 m)."""
    tf = dims["tank_farm"]
    mb = MeshBuilder()
    _add_horizontal_cryo_tank(
        mb,
        0.0,
        0.0,
        val(tf["lox_tank_length_m"]),
        val(tf["lox_tank_diameter_m"]),
        0.0,
        val(tf["saddle_clearance_m"]),
        "MI_KitCryo_LOX",
        commodity="lox",
        segments=16,
    )
    return mb


def build_tank_farm_ch4(dims: dict) -> MeshBuilder:
    """Standalone horizontal liquid methane (CH4) cryo bullet tank (OSM way/1527519850, 48.55 m x 5.72 m)."""
    tf = dims["tank_farm"]
    mb = MeshBuilder()
    _add_horizontal_cryo_tank(
        mb,
        0.0,
        0.0,
        val(tf["ch4_tank_length_m"]),
        val(tf["ch4_tank_diameter_m"]),
        0.0,
        val(tf["saddle_clearance_m"]),
        "MI_KitCryo_CH4",
        commodity="ch4",
        segments=16,
    )
    return mb


def build_tank_farm_vertical(dims: dict) -> MeshBuilder:
    """Standalone vertical commodity / LN2 / vent tank (OSM way/1254512852, 2.80 m x 14.5 m)."""
    tf = dims["tank_farm"]
    mb = MeshBuilder()
    _add_vertical_cryo_tank(
        mb,
        0.0,
        0.0,
        val(tf["vertical_vent_tank_diameter_m"]),
        val(tf["vertical_vent_tank_height_m"]),
        segments=16,
    )
    return mb


def build_tank_farm_starbase(dims: dict) -> MeshBuilder:
    """Complete Starbase Orbital Launch Pad Tank Farm anchored at Sites.json starbase.tankFarm.

    Includes all 26 OSM-tracked horizontal LOX, CH4, and LN2 tanks, 7 vertical commodity/vent cylinders,
    the 149.8 m x 5.5 m south concrete blast wall (OSM way/1240890715), the elevated north cryogenic
    transfer pipe rack (OSM way/1240890708), and the west pump/subcooler skid bays.
    """
    tf = dims["tank_farm"]
    layout = dims["tank_farm_layout"]
    clearance = val(tf["saddle_clearance_m"])
    vert_tall_h = val(tf["vertical_vent_tank_height_m"])
    wall_t = val(tf["blast_wall_thickness_m"])
    rack_h = val(tf["pipe_rack_height_m"])
    rack_w = val(tf["pipe_rack_width_m"])
    skid_h = val(tf["subcooler_skid_height_m"])

    mb = MeshBuilder()

    # 1. All provenance-tracked horizontal & vertical storage tanks
    for idx, t in enumerate(layout["tanks"]):
        comm = t["commodity"]
        rx, ry = float(t["rel_x_m"]), float(t["rel_y_m"])
        if comm == "vertical_vent":
            # Tall vent/LN2 towers at key manifold stations; OSM height=6.0 m for lower base vessels
            osm_h = t.get("osm_height_m")
            h = float(osm_h) if (osm_h is not None and idx % 2 == 0) else vert_tall_h
            _add_vertical_cryo_tank(mb, rx, ry, float(t["diameter_m"]), h, segments=12)
        else:
            if comm == "lox":
                mat = "MI_KitCryo_LOX"
            elif comm.startswith("ch4"):
                mat = "MI_KitCryo_CH4"
            else:
                mat = "MI_KitSteel_Painted"
            _add_horizontal_cryo_tank(
                mb,
                rx,
                ry,
                float(t["length_m"]),
                float(t["diameter_m"]),
                float(t["yaw_deg"]),
                clearance,
                mat,
                commodity=comm,
                segments=14,
            )

    # 2. South concrete blast / containment berm wall (OSM way/1240890715)
    bw = layout["blast_wall_south"]
    wx0, wy0 = float(bw["p0_rel_m"][0]), float(bw["p0_rel_m"][1])
    wx1, wy1 = float(bw["p1_rel_m"][0]), float(bw["p1_rel_m"][1])
    wall_h = float(bw["height_m"])
    wdx, wdy = wx1 - wx0, wy1 - wy0
    wlen = math.hypot(wdx, wdy)
    ux, uy = wdx / wlen, wdy / wlen
    nx, ny = -uy, ux
    mb.add_oriented_box(
        ((wx0 + wx1) * 0.5, (wy0 + wy1) * 0.5, wall_h * 0.5),
        (ux, uy, 0.0),
        (nx, ny, 0.0),
        (0.0, 0.0, 1.0),
        wlen * 0.5, wall_t * 0.5, wall_h * 0.5,
        "MI_KitConcrete",
    )
    # Concrete counterfort buttresses along the blast wall
    n_but = max(2, int(wlen / 15.0))
    for i in range(n_but + 1):
        frac = i / n_but
        bx = wx0 + wdx * frac
        by = wy0 + wdy * frac
        mb.add_oriented_box(
            (bx, by, wall_h * 0.45),
            (ux, uy, 0.0),
            (nx, ny, 0.0),
            (0.0, 0.0, 1.0),
            0.325, (wall_t + 1.1) * 0.5, wall_h * 0.45,
            "MI_KitConcrete",
        )
    # East perimeter low concrete containment berm along south edge of CH4 bank
    ex0, ey0 = wx1 + ux * 12.0, wy1 + uy * 12.0
    ex1, ey1 = 96.0, 44.0
    edx, edy = ex1 - ex0, ey1 - ey0
    elen = math.hypot(edx, edy)
    eux, euy = edx / elen, edy / elen
    enx, eny = -euy, eux
    mb.add_oriented_box(
        ((ex0 + ex1) * 0.5, (ey0 + ey1) * 0.5, 1.6),
        (eux, euy, 0.0),
        (enx, eny, 0.0),
        (0.0, 0.0, 1.0),
        elen * 0.5, wall_t * 0.5, 1.6,
        "MI_KitConcrete",
    )

    # 3. Elevated cryogenic transfer pipe rack & parallel LOX/CH4/LN2 headers (OSM way/1240890708)
    pts = layout["main_pipeline"]["points_rel_m"]
    for i in range(len(pts) - 1):
        x0, y0 = float(pts[i][0]), float(pts[i][1])
        x1, y1 = float(pts[i + 1][0]), float(pts[i + 1][1])
        sdx, sdy = x1 - x0, y1 - y0
        slen = math.hypot(sdx, sdy)
        if slen < 1.0:
            continue
        sux, suy = sdx / slen, sdy / slen
        snx, sny = -suy, sux
        # Parallel insulated LOX (white), CH4 (cream), and LN2/utility (dark steel) transfer headers
        for off, pmat, rad_p in ((-0.95, "MI_KitCryo_LOX", 0.34), (0.0, "MI_KitCryo_CH4", 0.34), (0.95, "MI_KitSteel_Dark", 0.26)):
            mb.add_tube(
                (x0 + snx * off, y0 + sny * off, rack_h),
                (x1 + snx * off, y1 + sny * off, rack_h),
                rad_p,
                pmat,
                segments=8,
            )
        # Steel portal bents supporting the pipe rack every ~12 m
        n_bents = max(2, int(slen / 12.0))
        for b in range(n_bents + 1):
            frac = b / n_bents
            bx, by = x0 + sdx * frac, y0 + sdy * frac
            for side in (-1.0, 1.0):
                px_b = bx + snx * (side * rack_w * 0.5)
                py_b = by + sny * (side * rack_w * 0.5)
                mb.add_beam((px_b, py_b, 0.0), (px_b, py_b, rack_h + 0.4), 0.28, 0.28, "MI_KitSteel_Dark")
            mb.add_beam(
                (bx - snx * (rack_w * 0.55), by - sny * (rack_w * 0.55), rack_h - 0.35),
                (bx + snx * (rack_w * 0.55), by + sny * (rack_w * 0.55), rack_h - 0.35),
                0.28,
                0.28,
                "MI_KitSteel_Dark",
            )

    # 4. West cryogenic pump & subcooler skid bays (visible venting in SpaceX Critical Path t=1720s)
    row_rad = math.radians(val(tf["row_heading_deg"]))
    rux, ruy = math.cos(row_rad), math.sin(row_rad)
    rnx, rny = -ruy, rux
    for bay_idx, (bx, by) in enumerate(((-142.0, -24.0), (-154.0, -27.0))):
        # Concrete skid pad
        mb.add_oriented_box(
            (bx, by, 0.35),
            (rux, ruy, 0.0),
            (rnx, rny, 0.0),
            (0.0, 0.0, 1.0),
            4.75, 12.0, 0.35,
            "MI_KitConcrete",
        )
        # 6 cryo pump/subcooler units per bay
        for u in range(6):
            off_y = (u - 2.5) * 3.6
            ux_c = bx + rnx * off_y
            uy_c = by + rny * off_y
            mb.add_oriented_box(
                (ux_c, uy_c, 0.7 + skid_h * 0.4),
                (rux, ruy, 0.0),
                (rnx, rny, 0.0),
                (0.0, 0.0, 1.0),
                2.6, 1.1, skid_h * 0.4,
                "MI_KitSteel_Dark",
            )
            # Vertical cryo heat-exchanger / vent drum on each skid
            mb.add_tube((ux_c, uy_c, 0.7 + skid_h * 0.6), (ux_c, uy_c, 0.7 + skid_h * 1.15), 0.55, "MI_KitCryo_LOX" if bay_idx == 0 else "MI_KitSteel_Painted", segments=8)

    return mb



def _rot_xy(x: float, y: float, cx: float, cy: float, heading_deg: float) -> Tuple[float, float]:
    """Rotate local (x, y) by heading_deg around Z and translate by (cx, cy)."""
    r = math.radians(heading_deg)
    c, s = math.cos(r), math.sin(r)
    return (cx + x * c - y * s, cy + x * s + y * c)


def _gigabay_site_frame(poly: list[tuple[float, float]]):
    """Site frame of the Gigabay OSM polygon: +u along the long axis (heading ~43.8 deg, SE), +v perpendicular
    (+v = SW, toward the parking lot; -v = NE, the wall shared with Starfactory)."""
    best = None
    n = len(poly)
    for i in range(n):
        ax, ay = poly[i]
        bx, by = poly[(i + 1) % n]
        el = math.hypot(bx - ax, by - ay)
        if el < 1e-6:
            continue
        ux, uy = (bx - ax) / el, (by - ay) / el
        vx, vy = -uy, ux
        us = [x * ux + y * uy for x, y in poly]
        vs = [x * vx + y * vy for x, y in poly]
        area = (max(us) - min(us)) * (max(vs) - min(vs))
        if best is None or area < best[0]:
            best = (area, ux, uy, vx, vy)
    _, ux, uy, vx, vy = best
    us = [x * ux + y * uy for x, y in poly]
    vs = [x * vx + y * vy for x, y in poly]
    if (max(us) - min(us)) < (max(vs) - min(vs)):
        ux, uy, vx, vy = vx, vy, -ux, -uy
    # +u points SE (positive east component in the game frame)
    if ux < 0.0:
        ux, uy = -ux, -uy
    vx, vy = -uy, ux  # +90 deg from +u -> SW
    return (ux, uy), (vx, vy)


def _add_gigabay_osm_footprint(mb: MeshBuilder, dims: dict) -> None:
    """Gigabay exterior shell extruded from its exact OSM way/1413320503 footprint (#19, upgraded for #20).

    Used by both the standalone SM_Gigabay and the assembled SM_ProductionSite_Starbase, in the game frame
    relative to the Gigabay centroid, so both meshes share one footprint, door layout and Starfactory join.

    Issue #20 facade layout (see kit_dims.json > gigabay20):
      * Four large doors, two per transfer aisle, on the two end (short-axis) facades: the SE facade
        (TX 4 / Boca Chica Blvd side) and the NW facade (ring yard side). Their jambs are the paired
        intermediate nodes of OSM way/1413320503 on those two facades (~18-19 m wide each).
      * Starfactory join: the NE long facade shared with Starfactory relation/20322867 (OSM segments
        coincident with Starfactory outer way/793507091), marked by a join band up to the Starfactory roof.
      * No exterior cranes or staging and no interior detail (final tower crane removed 26 Nov 2026; the
        stacking-cell bridge crane delivered 17 Dec 2026 is staged outside at an unrecorded position).
    Facade projections stay <= 0.7 m outside the OSM outline.
    """
    ps = dims["production_site"]
    g20 = dims["gigabay20"]
    H = float(ps["gigabay_height_m"]["value"])
    parapet_h = float(ps["gigabay_parapet_height_m"]["value"])
    door_h = float(ps["gigabay_door_height_m"]["value"])
    sf_h = float(ps["starfactory_height_m"]["value"])
    frame_w = float(g20["door_frame_width_m"]["value"])
    header_h = float(g20["door_header_height_m"]["value"])
    join_band_h = float(g20["starfactory_join_band_height_m"]["value"])
    body_h = H - parapet_h
    poly = _osm19_poly(dims, "buildings", "gigabay")
    mb.add_polygon_prism(poly, 0.0, body_h, "MI_KitSteel_Painted", "MI_KitSteel_Painted")
    mb.add_polygon_prism(poly, body_h, H, "MI_KitSteel_Dark", "MI_KitSteel_Dark")

    (ux, uy), (vx, vy) = _gigabay_site_frame(poly)

    def uv(p):
        return (p[0] * ux + p[1] * uy, p[0] * vx + p[1] * vy)

    n = len(poly)
    edges = []
    for i in range(n):
        a = poly[i]
        b = poly[(i + 1) % n]
        el = math.hypot(b[0] - a[0], b[1] - a[1])
        if el < 1e-6:
            continue
        tx, ty = (b[0] - a[0]) / el, (b[1] - a[1]) / el
        nx, ny = ty, -tx
        mid = (0.5 * (a[0] + b[0]), 0.5 * (a[1] + b[1]))
        if _pip((mid[0] + nx * 0.5, mid[1] + ny * 0.5), poly):
            nx, ny = -nx, -ny
        edges.append({"a": a, "b": b, "len": el, "t": (tx, ty), "n": (nx, ny), "mid": mid,
                      "ua": uv(a), "ub": uv(b), "mid_uv": uv(mid), "n_uv": (nx * ux + ny * uy, nx * vx + ny * vy)})

    def edge_box(e, s: float, off: float, z: float, st: float, sn: float, sz: float, mat: str) -> None:
        a = e["a"]
        tx, ty = e["t"]
        nx, ny = e["n"]
        cx = a[0] + tx * s + nx * off
        cy = a[1] + ty * s + ny * off
        mb.add_oriented_box((cx, cy, z), (tx, ty, 0.0), (nx, ny, 0.0), (0.0, 0.0, 1.0), st * 0.5, sn * 0.5, sz * 0.5, mat)

    # Facade classification in the site frame
    end_se = [e for e in edges if e["n_uv"][0] > 0.9]
    end_nw = [e for e in edges if e["n_uv"][0] < -0.9]
    join_ne = [e for e in edges if e["n_uv"][1] < -0.9]
    side_sw = [e for e in edges if e["n_uv"][1] > 0.9]

    # Doors: paired intermediate OSM nodes on each end facade bound one door. Collinear node pairs whose
    # spacing is 6..25 m are door openings; record them in kit_dims gigabay20.doors and match here.
    doors = []
    for side, group in (("SE", end_se), ("NW", end_nw)):
        nodes = sorted({round(e["ua"][1], 2) for e in group} | {round(e["ub"][1], 2) for e in group})
        v_lo, v_hi = nodes[0], nodes[-1]
        inner = [v for v in nodes if v_lo + 0.5 < v < v_hi - 0.5]
        # Each door is bounded by a pair of jamb nodes with a centre node between them (two ~9 m leaves),
        # so consecutive inner nodes come in triples: jamb, centre, jamb.
        for k in range(0, len(inner) - 2, 3):
            w = inner[k + 2] - inner[k]
            if 12.0 <= w <= 25.0 and inner[k] < inner[k + 1] < inner[k + 2]:
                doors.append((side, inner[k], inner[k + 2]))

    def door_spans_on(e):
        out = []
        for side, va, vb in doors:
            if (side == "SE" and e in end_se) or (side == "NW" and e in end_nw):
                out.append((va, vb))
        return out

    # Pilasters and girt bands on every facade >= 15 m, kept flush (<= 0.7 m proud)
    for e in edges:
        el = e["len"]
        if el < 15.0:
            continue
        # parameter s along edge; v coordinate along the edge for end facades
        count = max(2, int(el / 15.0))
        for k in range(count + 1):
            s = el * k / count
            px = e["a"][0] + e["t"][0] * s
            py = e["a"][1] + e["t"][1] * s
            pv = uv((px, py))[1]
            if any(va - 1.5 <= pv <= vb + 1.5 for va, vb in door_spans_on(e)):
                continue
            edge_box(e, s, 0.3, body_h * 0.5, 1.2, 0.6, body_h, "MI_KitSteel_Dark")
        for z_band in (22.0, 44.0, 66.0, 88.0, body_h - 1.0):
            edge_box(e, el * 0.5, 0.25, z_band, el, 0.5, 1.4, "MI_KitSteel_Dark")

    # Door panels, jambs and headers
    for side, va, vb in doors:
        group = end_se if side == "SE" else end_nw
        vc = 0.5 * (va + vb)
        w = vb - va
        # edge containing the door centre
        host = None
        for e in group:
            lo, hi = sorted((e["ua"][1], e["ub"][1]))
            if lo - 0.01 <= vc <= hi + 0.01:
                host = e
                break
        if host is None:
            continue
        a_v = host["ua"][1]
        b_v = host["ub"][1]
        s_c = abs(vc - a_v) / max(abs(b_v - a_v), 1e-9) * host["len"]
        z0 = 0.3
        edge_box(host, s_c, 0.15, z0 + door_h * 0.5, w, 0.3, door_h, "MI_KitHeatStain")
        for sgn in (-1.0, 1.0):
            edge_box(host, s_c + sgn * (w * 0.5 + frame_w * 0.5), 0.3, z0 + (door_h + header_h) * 0.5,
                     frame_w, 0.6, door_h + header_h, "MI_KitSteel_Dark")
        edge_box(host, s_c, 0.3, z0 + door_h + header_h * 0.5, w + 2.0 * frame_w, 0.6, header_h, "MI_KitSteel_Dark")

    # Starfactory join band on the shared NE facade, from the ground to the Starfactory roof line
    for e in join_ne:
        edge_box(e, e["len"] * 0.5, 0.2, join_band_h * 0.5, e["len"], 0.4, join_band_h, "MI_KitCryo_LOX")
        edge_box(e, e["len"] * 0.5, 0.25, sf_h + 0.6, e["len"], 0.5, 1.2, "MI_KitSteel_Dark")

    # Aviation obstruction beacons at the OSM corner vertices (top flush with H)
    corners = [poly[i] for i in range(n)]
    us = [uv(p)[0] for p in corners]
    vs = [uv(p)[1] for p in corners]
    for p in corners:
        pu, pv = uv(p)
        if (abs(pu - min(us)) < 0.5 or abs(pu - max(us)) < 0.5) and (abs(pv - min(vs)) < 0.5 or abs(pv - max(vs)) < 0.5):
            mb.add_box((p[0] - 0.0, p[1] - 0.0, H - 0.5), (1.2, 1.2, 1.0), "MI_KitEmissive_Red")


def _osm19_poly(dims: dict, group: str, key: str) -> list[tuple[float, float]]:
    """Issue #19: exact OSM footprint vertices (game-frame metres relative to the Gigabay centroid)."""
    return [(float(x), float(y)) for x, y in dims["production_site_osm19"][group][key]["polygon_rel_m"]]


def _poly_centroid(poly: list[tuple[float, float]]) -> tuple[float, float]:
    a = cx = cy = 0.0
    n = len(poly)
    for i in range(n):
        x0, y0 = poly[i]
        x1, y1 = poly[(i + 1) % n]
        cr = x0 * y1 - x1 * y0
        a += cr
        cx += (x0 + x1) * cr
        cy += (y0 + y1) * cr
    if abs(a) < 1e-9:
        return (sum(p[0] for p in poly) / n, sum(p[1] for p in poly) / n)
    return (cx / (3.0 * a), cy / (3.0 * a))


def _add_megabay_osm_footprint(mb: MeshBuilder, dims: dict, key: str, height_m: float) -> None:
    """Issue #19: Mega Bay 1 / Mega Bay 2 extruded from the exact OSM way footprint (replaces the #41 oriented box,
    which deviated 3.8 m / 4.8 m from the OSM outline). Facade details from #41 (girts, pilasters, rollout door)
    are re-applied on the minimum rotated rectangle of the OSM polygon and kept flush with the shell."""
    ps = dims["production_site"]
    door_w = float(ps["megabay_door_width_m"]["value"])
    door_h = float(ps["megabay_door_height_m"]["value"])
    poly = _osm19_poly(dims, "buildings", key)
    mb.add_polygon_prism(poly, 0.0, height_m - 2.5, "MI_KitSteel_Painted", "MI_KitSteel_Painted")
    mb.add_polygon_prism(poly, height_m - 2.5, height_m, "MI_KitSteel_Dark", "MI_KitSteel_Dark")

    # Minimum rotated rectangle of the OSM polygon -> local frame for facade detail
    best = None
    n = len(poly)
    for i in range(n):
        ax, ay = poly[i]
        bx, by = poly[(i + 1) % n]
        el = math.hypot(bx - ax, by - ay)
        if el < 1e-6:
            continue
        ux, uy = (bx - ax) / el, (by - ay) / el
        vx, vy = -uy, ux
        us = [x * ux + y * uy for x, y in poly]
        vs = [x * vx + y * vy for x, y in poly]
        area = (max(us) - min(us)) * (max(vs) - min(vs))
        if best is None or area < best[0]:
            best = (area, ux, uy, vx, vy, min(us), max(us), min(vs), max(vs))
    _, ux, uy, vx, vy, u0, u1, v0, v1 = best
    if (u1 - u0) < (v1 - v0):  # +u along the long axis
        ux, uy, vx, vy = vx, vy, -ux, -uy
        u0, u1, v0, v1 = v0, v1, -u1, -u0
    um, vm = 0.5 * (u0 + u1), 0.5 * (v0 + v1)
    L, W = u1 - u0, v1 - v0
    U = (ux, uy, 0.0)
    V = (vx, vy, 0.0)
    Z = (0.0, 0.0, 1.0)

    def place_box(lu: float, lv: float, lz: float, su: float, sv: float, sz: float, mat: str) -> None:
        wx = (um + lu) * ux + (vm + lv) * vx
        wy = (um + lu) * uy + (vm + lv) * vy
        mb.add_oriented_box((wx, wy, lz), U, V, Z, su * 0.5, sv * 0.5, sz * 0.5, mat)

    for su in (-0.5, 0.0, 0.5):
        for sv in (-0.5, 0.5):
            place_box(su * L, sv * (W + 0.6), height_m * 0.5, 1.3, 1.1, height_m - 2.0, "MI_KitSteel_Dark")
    for z_g in (20.0, 40.0, 60.0, 80.0):
        if z_g < height_m - 3.0:
            place_box(0.0, W * 0.5 + 0.45, z_g, L + 0.8, 0.8, 1.2, "MI_KitSteel_Dark")
            place_box(0.0, -W * 0.5 - 0.45, z_g, L + 0.8, 0.8, 1.2, "MI_KitSteel_Dark")
    # Tall rollout door on the +v rollout-yard face (as #41)
    place_box(0.0, W * 0.5 + 0.55, 1.0 + door_h * 0.5, door_w, 1.0, door_h, "MI_KitHeatStain")
    place_box(-door_w * 0.5 - 0.7, W * 0.5 + 0.8, 1.0 + door_h * 0.5, 1.4, 1.2, door_h + 1.5, "MI_KitSteel_Dark")
    place_box(door_w * 0.5 + 0.7, W * 0.5 + 0.8, 1.0 + door_h * 0.5, 1.4, 1.2, door_h + 1.5, "MI_KitSteel_Dark")
    place_box(0.0, W * 0.5 + 0.9, 1.0 + door_h + 1.4, door_w + 3.8, 1.5, 2.8, "MI_KitSteel_Dark")
    for su in (-1.0, 1.0):
        for sv in (-1.0, 1.0):
            place_box(su * (L * 0.5 - 1.2), sv * (W * 0.5 - 1.2), height_m - 0.4, 0.9, 0.9, 0.8, "MI_KitEmissive_Red")


def _pip(pt: tuple[float, float], poly: list[tuple[float, float]]) -> bool:
    x, y = pt
    c = False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            c = not c
    return c


def _add_sanchez_and_support(mb: MeshBuilder, dims: dict) -> None:
    """Issue #19: Sanchez site (OSM relation/17099726) perimeter, rocket garden displays, and mapped support buildings."""
    ps = dims["production_site"]
    x = dims["production_site_osm19"]
    curb_h = float(ps["sanchez_perimeter_curb_height_m"]["value"])
    curb_w = float(ps["sanchez_perimeter_curb_width_m"]["value"])
    ring = [(float(a), float(b)) for a, b in x["sanchez_site"]["polygon_rel_m"]]
    for a, b in zip(ring, ring[1:] + ring[:1]):
        mb.add_beam((a[0], a[1], curb_h * 0.5), (b[0], b[1], curb_h * 0.5), curb_w, curb_h, "MI_KitConcrete")

    # Rocket garden displays: S20 and B12 (OSM historic=monument, tagged heights) on display stands
    disp_r = float(ps["rocket_garden_display_diameter_m"]["value"]) * 0.5
    plinth_h = float(ps["rocket_garden_plinth_height_m"]["value"])
    for key, hk in (("s20", "rocket_garden_s20_height_m"), ("b12", "rocket_garden_b12_height_m")):
        cx, cy = _poly_centroid(_osm19_poly(dims, "rocket_garden_displays", key))
        h = float(ps[hk]["value"])
        mb.add_tube((cx, cy, 0.0), (cx, cy, plinth_h), disp_r + 1.5, "MI_KitConcrete", segments=20)
        mb.add_tube((cx, cy, plinth_h), (cx, cy, plinth_h + h), disp_r, "MI_KitDeluge_Steel", segments=20)
    cx, cy = _poly_centroid(_osm19_poly(dims, "rocket_garden_displays", "hls_nosecone"))
    mb.add_polygon_prism(_osm19_poly(dims, "rocket_garden_displays", "hls_nosecone"), 0.0,
                         float(ps["hls_nosecone_marker_height_m"]["value"]), "MI_KitSteel_Painted", "MI_KitSteel_Painted")

    # Mapped support buildings extruded from their OSM footprints
    support_h = {
        "raptor_nest": "raptor_nest_height_m",
        "inventory_tent": "inventory_tent_height_m",
        "ground_fabrication": "ground_fabrication_height_m",
        "sanchez_building_1240886756": "sanchez_support_unmeasured_height_m",
        "sanchez_warehouse_1201582207": "sanchez_support_unmeasured_height_m",
        "sanchez_warehouse_1201582208": "sanchez_support_unmeasured_height_m",
    }
    for key, hk in support_h.items():
        poly = _osm19_poly(dims, "support_buildings", key)
        h = float(ps[hk]["value"])
        mb.add_polygon_prism(poly, 0.0, max(h - 0.6, 0.5), "MI_KitSteel_Painted", "MI_KitSteel_Painted")
        mb.add_polygon_prism(poly, max(h - 0.6, 0.5), h, "MI_KitSteel_Dark", "MI_KitSteel_Dark")


def _add_megabay_geometry(mb: MeshBuilder, dims: dict, cx: float, cy: float, heading_deg: float, length_m: float, width_m: float, height_m: float) -> None:
    """Add Mega Bay 1 or Mega Bay 2 exterior shell, structural frame, rooftop ridge, and tall rollout door."""
    ps = dims["production_site"]
    door_w = float(ps["megabay_door_width_m"]["value"])
    door_h = float(ps["megabay_door_height_m"]["value"])

    r = math.radians(heading_deg)
    ux = (math.cos(r), math.sin(r), 0.0)
    uy = (-math.sin(r), math.cos(r), 0.0)
    uz = (0.0, 0.0, 1.0)

    def place_box(lu: float, lv: float, lz: float, su: float, sv: float, sz: float, mat: str) -> None:
        wx, wy = _rot_xy(lu, lv, cx, cy, heading_deg)
        mb.add_oriented_box((wx, wy, lz), ux, uy, uz, su * 0.5, sv * 0.5, sz * 0.5, mat)

    place_box(0.0, 0.0, 0.5, length_m + 3.0, width_m + 3.0, 1.0, "MI_KitConcrete")
    place_box(0.0, 0.0, 1.0 + (height_m - 3.5) * 0.5, length_m, width_m, height_m - 3.5, "MI_KitSteel_Painted")
    place_box(0.0, 0.0, height_m - 1.25, length_m + 0.8, width_m + 0.8, 2.5, "MI_KitSteel_Dark")

    for su in (-0.5, 0.0, 0.5):
        for sv in (-0.5, 0.5):
            place_box(su * length_m, sv * (width_m + 0.6), height_m * 0.5, 1.3, 1.1, height_m - 2.0, "MI_KitSteel_Dark")
    for z_g in (20.0, 40.0, 60.0, 80.0):
        place_box(0.0, width_m * 0.5 + 0.45, z_g, length_m + 0.8, 0.8, 1.2, "MI_KitSteel_Dark")
        place_box(0.0, -width_m * 0.5 - 0.45, z_g, length_m + 0.8, 0.8, 1.2, "MI_KitSteel_Dark")

    # Tall rollout door on the +v rollout-yard face
    place_box(0.0, width_m * 0.5 + 0.55, 1.0 + door_h * 0.5, door_w, 1.0, door_h, "MI_KitHeatStain")
    place_box(-door_w * 0.5 - 0.7, width_m * 0.5 + 0.8, 1.0 + door_h * 0.5, 1.4, 1.2, door_h + 1.5, "MI_KitSteel_Dark")
    place_box(door_w * 0.5 + 0.7, width_m * 0.5 + 0.8, 1.0 + door_h * 0.5, 1.4, 1.2, door_h + 1.5, "MI_KitSteel_Dark")
    place_box(0.0, width_m * 0.5 + 0.9, 1.0 + door_h + 1.4, door_w + 3.8, 1.5, 2.8, "MI_KitSteel_Dark")

    for su in (-1.0, 1.0):
        for sv in (-1.0, 1.0):
            place_box(su * (length_m * 0.5 - 1.2), sv * (width_m * 0.5 - 1.2), height_m - 0.4, 0.9, 0.9, 0.8, "MI_KitEmissive_Red")


def _add_starfactory_geometry(mb: MeshBuilder, dims: dict) -> None:
    """Extrude Starfactory from its exact 26-vertex OSM outer polygon (way/793507091) to 16.3 m."""
    ps = dims["production_site"]
    layout = dims["production_site_layout"]["buildings"]["starfactory"]
    h = float(ps["starfactory_height_m"]["value"])
    poly = [(float(x), float(y)) for x, y in layout["polygon_rel_m"]]
    mb.add_polygon_prism(poly, 0.0, h - 0.8, "MI_KitCryo_LOX", "MI_KitSteel_Painted")
    mb.add_polygon_prism(poly, h - 0.8, h, "MI_KitSteel_Dark", "MI_KitSteel_Painted")


def build_gigabay(dims: dict) -> MeshBuilder:
    """Standalone SM_Gigabay: exact OSM way/1413320503 footprint in the game frame relative to the Gigabay
    centroid (+Z = 116.0 m), identical to the Gigabay inside SM_ProductionSite_Starbase (issue #20)."""
    mb = MeshBuilder()
    _add_gigabay_osm_footprint(mb, dims)
    return mb


def build_megabay(dims: dict) -> MeshBuilder:
    """Standalone SM_MegaBay centered at origin (53.5 m x 38.1 m x 100.0 m)."""
    ps = dims["production_site"]
    mb = MeshBuilder()
    _add_megabay_geometry(
        mb, dims, 0.0, 0.0, 0.0,
        float(ps["megabay1_length_se_m"]["value"]),
        float(ps["megabay1_width_ne_m"]["value"]),
        float(ps["megabay1_height_m"]["value"]),
    )
    return mb


def build_starfactory(dims: dict) -> MeshBuilder:
    """Standalone SM_Starfactory anchored relative to Gigabay centroid at exact OSM relation/20322867 footprint."""
    mb = MeshBuilder()
    _add_starfactory_geometry(mb, dims)
    return mb


def build_production_site_starbase(dims: dict) -> MeshBuilder:
    """Assembled Starbase Production Site anchored at Gigabay centroid (-3300.73, 1156.05) in Starbase world metres.

    Includes Gigabay (way/1413320503), Mega Bay 1 (way/984432804), Mega Bay 2 (way/1174313744),
    Starfactory (relation/20322867), rollout staging yard, Remedios Ave & TX 4 exit road apron,
    Sanchez Site reference pad, and staged Super Heavy booster + Starship ship ready for rollout (step 1).
    High Bay and Mid Bay are intentionally omitted (demolished).
    """
    mb = MeshBuilder()
    ps = dims["production_site"]
    layout = dims["production_site_layout"]
    bldgs = layout["buildings"]
    anchors = layout["rollout_anchors"]
    heading = float(ps["site_heading_deg"]["value"])

    # 1. Gigabay at anchor (0, 0) - exact OSM way/1413320503 footprint (#19)
    _add_gigabay_osm_footprint(mb, dims)

    # 2. Mega Bay 1 (Super Heavy booster stacking) - exact OSM way/984432804 footprint (#19)
    _add_megabay_osm_footprint(mb, dims, "megabay1", float(ps["megabay1_height_m"]["value"]))

    # 3. Mega Bay 2 (Starship upper stage stacking) - exact OSM way/1174313744 footprint (#19)
    _add_megabay_osm_footprint(mb, dims, "megabay2", float(ps["megabay2_height_m"]["value"]))

    # 4. Starfactory (exact 26-vertex OSM outer polygon joining Gigabay & Mega Bay 2)
    _add_starfactory_geometry(mb, dims)

    # 5. Rollout yard concrete apron connecting Gigabay, Mega Bay 1, Mega Bay 2, and Remedios Ave
    r = math.radians(heading)
    ux = (math.cos(r), math.sin(r), 0.0)
    uy = (-math.sin(r), math.cos(r), 0.0)
    uz = (0.0, 0.0, 1.0)
    mb.add_oriented_box((-105.0, -55.0, 0.15), ux, uy, uz, 115.0, 60.0, 0.15, "MI_KitConcrete")

    # 6. TX 4 (Boca Chica Blvd) rollout exit road apron along SE edge of Gigabay & Starfactory heading NE to launch site
    hwy_j = anchors["highway4_junction_rel_m"]
    hwy_ne = anchors["highway4_ne_waypoint_rel_m"]
    road_w = float(ps["rollout_road_width_m"]["value"])
    dx = float(hwy_ne[0]) - float(hwy_j[0])
    dy = float(hwy_ne[1]) - float(hwy_j[1])
    road_len = math.hypot(dx, dy)
    r_ux = (dx / road_len, dy / road_len, 0.0)
    r_uy = (-dy / road_len, dx / road_len, 0.0)
    mid_x = 0.5 * (float(hwy_j[0]) + float(hwy_ne[0]))
    mid_y = 0.5 * (float(hwy_j[1]) + float(hwy_ne[1]))
    mb.add_oriented_box((mid_x, mid_y, 0.12), r_ux, r_uy, uz, (road_len + 120.0) * 0.5, road_w * 0.5, 0.12, "MI_KitConcrete")
    g_exit = anchors["gigabay_exit_rel_m"]
    sx = float(hwy_j[0]) - float(g_exit[0])
    sy = float(hwy_j[1]) - float(g_exit[1])
    slen = math.hypot(sx, sy)
    if slen > 1.0:
        s_ux = (sx / slen, sy / slen, 0.0)
        s_uy = (-sy / slen, sx / slen, 0.0)
        mb.add_oriented_box(
            (0.5 * (float(g_exit[0]) + float(hwy_j[0])), 0.5 * (float(g_exit[1]) + float(hwy_j[1])), 0.14),
            s_ux, s_uy, uz, (slen + 18.0) * 0.5, road_w * 0.5, 0.12, "MI_KitConcrete"
        )

    # 7. Sanchez Site (OSM relation/17099726) perimeter, rocket garden displays, mapped support buildings (#19)
    _add_sanchez_and_support(mb, dims)

    # 8. Staged Super Heavy Booster (71 m) & Starship Ship (52 m) on concrete rollout staging stands (sequence step 1)
    pad_r = float(ps["staging_pad_diameter_m"]["value"]) * 0.5
    veh_r = float(dims["shared"]["vehicle_diameter_m"]["value"]) * 0.5
    booster_h = float(ps["staged_booster_height_m"]["value"])
    ship_h = float(ps["staged_ship_height_m"]["value"])

    bx, by, _ = [float(v) for v in anchors["booster_stage_rel_m"]]
    mb.add_tube((bx, by, 0.0), (bx, by, 0.5), pad_r, "MI_KitConcrete", segments=16)
    mb.add_box((bx, by, 2.5), (12.0, 12.0, 4.0), "MI_KitSteel_Dark")
    mb.add_tube((bx, by, 4.5), (bx, by, 4.5 + booster_h), veh_r, "MI_KitDeluge_Steel", segments=16)
    mb.add_tube((bx, by, 4.5 + booster_h - 3.0), (bx, by, 4.5 + booster_h + 1.2), veh_r + 0.15, "MI_KitHeatStain", segments=16)
    for ang_deg in (0.0, 90.0, 180.0, 270.0):
        ar = math.radians(ang_deg + heading)
        fx = bx + math.cos(ar) * (veh_r + 1.4)
        fy = by + math.sin(ar) * (veh_r + 1.4)
        mb.add_box((fx, fy, 4.5 + booster_h - 5.0), (2.2, 1.8, 3.0), "MI_KitSteel_Dark")

    sx_p, sy_p, _ = [float(v) for v in anchors["ship_stage_rel_m"]]
    mb.add_tube((sx_p, sy_p, 0.0), (sx_p, sy_p, 0.5), pad_r, "MI_KitConcrete", segments=16)
    mb.add_box((sx_p, sy_p, 2.25), (11.0, 11.0, 3.5), "MI_KitSteel_Dark")
    cyl_h = ship_h - 14.0
    mb.add_tube((sx_p, sy_p, 4.0), (sx_p, sy_p, 4.0 + cyl_h), veh_r, "MI_KitDeluge_Steel", segments=16)
    mb.add_tube((sx_p, sy_p, 4.0 + cyl_h), (sx_p, sy_p, 4.0 + cyl_h + 6.0), veh_r * 0.78, "MI_KitDeluge_Steel", segments=16)
    mb.add_tube((sx_p, sy_p, 4.0 + cyl_h + 6.0), (sx_p, sy_p, 4.0 + cyl_h + 11.0), veh_r * 0.45, "MI_KitDeluge_Steel", segments=16)
    mb.add_tube((sx_p, sy_p, 4.0 + cyl_h + 11.0), (sx_p, sy_p, 4.0 + ship_h), veh_r * 0.15, "MI_KitHeatStain", segments=12)
    for side in (-1.0, 1.0):
        mb.add_box((sx_p + side * (veh_r + 1.8), sy_p, 4.0 + 7.5), (3.4, 0.7, 11.0), "MI_KitHeatStain")
        mb.add_box((sx_p + side * (veh_r + 1.1), sy_p, 4.0 + cyl_h + 3.5), (2.2, 0.6, 5.5), "MI_KitHeatStain")

    # 9. Rollout yard perimeter floodlight masts (4 masts, 24 m high, white emissive head)
    for mx, my in ((-155.0, -15.0), (-75.0, 55.0), (-165.0, -135.0), (-25.0, 105.0)):
        mb.add_tube((mx, my, 0.0), (mx, my, 24.0), 0.35, "MI_KitSteel_Dark", segments=8)
        mb.add_box((mx, my, 24.2), (2.6, 1.2, 1.0), "MI_KitEmissive_White")

    return mb



def _add_spmt_platform(
    mb: MeshBuilder,
    length: float,
    width: float,
    deck_h: float,
    tire_d: float,
    mod_w: float,
    axle_spacing: float,
) -> None:
    """Build a 4-wide coupled Scheuerle SPMT deck with multi-axle wheel bogies and forward PPU."""
    deck_thick = 0.42
    deck_z_bot = deck_h - deck_thick
    deck_z_mid = deck_h - deck_thick * 0.5

    # 4 longitudinal modular SPMT decks spaced evenly across total width
    gap = max(0.2, (width - 4.0 * mod_w) / 3.0)
    y_offsets = [
        -1.5 * (mod_w + gap),
        -0.5 * (mod_w + gap),
        0.5 * (mod_w + gap),
        1.5 * (mod_w + gap),
    ]
    for yo in y_offsets:
        mb.add_box((0.0, yo, deck_z_mid), (length, mod_w, deck_thick), "MI_KitSteel_Painted")
        mb.add_box((0.0, yo + mod_w * 0.48, deck_z_mid), (length, 0.12, deck_thick * 0.85), "MI_KitSteel_Dark")
        mb.add_box((0.0, yo - mod_w * 0.48, deck_z_mid), (length, 0.12, deck_thick * 0.85), "MI_KitSteel_Dark")

    # Lateral heavy coupling cross-beams tying the 4 SPMT modules together
    n_cross = max(4, int(round(length / 3.2)))
    for i in range(n_cross):
        t = -0.45 + 0.90 * (i / max(1, n_cross - 1))
        mb.add_box((t * length, 0.0, deck_z_bot + 0.16), (0.38, width - 0.2, 0.32), "MI_KitSteel_Dark")

    # Pendulum-axle dual-wheel bogies along length under each of the 4 decks
    n_axles = max(4, int(round((length - 1.4) / axle_spacing)))
    tire_r = tire_d * 0.5
    tire_w = 0.52
    for i in range(n_axles):
        ax_x = -0.5 * (n_axles - 1) * axle_spacing + i * axle_spacing
        for yo in y_offsets:
            mb.add_box((ax_x, yo - 0.58, tire_r), (tire_d * 0.92, tire_w, tire_d), "MI_KitHeatStain")
            mb.add_box((ax_x, yo + 0.58, tire_r), (tire_d * 0.92, tire_w, tire_d), "MI_KitHeatStain")
            mb.add_box((ax_x, yo, (tire_r + deck_z_bot) * 0.5), (0.26, 1.30, max(0.25, deck_z_bot - tire_r + 0.2)), "MI_KitSteel_Dark")

    # Forward Power Pack Unit (PPU) diesel-hydraulic generator module on +X nose (within deck footprint)
    ppu_len = 2.1
    ppu_w = 2.2
    ppu_h = 1.45
    ppu_x = length * 0.5 - ppu_len * 0.5 - 0.15
    mb.add_box((ppu_x, 0.0, deck_h + ppu_h * 0.5), (ppu_len, ppu_w, ppu_h), "MI_KitDeluge_Steel")
    mb.add_tube((ppu_x - 0.4, 0.65, deck_h + ppu_h), (ppu_x - 0.4, 0.65, deck_h + ppu_h + 0.85), 0.10, "MI_KitHeatStain", segments=8)
    # Forward white headlights and corner red/amber safety beacons
    mb.add_box((length * 0.5 - 0.05, -width * 0.42, deck_z_mid), (0.12, 0.42, 0.24), "MI_KitEmissive_White")
    mb.add_box((length * 0.5 - 0.05,  width * 0.42, deck_z_mid), (0.12, 0.42, 0.24), "MI_KitEmissive_White")
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            mb.add_box((sx * (length * 0.5 - 0.22), sy * (width * 0.5 - 0.22), deck_h + 0.22), (0.22, 0.22, 0.44), "MI_KitEmissive_Red")


def build_spmt_booster(dims: dict) -> MeshBuilder:
    """Booster rollout transporter: 4-wide Scheuerle SPMT array + Booster Transport Stand (BTS)."""
    rt = dims["rollout_transport"]
    length = val(rt["booster_spmt_length_m"])
    width = val(rt["booster_spmt_width_m"])
    deck_h = val(rt["spmt_deck_height_m"])
    tire_d = val(rt["spmt_tire_diameter_m"])
    mod_w = val(rt["spmt_module_width_m"])
    axle_sp = val(rt["spmt_axle_spacing_m"])

    bts_w = val(rt["bts_base_width_m"])
    bts_h = val(rt["bts_height_m"])
    ring_od = val(rt["bts_ring_outer_diameter_m"])
    ring_id = val(rt["bts_ring_inner_diameter_m"])

    mb = MeshBuilder()
    _add_spmt_platform(mb, length, width, deck_h, tire_d, mod_w, axle_sp)

    top_z = deck_h + bts_h
    ring_h = 0.75
    ring_z0 = top_z - ring_h
    base_r = bts_w * 0.48
    ring_r_mid = 0.25 * (ring_od + ring_id)

    n_sides = 8
    base_pts = [
        (base_r * math.cos(2.0 * math.pi * i / n_sides + math.pi / 8.0),
         base_r * math.sin(2.0 * math.pi * i / n_sides + math.pi / 8.0),
         deck_h + 0.30)
        for i in range(n_sides)
    ]
    top_pts = [
        (ring_r_mid * math.cos(2.0 * math.pi * i / n_sides + math.pi / 8.0),
         ring_r_mid * math.sin(2.0 * math.pi * i / n_sides + math.pi / 8.0),
         ring_z0 + 0.15)
        for i in range(n_sides)
    ]
    for i in range(n_sides):
        j = (i + 1) % n_sides
        mb.add_beam(base_pts[i], base_pts[j], 0.55, 0.55, "MI_KitSteel_Dark")
        mb.add_beam(base_pts[i], top_pts[i], 0.52, 0.52, "MI_KitSteel_Painted")
        mid_b = (0.5 * (base_pts[i][0] + base_pts[j][0]), 0.5 * (base_pts[i][1] + base_pts[j][1]), deck_h + 0.30)
        mb.add_beam(mid_b, top_pts[i], 0.28, 0.28, "MI_KitSteel_Dark")
        mb.add_beam(mid_b, top_pts[j], 0.28, 0.28, "MI_KitSteel_Dark")

    mb.add_ring((0.0, 0.0, ring_z0), ring_id * 0.5, ring_od * 0.5, ring_h, "MI_KitSteel_Painted", segments=32)

    for i in range(20):
        ang = 2.0 * math.pi * i / 20.0
        lx = (ring_od * 0.5 - 0.18) * math.cos(ang)
        ly = (ring_od * 0.5 - 0.18) * math.sin(ang)
        mb.add_box((lx, ly, top_z - 0.22), (0.34, 0.22, 0.44), "MI_KitDeluge_Steel", yaw_deg=math.degrees(ang))

    mb.add_box((0.0, -base_r - 0.15, deck_h + 1.2), (1.8, 0.65, 1.4), "MI_KitCryo_LOX")
    return mb


def build_spmt_ship(dims: dict) -> MeshBuilder:
    """Ship rollout transporter: 4-wide Scheuerle SPMT array + Ship Transport Stand (STS)."""
    rt = dims["rollout_transport"]
    length = val(rt["ship_spmt_length_m"])
    width = val(rt["ship_spmt_width_m"])
    deck_h = val(rt["spmt_deck_height_m"])
    tire_d = val(rt["spmt_tire_diameter_m"])
    mod_w = val(rt["spmt_module_width_m"])
    axle_sp = val(rt["spmt_axle_spacing_m"])

    sts_w = val(rt["sts_base_width_m"])
    sts_h = val(rt["sts_height_m"])
    ring_od = val(rt["sts_ring_outer_diameter_m"])
    ring_id = val(rt["sts_ring_inner_diameter_m"])

    mb = MeshBuilder()
    _add_spmt_platform(mb, length, width, deck_h, tire_d, mod_w, axle_sp)

    top_z = deck_h + sts_h
    ring_h = 0.65
    ring_z0 = top_z - ring_h
    half_b = sts_w * 0.46
    ring_r_mid = 0.25 * (ring_od + ring_id)

    corners = [
        (-half_b, -half_b, deck_h + 0.28),
        ( half_b, -half_b, deck_h + 0.28),
        ( half_b,  half_b, deck_h + 0.28),
        (-half_b,  half_b, deck_h + 0.28),
    ]
    for i in range(4):
        j = (i + 1) % 4
        mb.add_beam(corners[i], corners[j], 0.48, 0.48, "MI_KitSteel_Dark")
        mb.add_box((corners[i][0], corners[i][1], deck_h + 0.42), (0.95, 0.95, 0.84), "MI_KitDeluge_Steel")
        for k in (2 * i, (2 * i + 1) % 8):
            ang = 2.0 * math.pi * k / 8.0 + math.pi / 8.0
            tp = (ring_r_mid * math.cos(ang), ring_r_mid * math.sin(ang), ring_z0 + 0.12)
            mb.add_tube(corners[i], tp, 0.20, "MI_KitSteel_Painted", segments=8)

    mid_z = deck_h + sts_h * 0.48
    for i in range(8):
        a0 = 2.0 * math.pi * i / 8.0 + math.pi / 8.0
        a1 = 2.0 * math.pi * ((i + 1) % 8) / 8.0 + math.pi / 8.0
        r_mid = 0.5 * (half_b * 1.2 + ring_r_mid)
        mb.add_tube((r_mid * math.cos(a0), r_mid * math.sin(a0), mid_z),
                    (r_mid * math.cos(a1), r_mid * math.sin(a1), mid_z), 0.14, "MI_KitSteel_Dark", segments=8)

    mb.add_ring((0.0, 0.0, ring_z0), ring_id * 0.5, ring_od * 0.5, ring_h, "MI_KitSteel_Painted", segments=32)

    for i in range(6):
        ang = 2.0 * math.pi * i / 6.0
        lx = (ring_od * 0.5 - 0.16) * math.cos(ang)
        ly = (ring_od * 0.5 - 0.16) * math.sin(ang)
        mb.add_box((lx, ly, top_z - 0.20), (0.32, 0.22, 0.40), "MI_KitDeluge_Steel", yaw_deg=math.degrees(ang))
    return mb


def _add_road_polyline(mb: MeshBuilder, pts: list, road_w: float, add_stripes: bool = True) -> None:
    """Emit a continuous paved roadbed + asphalt carriageway + center stripe along a 2D/3D polyline."""
    asphalt_w = road_w * 0.76
    for i in range(len(pts) - 1):
        p0, p1 = pts[i], pts[i + 1]
        dx = p1[0] - p0[0]
        dy = p1[1] - p0[1]
        seg_len = math.hypot(dx, dy)
        if seg_len < 0.25:
            continue
        yaw = math.degrees(math.atan2(dy, dx))
        cx = 0.5 * (p0[0] + p1[0])
        cy = 0.5 * (p0[1] + p1[1])
        eff_len = seg_len + 1.2
        mb.add_box((cx, cy, 0.06), (eff_len, road_w, 0.12), "MI_KitConcrete", yaw_deg=yaw)
        mb.add_box((cx, cy, 0.15), (eff_len, asphalt_w, 0.06), "MI_KitSteel_Dark", yaw_deg=yaw)
        if add_stripes and seg_len >= 6.0:
            mb.add_box((cx, cy, 0.195), (seg_len * 0.85, 0.28, 0.03), "MI_KitEmissive_White", yaw_deg=yaw)


def build_rollout_corridor_starbase(dims: dict) -> MeshBuilder:
    """Starbase OSM TX 4 / Boca Chica Blvd & Launch Site rollout corridor from Production Site to Pad A & Pad B."""
    rt = dims["rollout_transport"]
    lay = dims["rollout_corridor_layout"]
    road_w = val(rt["corridor_road_width_m"])

    mb = MeshBuilder()
    _add_road_polyline(mb, [lay["booster_start_m"], lay["gigabay_exit_m"], lay["tx4_waypoints_m"][0]], road_w, add_stripes=False)
    _add_road_polyline(mb, [lay["ship_start_m"], lay["gigabay_exit_m"]], road_w, add_stripes=False)
    _add_road_polyline(mb, lay["tx4_waypoints_m"], road_w, add_stripes=True)
    _add_road_polyline(mb, lay["launch_site_entry_waypoints_m"], road_w, add_stripes=True)
    _add_road_polyline(mb, lay["pad_b_approach_waypoints_m"], road_w, add_stripes=False)
    _add_road_polyline(mb, lay["pad_a_approach_waypoints_m"], road_w, add_stripes=False)

    for lz in (lay["pad_b_lift_zone_m"], lay["pad_a_lift_zone_m"]):
        mb.add_box((lz[0], lz[1], 0.10), (18.0, 18.0, 0.20), "MI_KitConcrete")
        mb.add_ring((lz[0], lz[1], 0.20), 5.0, 5.6, 0.04, "MI_KitEmissive_White", segments=24)

    gate = lay["launch_site_entry_waypoints_m"][0]
    for off_x, off_y in ((-7.5, -4.5), (7.5, 4.5)):
        mb.add_box((gate[0] + off_x, gate[1] + off_y, 1.5), (0.55, 0.55, 3.0), "MI_KitSteel_Dark")
        mb.add_box((gate[0] + off_x, gate[1] + off_y, 3.2), (0.65, 0.65, 0.45), "MI_KitEmissive_Red")

    return mb



# ---------------------------------------------------------------------------
# Issue #21: Florida pads (KSC LC-39A, CCSFS SLC-37, KSC LC-39B NASA SLS)
# ---------------------------------------------------------------------------

def _merge_mesh(dst: MeshBuilder, src: MeshBuilder, dx: float = 0.0, dy: float = 0.0, dz: float = 0.0) -> None:
    """Copy primitives from src into dst with a (dx, dy, dz) translation."""
    for prim in src.primitives():
        dslot = dst.slot(prim.material)
        base = len(dslot.positions)
        for px, py, pz in prim.positions:
            dslot.positions.append((px + dx, py + dy, pz + dz))
        dslot.normals.extend(prim.normals)
        dslot.indices.extend(i + base for i in prim.indices)


def _build_florida_tower_from_t2(dims: dict, variant_key: str, construction: bool = False) -> MeshBuilder:
    """Assemble a 144.5 m Florida Starship Integration Tower starting from the Starbase Tower 2 kit."""
    mb = MeshBuilder()
    v = dims["variants"][variant_key]
    target_h = float(v["tower_height_m"]["value"])  # 144.5 m from live OSM
    n_sec = int(val(dims["shared"]["truss_section_count"]))  # 9
    sec_h = target_h / n_sec
    truss = build_truss_section(dims)
    for i in range(n_sec):
        _merge_mesh(mb, truss, 0.0, 0.0, i * sec_h)
    _merge_mesh(mb, build_tower_crown(dims), 0.0, 0.0, target_h)
    _merge_mesh(mb, build_carriage_rails(dims), 0.0, 0.0, 0.0)
    _merge_mesh(mb, build_elevator_shaft(dims), 0.0, 0.0, 0.0)
    _merge_mesh(mb, build_elevator_car(dims), 0.0, 0.0, 24.0)
    carr_z = float(val(dims["shared"]["carriage_rest_altitude_m"]))
    _merge_mesh(mb, build_carriage(dims), 0.0, 0.0, carr_z)
    _merge_mesh(mb, build_chopstick(dims, "starbase_t2_asbuilt", "L"), 6.4, -5.75, carr_z)
    _merge_mesh(mb, build_chopstick(dims, "starbase_t2_asbuilt", "R"), 6.4, 5.75, carr_z)
    if not construction:
        _merge_mesh(mb, build_ship_qd(dims, "starbase_t2_asbuilt"), 6.0, 0.0, 92.0)
    else:
        # Construction-state tower crane boom atop crown (dated Dec 18, 2026)
        mb.add_beam((0.0, 0.0, target_h + 2.0), (0.0, 0.0, target_h + 16.0), 1.4, 1.4, "safety_orange")
        mb.add_beam((0.0, 0.0, target_h + 15.0), (22.0, 0.0, target_h + 15.0), 1.1, 1.1, "safety_orange")
        mb.add_beam((0.0, 0.0, target_h + 15.0), (-9.0, 0.0, target_h + 15.0), 1.1, 1.1, "safety_orange")
    return mb


def build_tower_lc39a(dims: dict) -> MeshBuilder:
    """KSC LC-39A Starship Integration Tower 1 (144.5 m OSM, parameterised Starbase Tower 2 kit)."""
    return build_parameterised_tower(dims, "lc39a_t1", lod=0)


def build_tower_slc37a(dims: dict) -> MeshBuilder:
    """Cape Canaveral SLC-37A Starship Launch Tower (144.5 m OSM, construction state Dec 18, 2026)."""
    return build_parameterised_tower(dims, "slc37a_t1", lod=0)


def build_pad_lc39a_starship(dims: dict) -> MeshBuilder:
    """SM_Pad_LC39A_Starship: LC-39A Starship pad (Pad B OLM + OSM flame trench) and OSM surrounding structures."""
    mb = MeshBuilder()
    fl = dims["florida_pads21"]["lc39a"]
    # 1. Pad B-equivalent Starship OLM & split water-cooled deflector at origin (0, 0)
    _merge_mesh(mb, build_olm_pad_b(dims), 0.0, 0.0, 0.0)
    # 2. OSM flame trench (way/1445875982, 70.9x84.0 m) & retaining walls
    ft_x, ft_y = fl["flame_trench"]["rel_en_m"]
    mb.add_box((ft_x, ft_y, -0.35), (70.9, 84.0, 0.7), "MI_KitConcrete")
    mb.add_box((ft_x - 16.0, ft_y, 3.0), (2.2, 68.0, 6.0), "MI_KitConcrete")
    mb.add_box((ft_x + 16.0, ft_y, 3.0), (2.2, 68.0, 6.0), "MI_KitConcrete")
    # 3. OSM Starship horizontal propellant tank cluster (ways 1496277651-1496277653, 1535462057-1535462060)
    tf_x, tf_y = fl["tank_farm"]["rel_en_m"]
    for i in range(6):
        tx = tf_x - 12.0 + i * 5.2
        ty = tf_y + (i - 2.5) * 4.2
        _add_horizontal_cryo_tank(mb, tx, ty, 3.2, 22.0, 4.4, 38.0, "MI_KitCryo_LOX")
    mb.add_box((tf_x - 12.0, tf_y - 16.0, 3.5), (36.8, 27.5, 7.0), "MI_KitConcrete")
    # CH4 & LOX spheres from OSM (ways 153125073, 1242558083, 153125071)
    for key in ("ch4_sphere", "lox_sphere_ne", "lox_sphere_nw"):
        sp = fl["tank_farm"][key]
        sx, sy = sp["rel_en_m"]
        dia = float(sp["diameter_m"])
        mb.add_capsule((sx, sy, 2.0), (sx, sy, 2.0 + dia), dia * 0.5, "MI_KitCryo_LOX", segments=12)
        mb.add_box((sx, sy, 1.0), (dia * 0.65, dia * 0.65, 2.0), "MI_KitConcrete")
    # 4. Falcon 9/Heavy Pad 39A (way/568771622), FSS (way/569088673, 100 m), Hardstand (way/1059594148), HIF (way/475501780)
    hs_x, hs_y = fl["hardstand"]["rel_en_m"]
    mb.add_box((hs_x, hs_y, 3.5), (180.0, 260.0, 7.0), "MI_KitConcrete")
    fp_x, fp_y = fl["falcon_pad"]["rel_en_m"]
    mb.add_box((fp_x, fp_y, 9.0), (35.6, 21.6, 4.0), "steel_dark")
    # Strongback / Transporter-Erector silhouette on Falcon pad
    mb.add_beam((fp_x - 6.0, fp_y, 11.0), (fp_x - 6.0, fp_y, 68.0), 3.6, 3.6, "steel_mid")
    fss_x, fss_y = fl["falcon_fss"]["rel_en_m"]
    mb.add_box((fss_x, fss_y, 50.0), (13.3, 22.0, 100.0), "steel_dark")
    hif_x, hif_y = fl["hif"]["rel_en_m"]
    mb.add_box((hif_x, hif_y, 11.0), (48.0, 94.3, 22.0), "clad_white")
    # 5. Starship/Super Heavy Landing Zone (way/1293327549, 86.0x85.5 m)
    lz_x, lz_y = fl["landing_zone"]["rel_en_m"]
    mb.add_box((lz_x, lz_y, 0.25), (86.0, 85.5, 0.5), "MI_KitConcrete")
    mb.add_ring((lz_x, lz_y, 0.55), 34.0, 36.5, 0.12, "safety_orange", segments=24)
    return mb


def build_pad_slc37_starship(dims: dict) -> MeshBuilder:
    """SM_Pad_SLC37_Starship: CCSFS SLC-37A OSM flame trench (way/1533416750) & construction-state mount (Dec 2026)."""
    mb = MeshBuilder()
    fl = dims["florida_pads21"]["slc37"]
    ft_x, ft_y = fl["slc37a_flame_trench"]["rel_en_m"]
    # Excavated flame trench & concrete apron from OSM way/1533416750 (70.9x84.1 m)
    mb.add_box((ft_x, ft_y, -0.35), (70.9, 84.1, 0.7), "MI_KitConcrete")
    mb.add_box((ft_x - 16.0, ft_y, 3.0), (2.2, 69.9, 6.0), "MI_KitConcrete")
    mb.add_box((ft_x + 16.0, ft_y, 3.0), (2.2, 69.9, 6.0), "MI_KitConcrete")
    # Construction-state pier stubs & safety barriers
    for px in (-10.0, 10.0):
        for py in (-12.0, 12.0):
            mb.add_box((ft_x + px, ft_y + py, 4.5), (4.5, 4.5, 9.0), "MI_KitConcrete")
    mb.add_box((ft_x, ft_y - 36.0, 1.2), (42.0, 1.5, 2.4), "safety_orange")
    mb.add_box((ft_x, ft_y + 36.0, 1.2), (42.0, 1.5, 2.4), "safety_orange")
    return mb


def build_pad_lc39b_sls(dims: dict) -> MeshBuilder:
    """SM_Pad_LC39B_SLS: KSC LC-39B NASA SLS pad from OSM (hardstand, flame diverter, 3x 183 m lightning towers, SSWS, NO Starship tower)."""
    mb = MeshBuilder()
    fl = dims["florida_pads21"]["lc39b"]
    # 1. LC-39B Hardstand / pad hill (way/1074042259, 247.8x552.1 m)
    hs_x, hs_y = fl["hardstand"]["rel_en_m"]
    mb.add_box((hs_x, hs_y, 4.0), (190.0, 260.0, 8.0), "MI_KitConcrete")
    # Central SLS pad deck apron & flame trench channel
    mb.add_box((0.0, 0.0, 8.5), (68.0, 84.0, 1.0), "MI_KitConcrete")
    fd_x, fd_y = fl["flame_diverter"]["rel_en_m"]
    mb.add_box((fd_x, fd_y, 6.5), (18.3, 28.0, 5.0), "steel_dark")
    # 2. Three 183 m NASA lightning protection towers (OSM nodes 3281217398, 3281217399, 3281217400)
    for lt in fl["lightning_towers"]:
        lx, ly = lt["rel_en_m"]
        lh = float(lt["height_m"])  # 183.0 m
        # Tapered concrete/steel lightning mast with fiberglass tip
        mb.add_tube((lx, ly, 0.0), (lx, ly, 146.4), 2.3, "clad_white", segments=8)
        mb.add_tube((lx, ly, 146.4), (lx, ly, lh), 0.9, "safety_orange", segments=6)
        mb.add_box((lx, ly, 2.0), (8.0, 8.0, 4.0), "MI_KitConcrete")
    # 3. SSWS elevated water tower (OSM node 8651215902, 88 m)
    wx, wy = fl["ssws_water_tower"]["rel_en_m"]
    mb.add_tube((wx, wy, 0.0), (wx, wy, 80.5), 1.6, "clad_white", segments=8)
    mb.add_capsule((wx, wy, 78.0), (wx, wy, 88.0), 6.5, "clad_white", segments=10)
    return mb


# ---------------------------------------------------------------------------
# Issue #22: Illinois fictional 10-pad array (five pairs, per-pair tank farms)
# Fictional - inspired by SpaceX's Louisiana concept. All coordinates are schematic
# metres (kit X east, kit Y south) from the illinois site origin, provenance
# fictional_concept_inspired_by_louisiana_renders.
# ---------------------------------------------------------------------------

def _merge_mesh_yaw(dst: MeshBuilder, src: MeshBuilder, dx: float, dy: float, dz: float, yaw_deg: float) -> None:
    """Copy src into dst rotated by yaw about +Z, then translated."""
    a = math.radians(yaw_deg)
    c, sn = math.cos(a), math.sin(a)
    for prim in src.primitives():
        dslot = dst.slot(prim.material)
        base = len(dslot.positions)
        for px, py, pz in prim.positions:
            dslot.positions.append((px * c - py * sn + dx, px * sn + py * c + dy, pz + dz))
        for nx, ny, nz in prim.normals:
            dslot.normals.append((nx * c - ny * sn, nx * sn + ny * c, nz))
        dslot.indices.extend(i + base for i in prim.indices)


def _add_illinois_pair(mb: MeshBuilder, lay: dict, pair: dict, tower: MeshBuilder, olm: MeshBuilder) -> None:
    tf = pair["tankFarm"]
    px = float(tf["x"])
    tz = float(tf["z"])
    tdx, tdz = lay["towerOffsetFromPadM"]
    aw, ah = lay["padApronSizeM"]
    pads = {p["id"]: p for p in lay["pads"]}
    road_z = float(lay["roads"]["mainCauseway"]["from"][1])
    z_b = float(pads[pair["pads"][1]]["position"]["z"])
    # Per-pair north-south service road: tank farm -> causeway -> pad A -> pad B
    _add_road_polyline(mb, [(px, tz + 30.0, 0.0), (px, z_b + 60.0, 0.0)], float(lay["roads"]["pairSpurs"]["widthM"]), add_stripes=False)
    # Dedicated propellant tank farm shared by the pair
    tw, th = tf["sizeM"]
    mb.add_box((px, tz, 0.1), (tw, th, 0.2), "MI_KitConcrete")
    mb.add_box((px, tz - th * 0.5, 0.9), (tw, 0.6, 1.8), "MI_KitSteel_Dark")
    mb.add_box((px, tz + th * 0.5, 0.9), (tw, 0.6, 1.8), "MI_KitSteel_Dark")
    for k in range(int(tf["verticalTanks"])):
        _add_vertical_cryo_tank(mb, px - 33.0 + k * 22.0, tz - 12.0, 9.0, 32.0, segments=12)
    for k in range(int(tf["horizontalTanks"])):
        _add_horizontal_cryo_tank(mb, px - 18.0 + k * 36.0, tz + 17.0, 26.0, 4.0, 0.0, 1.2, "MI_KitCryo_LOX", segments=10)
    # Pipe rack from the tank farm toward the pads
    mb.add_beam((px + 14.0, tz + th * 0.5, 3.0), (px + 14.0, road_z, 3.0), 1.2, 1.2, "MI_KitSteel_Painted")
    for pad_id in pair["pads"]:
        p = pads[pad_id]["position"]
        x, z = float(p["x"]), float(p["z"])
        mb.add_box((x, z, 0.15), (aw, ah, 0.3), "MI_KitConcrete")
        _merge_mesh(mb, olm, x, z, 0.3)
        # Starbase Tower 2 kit, yawed so the chopsticks face south toward the pad
        _merge_mesh_yaw(mb, tower, x + float(tdx), z + float(tdz), 0.0, 90.0)


def _illinois_layout(dims: dict) -> dict:
    lay = dict(dims["illinois_pads22"])
    return lay


def build_illinois_pad_pair(dims: dict) -> MeshBuilder:
    """SM_Illinois_PadPair: pair 1 (P1A/P1B + shared tank farm TF1 + towers), recentred on the pair axis."""
    lay = _illinois_layout(dims)
    mb = MeshBuilder()
    pair = lay["pairs"][0]
    _add_illinois_pair(mb, lay, pair, _build_florida_tower_from_t2(dims, "lc39a_t1"), build_olm_pad_b(dims))
    out = MeshBuilder()
    _merge_mesh(out, mb, -float(pair["tankFarm"]["x"]), 0.0, 0.0)
    return out


def build_illinois_pad_array(dims: dict) -> MeshBuilder:
    """SM_Illinois_PadArray: all five pairs (10 pads, 10 towers, 5 tank farms) and the service causeways."""
    lay = _illinois_layout(dims)
    mb = MeshBuilder()
    tower = _build_florida_tower_from_t2(dims, "lc39a_t1")
    olm = build_olm_pad_b(dims)
    roads = lay["roads"]
    for key in ("mainCauseway", "westAccess"):
        r = roads[key]
        _add_road_polyline(mb, [tuple(r["from"]) + (0.0,), tuple(r["to"]) + (0.0,)], float(r["widthM"]))
    for pair in lay["pairs"]:
        _add_illinois_pair(mb, lay, pair, tower, olm)
    return mb




def _poly_principal_axis(poly_xy: list[list[float]]) -> tuple[float, float, float, float, float]:
    """Return (ux, uy, half_len_major, half_len_minor, yaw_deg) of a 2D polygon's principal axis."""
    n = len(poly_xy)
    cx = sum(p[0] for p in poly_xy) / max(n, 1)
    cy = sum(p[1] for p in poly_xy) / max(n, 1)
    # Covariance matrix of centered vertices
    sxx = sum((p[0] - cx) ** 2 for p in poly_xy)
    syy = sum((p[1] - cy) ** 2 for p in poly_xy)
    sxy = sum((p[0] - cx) * (p[1] - cy) for p in poly_xy)
    ang = 0.5 * math.atan2(2.0 * sxy, sxx - syy)
    ux, uy = math.cos(ang), math.sin(ang)
    vx, vy = -uy, ux
    projs_u = [(p[0] - cx) * ux + (p[1] - cy) * uy for p in poly_xy]
    projs_v = [(p[0] - cx) * vx + (p[1] - cy) * vy for p in poly_xy]
    h_u = 0.5 * (max(projs_u) - min(projs_u))
    h_v = 0.5 * (max(projs_v) - min(projs_v))
    return ux, uy, max(h_u, 10.0), max(h_v, 10.0), math.degrees(ang)


def _add_pad_wear_overlays(
    mb: MeshBuilder,
    wear: float,
    apron_h: float,
    ux: float,
    uy: float,
    yaw_deg: float,
    style_key: str,
) -> None:
    """Apply wear-driven exhaust scorch (MI_KitHeatStain) and oxidized steel weathering (MI_KitSteel_Weathered).

    At wear == 0.0: zero scorch added; minimal baseline weathered steel on deflector ribs only.
    As wear increases toward 1.0: core exhaust char disc, bidirectional trench soot plumes,
    radial blast streaks, vertical pier soot panels, and oxidized steel wear plates grow monotonically.
    """
    w = max(0.0, min(1.0, float(wear)))
    vx, vy = -uy, ux
    z_scorch = apron_h + 0.06

    # Weathered steel baseline + wear-scaled oxidized plates/collars
    n_rust_plates = 2 + int(round(8 * w))
    for i in range(n_rust_plates):
        frac = (i + 0.5) / max(n_rust_plates, 1) - 0.5
        s_off = frac * (16.0 + 18.0 * w)
        for side in (-1.0, 1.0):
            lat = side * (9.5 + 2.2 * (i % 2))
            px = ux * s_off + vx * lat
            py = uy * s_off + vy * lat
            mb.add_box(
                (px, py, apron_h + 0.14),
                (3.2 + 1.8 * w, 1.6 + 0.6 * w, 0.16),
                "MI_KitSteel_Weathered",
                yaw_deg=yaw_deg,
            )

    if w <= 1e-4:
        return

    # 1. Core circular/octagonal exhaust impingement scorch pad directly under the mount
    core_r = 7.0 + 11.0 * w
    core_pts = [
        (core_r * math.cos(2.0 * math.pi * k / 12), core_r * math.sin(2.0 * math.pi * k / 12))
        for k in range(12)
    ]
    mb.add_polygon_prism(core_pts, apron_h + 0.01, z_scorch, "MI_KitHeatStain", "MI_KitHeatStain")

    # 2. Directional flame-trench exhaust plume soot lobes along +-u
    plume_len = 12.0 + 24.0 * w
    plume_w = 7.5 + 8.5 * w
    for sgn in (-1.0, 1.0):
        cx = ux * sgn * (0.5 * plume_len + 3.0)
        cy = uy * sgn * (0.5 * plume_len + 3.0)
        mb.add_box((cx, cy, apron_h + 0.045), (plume_len, plume_w, 0.07), "MI_KitHeatStain", yaw_deg=yaw_deg)

    # 3. Radial blast-scorch streaks & secondary char patches scaling with wear
    n_streaks = 4 + int(round(12 * w))
    for k in range(n_streaks):
        ang = math.radians(yaw_deg) + (2.0 * math.pi * k / n_streaks)
        slen = 5.0 + 12.0 * w
        dist = core_r * 0.72 + slen * 0.45
        sx = math.cos(ang) * dist
        sy = math.sin(ang) * dist
        mb.add_box(
            (sx, sy, apron_h + 0.035),
            (slen, 1.4 + 1.4 * w, 0.05),
            "MI_KitHeatStain",
            yaw_deg=math.degrees(ang),
        )

    # 4. Vertical soot staining on inner blast walls / mount piers when wear >= 0.20
    if w >= 0.20:
        soot_h = 2.0 + 5.5 * w
        for side in (-1.0, 1.0):
            wx = vx * side * 11.4
            wy = vy * side * 11.4
            mb.add_box(
                (wx, wy, apron_h + 0.5 * soot_h),
                (14.0 + 16.0 * w, 0.18, soot_h),
                "MI_KitHeatStain",
                yaw_deg=yaw_deg,
            )


def build_pad_style(dims: dict, style_key: str, wear: float | None = None) -> MeshBuilder:
    """Build a complete data-driven Issue #23 launch pad style assembly.

    Includes all 8 variant checklist features:
    1. apron (OSM-exact polygon for real sites; schematic for fictional)
    2. mount (style-appropriate OLM, construction plinth, or NASA SLS ML-1 pedestal)
    3. trench_deflector (concrete flame trench + steel/weathered deflector)
    4. deluge_plate_and_outlets (perforated steel deluge plate, manifold ring, supply mains & nozzles)
    5. runoff_pond (concrete retention basin, culvert, MI_KitWater_Pond surface)
    6. gse_bunkers (concrete bunkers with painted-steel blast doors & weathered louvers)
    7. tank_farm (cryo LOX/CH4 tanks or NASA spheres, deluge water tanks, blast wall, pipe rack)
    8. berms (sloped earthen/concrete perimeter blast & flood berms)
    Plus wear-driven scorch (MI_KitHeatStain) and oxidized steel weathering (MI_KitSteel_Weathered).
    """
    ps = dims["pad_styles23"]
    spec = ps["styles"][style_key]
    w = float(spec["default_wear"]["value"]) if wear is None else max(0.0, min(1.0, float(wear)))
    poly = [(float(p[0]), float(p[1])) for p in spec["apron_polygon_xy_m"]]
    apron_h = float(spec["apron_thickness_m"]["value"])
    n_outlets = int(spec["deluge_outlet_count"]["value"])
    pond_w = float(spec["runoff_pond_size_m"]["value"])
    berm_h = float(spec["berm_height_m"]["value"])

    mb = MeshBuilder()

    # 1. APRON: exact OSM polygon (or schematic polygon for fictional) extruded in MI_KitConcrete
    mb.add_polygon_prism(poly, 0.0, apron_h, "MI_KitConcrete", "MI_KitConcrete")

    # Compute principal orientation and radial extent for surrounding pad features
    ux, uy, h_u, h_v, yaw_deg = _poly_principal_axis(spec["apron_polygon_xy_m"])
    vx, vy = -uy, ux
    # Keep surrounding features outside the apron bounding box
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    cx_poly = 0.5 * (min(xs) + max(xs))
    cy_poly = 0.5 * (min(ys) + max(ys))
    # Cap placement radius for massive LC-39B hardstand so features stay cleanly framed
    r_u = min(h_u, 52.0)
    r_v = min(h_v, 44.0)

    # 2. MOUNT: style-specific launch mount
    def _merge_olm_with_wear(olm_mb: MeshBuilder) -> None:
        if w <= 1e-4:
            # Clean pad at wear=0.0: replace baked-in OLM heat stain with clean dark steel
            for prim in olm_mb.primitives():
                mat_out = "MI_KitSteel_Dark" if prim.material == "MI_KitHeatStain" else prim.material
                dst_slot = mb.slot(mat_out)
                base = len(dst_slot.positions)
                dst_slot.positions.extend((x, y, z + apron_h) for x, y, z in prim.positions)
                dst_slot.normals.extend(prim.normals)
                dst_slot.indices.extend(base + i for i in prim.indices)
        else:
            _merge_mesh(mb, olm_mb, 0.0, 0.0, apron_h)

    if style_key in ("starbase_pad_b", "florida_starship", "fictional"):
        _merge_olm_with_wear(build_olm_pad_b(dims))
    elif style_key == "starbase_pad_a_upgrade":
        _merge_olm_with_wear(build_olm_pad_a(dims))
    elif style_key == "slc37_construction":
        # Excavated foundation plinth, 4 poured concrete starter piers, weathered rebar cages, painted steel formwork & gantry
        mb.add_tube((0.0, 0.0, apron_h), (0.0, 0.0, apron_h + 2.2), 11.0, "MI_KitConcrete", segments=16)
        for k in range(4):
            ang = math.radians(yaw_deg + 45.0 + 90.0 * k)
            px, py = 8.2 * math.cos(ang), 8.2 * math.sin(ang)
            mb.add_box((px, py, apron_h + 4.0), (3.4, 3.4, 8.0), "MI_KitConcrete", yaw_deg=yaw_deg)
            mb.add_box((px, py, apron_h + 8.9), (3.0, 3.0, 1.8), "MI_KitSteel_Weathered", yaw_deg=yaw_deg)
            mb.add_box((px, py, apron_h + 4.0), (3.8, 0.35, 7.2), "MI_KitSteel_Painted", yaw_deg=yaw_deg)
        # Temporary painted-steel erection gantry & crane boom over construction mount
        mb.add_box((vx * 13.0, vy * 13.0, apron_h + 8.0), (2.2, 2.2, 16.0), "MI_KitSteel_Painted", yaw_deg=yaw_deg)
        mb.add_beam(
            (vx * 13.0, vy * 13.0, apron_h + 15.5),
            (-vx * 8.0, -vy * 8.0, apron_h + 22.0),
            1.1,
            1.1,
            "MI_KitSteel_Painted",
        )
    elif style_key == "lc39b_sls":
        # NASA SLS Mobile Launcher 1 (ML-1) concrete pedestals + steel blast deck (NO Starship tower; HYPOTHETICAL)
        for sx in (-9.0, 0.0, 9.0):
            for sy in (-10.5, 10.5):
                px = ux * sx + vx * sy
                py = uy * sx + vy * sy
                mb.add_box((px, py, apron_h + 3.2), (3.8, 3.8, 6.4), "MI_KitConcrete", yaw_deg=yaw_deg)
        # Blast deck & painted-steel ML-1 support frame
        mb.add_box((0.0, 0.0, apron_h + 6.9), (24.0, 25.0, 1.2), "MI_KitSteel_Painted", yaw_deg=yaw_deg)
        mb.add_box((0.0, 0.0, apron_h + 7.7), (16.0, 16.0, 0.5), "MI_KitSteel_Weathered", yaw_deg=yaw_deg)
        # Iconic 3 NASA lightning masts around LC-39B perimeter
        for k in range(3):
            ang = math.radians(30.0 + 120.0 * k)
            mx, my = 58.0 * math.cos(ang), 58.0 * math.sin(ang)
            mb.add_box((mx, my, apron_h + 1.0), (4.5, 4.5, 2.0), "MI_KitConcrete")
            mb.add_tube((mx, my, apron_h + 2.0), (mx, my, apron_h + 62.0), 1.0, "MI_KitSteel_Painted", segments=8)

    # 3. TRENCH / DEFLECTOR: concrete trench walls + steel/weathered deflector wedge
    trench_len = min(2.0 * h_u - 8.0, 68.0)
    trench_w = 22.0 if style_key != "lc39b_sls" else 24.0
    wall_h = 5.4 if style_key != "slc37_construction" else 4.2
    for side in (-1.0, 1.0):
        wx = vx * side * (trench_w * 0.5 + 1.1)
        wy = vy * side * (trench_w * 0.5 + 1.1)
        mb.add_box((wx, wy, apron_h + wall_h * 0.5), (trench_len, 2.2, wall_h), "MI_KitConcrete", yaw_deg=yaw_deg)
        # Painted-steel safety handrail & walkway along top of trench wall
        mb.add_box((wx, wy, apron_h + wall_h + 0.18), (trench_len, 2.4, 0.24), "MI_KitSteel_Painted", yaw_deg=yaw_deg)
        # Weathered-steel refractory blast liner on inner trench face
        lx = vx * side * (trench_w * 0.5 - 0.1)
        ly = vy * side * (trench_w * 0.5 - 0.1)
        mb.add_box((lx, ly, apron_h + wall_h * 0.45), (trench_len * 0.72, 0.32, wall_h * 0.78), "MI_KitSteel_Weathered", yaw_deg=yaw_deg)

    # Central dual-sided flame deflector wedge (or NASA trench deflector on LC-39B)
    for sgn in (-1.0, 1.0):
        dx = ux * sgn * 7.0
        dy = uy * sgn * 7.0
        mb.add_box((dx, dy, apron_h + 2.0), (13.0, 13.0, 3.8), "MI_KitDeluge_Steel", yaw_deg=yaw_deg)
        mb.add_box((dx * 1.45, dy * 1.45, apron_h + 1.0), (9.5, 13.4, 1.8), "MI_KitSteel_Weathered", yaw_deg=yaw_deg)
    if style_key == "lc39b_sls" and "trench_polygon_xy_m" in spec:
        tpoly = [(float(p[0]), float(p[1])) for p in spec["trench_polygon_xy_m"]]
        mb.add_polygon_prism(tpoly, apron_h, apron_h + 0.45, "MI_KitSteel_Weathered", "MI_KitSteel_Weathered")

    # 4. DELUGE PLATE & OUTLETS: perforated steel plate, manifold ring, supply mains & discrete spray nozzles
    plate_r = 9.8 if style_key != "slc37_construction" else 8.2
    mb.add_tube((0.0, 0.0, apron_h + 0.15), (0.0, 0.0, apron_h + 0.60), plate_r, "MI_KitDeluge_Steel", segments=16)
    # Manifold header ring (painted steel) & discrete outlet nozzles
    for k in range(n_outlets):
        a0 = 2.0 * math.pi * k / n_outlets
        a1 = 2.0 * math.pi * ((k + 1) % n_outlets) / n_outlets
        r_ring = plate_r + 1.15
        p0 = (r_ring * math.cos(a0), r_ring * math.sin(a0), apron_h + 0.65)
        p1 = (r_ring * math.cos(a1), r_ring * math.sin(a1), apron_h + 0.65)
        mb.add_tube(p0, p1, 0.32, "MI_KitSteel_Painted", segments=6)
        # Discrete spray outlet nozzle pointing inward/upward
        nx, ny = (plate_r - 0.5) * math.cos(a0), (plate_r - 0.5) * math.sin(a0)
        mb.add_tube((nx, ny, apron_h + 0.55), (nx * 0.88, ny * 0.88, apron_h + 1.25), 0.18, "MI_KitDeluge_Steel", segments=6)
    # Twin deluge supply mains from tank farm side
    for sgn in (-1.0, 1.0):
        mb.add_tube(
            (vx * (r_v + 6.0) + ux * sgn * 3.0, vy * (r_v + 6.0) + uy * sgn * 3.0, apron_h + 0.85),
            (vx * plate_r + ux * sgn * 3.0, vy * plate_r + uy * sgn * 3.0, apron_h + 0.65),
            0.48,
            "MI_KitSteel_Painted",
            segments=8,
        )

    # 5. RUNOFF POND: concrete retention basin + culvert + water surface outside trench exit (+u)
    pond_dist = r_u + pond_w * 0.5 + 8.0
    px_pond = ux * pond_dist
    py_pond = uy * pond_dist
    # Concrete retention walls
    mb.add_box((px_pond, py_pond, 0.6), (pond_w + 3.0, pond_w * 0.85 + 3.0, 1.2), "MI_KitConcrete", yaw_deg=yaw_deg)
    # Water surface inside basin
    mb.add_box((px_pond, py_pond, 1.24), (pond_w - 1.2, pond_w * 0.85 - 1.2, 0.16), "MI_KitWater_Pond", yaw_deg=yaw_deg)
    # Drainage culvert channel from apron edge to pond + weathered trash grate
    culv_x = ux * (r_u + 4.0)
    culv_y = uy * (r_u + 4.0)
    mb.add_box((culv_x, culv_y, 0.45), (10.0, 5.2, 0.9), "MI_KitConcrete", yaw_deg=yaw_deg)
    mb.add_box((culv_x, culv_y, 0.95), (4.0, 4.4, 0.15), "MI_KitSteel_Weathered", yaw_deg=yaw_deg)

    # 6. GSE BUNKERS: reinforced concrete bunkers + painted steel doors/trays + weathered steel vents (-v side)
    bunker_dist = r_v + 12.0
    for idx_b, u_off in enumerate((-16.0, 0.0, 16.0)):
        bx = -vx * bunker_dist + ux * u_off
        by = -vy * bunker_dist + uy * u_off
        bl, bw, bh = (14.0, 9.0, 4.6) if idx_b != 1 else (18.0, 10.0, 5.2)
        mb.add_box((bx, by, bh * 0.5), (bl, bw, bh), "MI_KitConcrete", yaw_deg=yaw_deg)
        # Painted-steel blast door & roof equipment frame
        mb.add_box((bx + vx * (bw * 0.5 + 0.12), by + vy * (bw * 0.5 + 0.12), 1.6), (3.4, 0.25, 3.0), "MI_KitSteel_Painted", yaw_deg=yaw_deg)
        mb.add_box((bx, by, bh + 0.45), (bl * 0.72, bw * 0.55, 0.75), "MI_KitSteel_Painted", yaw_deg=yaw_deg)
        # Weathered steel louver / exhaust hood
        mb.add_box((bx + ux * (bl * 0.28), by + uy * (bl * 0.28), bh + 0.55), (2.4, 2.2, 0.95), "MI_KitSteel_Weathered", yaw_deg=yaw_deg)

    # 7. TANK FARM: propellant & water deluge tanks + blast wall + pipe rack (+v side)
    tf_dist = r_v + 22.0
    tf_cx = vx * tf_dist
    tf_cy = vy * tf_dist
    # Concrete tank farm foundation slab & blast wall facing the pad
    mb.add_box((tf_cx, tf_cy, 0.3), (48.0, 26.0, 0.6), "MI_KitConcrete", yaw_deg=yaw_deg)
    mb.add_box(
        (vx * (tf_dist - 14.0), vy * (tf_dist - 14.0), 3.6),
        (50.0, 1.4, 7.2),
        "MI_KitConcrete",
        yaw_deg=yaw_deg,
    )
    if style_key == "lc39b_sls":
        # NASA LH2 & LOX spherical storage tanks + water deluge tower
        for u_off, mat_t in ((-14.0, "MI_KitCryo_LOX"), (14.0, "MI_KitCryo_CH4")):
            sx = tf_cx + ux * u_off
            sy = tf_cy + uy * u_off
            mb.add_capsule((sx, sy, 3.0), (sx, sy, 18.0), 7.5, mat_t, segments=12)
            mb.add_box((sx, sy, 1.5), (9.0, 9.0, 3.0), "MI_KitSteel_Painted", yaw_deg=yaw_deg)
        mb.add_tube((tf_cx, tf_cy, 0.6), (tf_cx, tf_cy, 18.6), 4.2, "MI_KitDeluge_WaterTank", segments=12)
    else:
        # Horizontal LOX (3) & CH4 (3) cryo tanks + 2 vertical deluge water tanks
        for i in range(6):
            u_off = -20.0 + i * 7.2
            mat_t = "MI_KitCryo_LOX" if i < 3 else "MI_KitCryo_CH4"
            tx = tf_cx + ux * u_off
            ty = tf_cy + uy * u_off
            mb.add_tube(
                (tx - vx * 8.5, ty - vy * 8.5, 3.4),
                (tx + vx * 8.5, ty + vy * 8.5, 3.4),
                2.1,
                mat_t,
                segments=10,
            )
            mb.add_box((tx, ty, 1.1), (2.2, 13.0, 1.6), "MI_KitConcrete", yaw_deg=yaw_deg)
        for u_off in (21.0, 27.5):
            wx = tf_cx + ux * u_off
            wy = tf_cy + uy * u_off
            mb.add_tube((wx, wy, 0.6), (wx, wy, 14.1), 2.5, "MI_KitDeluge_WaterTank", segments=10)
    # Painted-steel cryogenic pipe rack linking tank farm to pad
    mb.add_beam(
        (vx * (tf_dist - 12.0), vy * (tf_dist - 12.0), 3.2),
        (vx * (r_v - 4.0), vy * (r_v - 4.0), 3.2),
        1.6,
        1.0,
        "MI_KitSteel_Painted",
    )

    # 8. BERMS: sloped earthen perimeter blast & flood berms with concrete crown caps
    berm_u = r_u + 16.0
    berm_v = r_v + 38.0
    # Back berm (-u side) and side berms (+-v outer perimeter)
    b_back_x = -ux * berm_u
    b_back_y = -uy * berm_u
    mb.add_box((b_back_x, b_back_y, berm_h * 0.45), (7.5, 2.0 * r_v + 28.0, berm_h * 0.9), "MI_KitBerm_Earth", yaw_deg=yaw_deg)
    mb.add_box((b_back_x, b_back_y, berm_h * 0.95), (3.2, 2.0 * r_v + 26.0, berm_h * 0.15), "MI_KitConcrete", yaw_deg=yaw_deg)
    for side in (-1.0, 1.0):
        bv = berm_v if side > 0 else (r_v + 24.0)
        bx = vx * side * bv
        by = vy * side * bv
        mb.add_box((bx, by, berm_h * 0.45), (2.0 * r_u + 26.0, 7.0, berm_h * 0.9), "MI_KitBerm_Earth", yaw_deg=yaw_deg)
        mb.add_box((bx, by, berm_h * 0.95), (2.0 * r_u + 24.0, 2.8, berm_h * 0.15), "MI_KitConcrete", yaw_deg=yaw_deg)

    # 9. WEAR-DRIVEN SCORCH & WEATHERED STEEL OVERLAYS
    _add_pad_wear_overlays(mb, w, apron_h, ux, uy, yaw_deg, style_key)
    return mb



# ---------------------------------------------------------------------------
# Issue #24: Parameterised Tower & OLM Kit (height, section_count, arm_length,
# qd_layout), per-mount flame trench & water deluge, and LOD0 / LOD1 / LOD2.
# ---------------------------------------------------------------------------

def build_truss_section_param(dims: dict, section_height_m: float, lod: int = 0) -> MeshBuilder:
    """Parameterised tower lattice section at exact section_height_m with LOD0/LOD1/LOD2."""
    sh = dims["shared"]
    sec_h = float(section_height_m)
    w = val(sh["tower_width_m"])
    hs = w * 0.5
    col = val(sh["column_width_m"])
    bd = val(sh["brace_diameter_m"])

    mb = MeshBuilder()
    corners = [
        (-hs + col * 0.5, -hs + col * 0.5),
        (hs - col * 0.5, -hs + col * 0.5),
        (hs - col * 0.5, hs - col * 0.5),
        (-hs + col * 0.5, hs - col * 0.5),
    ]
    face_pairs = [(0, 1), (1, 2), (2, 3), (3, 0)]

    # 4 corner columns (all LODs)
    for cx, cy in corners:
        mb.add_box((cx, cy, sec_h * 0.5), (col, col, sec_h), "MI_KitSteel_Dark")
        if lod == 0:
            mb.add_box((cx, cy, 0.25), (col + 0.25, col + 0.25, 0.5), "MI_KitSteel_Painted")
            mb.add_box((cx, cy, sec_h - 0.25), (col + 0.25, col + 0.25, 0.5), "MI_KitSteel_Painted")

    if lod == 2:
        # Silhouette massing: top & bottom tie beams + thin interior deck slab
        for z in (0.4, sec_h - 0.4):
            for i, j in face_pairs:
                mb.add_beam(
                    (corners[i][0], corners[i][1], z),
                    (corners[j][0], corners[j][1], z),
                    bd * 1.15, bd * 1.15, "MI_KitSteel_Dark",
                )
        return mb

    # Horizontal ties (LOD0: 3 levels, LOD1: 2 levels)
    z_levels = [0.4, sec_h * 0.5, sec_h - 0.4] if lod == 0 else [0.4, sec_h - 0.4]
    for z in z_levels:
        for i, j in face_pairs:
            mb.add_beam(
                (corners[i][0], corners[i][1], z),
                (corners[j][0], corners[j][1], z),
                bd * 1.15, bd * 1.15, "MI_KitSteel_Dark",
            )

    # X-bracing: double-bay at LOD0, single-bay at LOD1
    sub_bays = ((0.4, sec_h * 0.5), (sec_h * 0.5, sec_h - 0.4)) if lod == 0 else ((0.4, sec_h - 0.4),)
    for z0, z1 in sub_bays:
        for i, j in face_pairs:
            a0, b0 = (corners[i][0], corners[i][1], z0), (corners[j][0], corners[j][1], z0)
            a1, b1 = (corners[i][0], corners[i][1], z1), (corners[j][0], corners[j][1], z1)
            mb.add_beam(a0, b1, bd, bd, "MI_KitSteel_Dark")
            mb.add_beam(b0, a1, bd, bd, "MI_KitSteel_Dark")

    # Steel grating decks
    deck_w = w - col * 1.5
    deck_zs = (0.18, sec_h * 0.5) if lod == 0 else (0.18,)
    for deck_z in deck_zs:
        mb.add_box((0.0, 0.0, deck_z), (deck_w, deck_w, 0.20), "MI_KitSteel_Painted")
        if lod == 0:
            hr = deck_w * 0.48
            for rz in (deck_z + 0.55, deck_z + 1.10):
                mb.add_beam((-hr, -hr, rz), (hr, -hr, rz), 0.08, 0.08, "MI_KitSteel_Painted")
                mb.add_beam((-hr, +hr, rz), (hr, +hr, rz), 0.08, 0.08, "MI_KitSteel_Painted")
                mb.add_beam((-hr, -hr, rz), (-hr, +hr, rz), 0.08, 0.08, "MI_KitSteel_Painted")
                mb.add_beam((+hr, -hr, rz), (+hr, +hr, rz), 0.08, 0.08, "MI_KitSteel_Painted")
            for sx in (-hr, 0.0, hr):
                for sy in (-hr, hr):
                    mb.add_box((sx, sy, deck_z + 0.55), (0.08, 0.08, 1.1), "MI_KitSteel_Painted")

    if lod == 0:
        # Cryogenic & water deluge standpipes + clamp collars
        pipe_specs = [
            (-hs + col + 0.45, -hs + col + 1.2, 0.34, "MI_KitSteel_Painted"),
            (-hs + col + 0.45, -hs + col + 2.2, 0.34, "MI_KitSteel_Painted"),
            (-hs + col + 0.45, +hs - col - 1.2, 0.28, "MI_KitSteel_Dark"),
            (-hs + col + 0.45, +hs - col - 2.1, 0.22, "MI_KitSteel_Painted"),
        ]
        for px, py, rad, pmat in pipe_specs:
            mb.add_tube((px, py, 0.0), (px, py, sec_h), rad, pmat, segments=8)
            for cz in (sec_h * 0.25, sec_h * 0.50, sec_h * 0.75):
                mb.add_box((px, py, cz), (rad * 2.5, rad * 2.5, 0.28), "MI_KitSteel_Dark")

        # Cable trays, junction boxes, and floodlights
        for sy in (-1.0, 1.0):
            ty = sy * (hs - col - 0.45)
            mb.add_box((-hs + col + 0.25, ty, sec_h * 0.5), (0.42, 0.62, sec_h), "MI_KitSteel_Painted")
            mb.add_box((-hs + col + 0.55, ty, sec_h * 0.5 + 1.4), (0.55, 0.85, 1.1), "MI_KitHeatStain")
            mb.add_box((hs + 0.35, sy * (hs - 1.2), sec_h - 0.8), (0.7, 0.9, 0.45), "MI_KitSteel_Dark")
            mb.add_box((hs + 0.72, sy * (hs - 1.2), sec_h - 0.8), (0.12, 0.75, 0.32), "MI_KitEmissive_White")

    return mb


def build_tower_crown_param(dims: dict, lod: int = 0) -> MeshBuilder:
    """Crown deck, pulley sheaves, aviation lights, and lightning mast with LOD0/LOD1/LOD2."""
    if lod == 0:
        return build_tower_crown(dims)
    sh = dims["shared"]
    w = val(sh["tower_width_m"])
    mast_h = val(sh["lightning_mast_height_m"])
    mb = MeshBuilder()
    mb.add_box((0.0, 0.0, 0.55), (w + 1.2, w + 1.2, 1.1), "MI_KitSteel_Painted")
    mb.add_box((0.0, 0.0, 2.2), (w * 0.65, w * 0.55, 2.4), "MI_KitSteel_Dark")
    if lod == 1:
        mb.add_tube((0.0, 0.0, 3.0), (0.0, 0.0, mast_h + 0.5), 0.30, "MI_KitSteel_Painted", segments=6)
        mb.add_box((0.0, 0.0, mast_h + 0.5), (0.6, 0.6, 0.6), "MI_KitEmissive_Red")
    else:
        mb.add_box((0.0, 0.0, 3.0 + (mast_h - 2.5) * 0.5), (0.55, 0.55, mast_h - 2.5), "MI_KitSteel_Painted")
    return mb


def build_carriage_rails_param(dims: dict, tower_height_m: float, lod: int = 0) -> MeshBuilder:
    """Vertical carriage guide rails sized to parameterised tower height."""
    sh = dims["shared"]
    hs = val(sh["tower_width_m"]) * 0.5
    col = val(sh["column_width_m"])
    z_min = 18.0
    z_max = max(z_min + 20.0, float(tower_height_m) - 2.5)
    mb = MeshBuilder()
    for sy in (-1.0, 1.0):
        y = sy * (hs - col * 0.25)
        mb.add_box((hs + 0.45, y, 0.5 * (z_min + z_max)), (0.85, 0.65, z_max - z_min), "MI_KitSteel_Painted")
        if lod == 0:
            n_brackets = max(6, int((z_max - z_min) / 6.0))
            for i in range(n_brackets + 1):
                bz = z_min + (z_max - z_min) * i / n_brackets
                mb.add_box((hs + 0.15, y, bz), (0.55, 0.95, 0.35), "MI_KitSteel_Dark")
    return mb


def build_elevator_shaft_param(dims: dict, tower_height_m: float, lod: int = 0) -> MeshBuilder:
    """Internal elevator shaft sized to parameterised tower height."""
    h = max(30.0, float(tower_height_m) - 4.0)
    mb = MeshBuilder()
    if lod == 2:
        mb.add_box((-1.8, 0.0, h * 0.5), (2.4, 2.4, h), "MI_KitSteel_Painted")
        return mb
    for cx in (-3.0, -0.6):
        for cy in (-1.2, 1.2):
            mb.add_box((cx, cy, h * 0.5), (0.28, 0.28, h), "MI_KitSteel_Painted")
    if lod == 0:
        n_rings = max(8, int(h / 8.0))
        for i in range(n_rings + 1):
            rz = h * i / n_rings
            mb.add_box((-1.8, 0.0, rz), (2.4, 2.4, 0.18), "MI_KitSteel_Dark")
    return mb


def build_chopstick_param(
    dims: dict, arm_length_m: float, side: str, ship_catch: bool = True, lod: int = 0
) -> MeshBuilder:
    """Parameterised Mechazilla chopstick catch arm at exact arm_length_m with LOD0/LOD1/LOD2.

    Origin is at the carriage hinge (0, 0, 0), extending along +X, preserving catch-arm pivot
    and 9 m vehicle clearance for ATowerKitActor animation.
    """
    sh = dims["shared"]
    length = float(arm_length_m)
    d_root = val(sh["chopstick_root_depth_m"])
    d_tip = val(sh["chopstick_tip_depth_m"])
    w = val(sh["chopstick_width_m"])
    inner_sign = 1.0 if side == "L" else -1.0

    mb = MeshBuilder()
    if lod == 2:
        # Silhouette tapered arm prism + inner catch-rail bar
        mb.add_box((length * 0.5, 0.0, -0.5 * (d_root + d_tip) * 0.5), (length, w, 0.5 * (d_root + d_tip)), "MI_KitSteel_Dark")
        mb.add_box((length * 0.52, inner_sign * (w * 0.52), 0.35), (length * 0.82, 0.42, 0.30), "MI_KitSteel_Painted")
        return mb

    n_bays = max(6, int(round(length / 3.2))) if lod == 0 else max(4, int(round(length / 6.0)))
    xs = [length * i / n_bays for i in range(n_bays + 1)]

    def z_bot(x: float) -> float:
        t = x / length
        return -(d_root * (1.0 - t) + d_tip * t)

    mb.add_beam((0.0, -w * 0.45, 0.0), (length, -w * 0.45, 0.0), 0.48, 0.52, "MI_KitSteel_Dark")
    mb.add_beam((0.0, +w * 0.45, 0.0), (length, +w * 0.45, 0.0), 0.48, 0.52, "MI_KitSteel_Dark")
    mb.add_beam((0.0, 0.0, z_bot(0.0)), (length, 0.0, z_bot(length)), 0.58, 0.58, "MI_KitSteel_Dark")
    mb.add_tube((0.0, 0.0, z_bot(0.0) - 0.3), (0.0, 0.0, 0.8), 0.95, "MI_KitSteel_Painted", 12 if lod == 0 else 6)

    for i in range(n_bays):
        x0, x1 = xs[i], xs[i + 1]
        zb0, zb1 = z_bot(x0), z_bot(x1)
        for sy in (-1.0, 1.0):
            y = sy * w * 0.45
            mb.add_beam((x0, y, 0.0), (x0, 0.0, zb0), 0.32, 0.32, "MI_KitSteel_Dark")
            if i % 2 == 0:
                mb.add_beam((x0, y, 0.0), (x1, 0.0, zb1), 0.30, 0.30, "MI_KitSteel_Dark")
            else:
                mb.add_beam((x0, 0.0, zb0), (x1, y, 0.0), 0.30, 0.30, "MI_KitSteel_Dark")
        if lod == 0:
            mb.add_beam((x1, -w * 0.45, 0.0), (x1, +w * 0.45, 0.0), 0.30, 0.30, "MI_KitSteel_Dark")

    mb.add_box((length, 0.0, 0.5 * z_bot(length)), (0.6, w, abs(z_bot(length)) + 0.5), "MI_KitSteel_Painted")
    rail_y = inner_sign * (w * 0.52)
    lip_h = 0.28 if ship_catch else 0.48
    mb.add_box((length * 0.52, rail_y, 0.35), (length * 0.82, 0.42, lip_h), "MI_KitSteel_Painted")
    # Lower diagonal support knee-brace truss from lower carriage hinge up to mid-arm bottom chord
    kb_x = length * 0.46
    kb_z_bot = -11.5
    kb_z_top = z_bot(kb_x)
    mb.add_beam((0.0, 0.0, kb_z_bot), (kb_x, 0.0, kb_z_top), 0.55, 0.55, "MI_KitSteel_Dark")
    mb.add_beam((0.0, 0.0, kb_z_bot), (0.0, 0.0, z_bot(0.0)), 0.55, 0.55, "MI_KitSteel_Dark")
    if lod == 0:
        mb.add_beam((0.0, 0.0, kb_z_bot * 0.5), (kb_x * 0.55, 0.0, z_bot(kb_x * 0.55)), 0.34, 0.34, "MI_KitSteel_Dark")
        mb.add_beam((kb_x * 0.5, 0.0, 0.5 * (kb_z_bot + kb_z_top)), (kb_x * 0.5, 0.0, z_bot(kb_x * 0.5)), 0.30, 0.30, "MI_KitSteel_Dark")
        mb.add_box((length * 0.50, inner_sign * (w * 0.25), 0.20), (length * 0.75, 0.35, 0.35), "MI_KitHeatStain")
        mb.add_tube((1.2, -inner_sign * (w * 0.65), -1.4), (7.5, -inner_sign * (w * 0.55), -1.4), 0.28, "MI_KitSteel_Painted", 10)
    return mb


def build_ship_qd_param(dims: dict, qd_layout: str, lod: int = 0) -> MeshBuilder | None:
    """Parameterised Ship QD arm according to qd_layout ('ship_qd_plus_split_bqd', 'ship_qd_only', 'construction_none', 'catch_only_none')."""
    if qd_layout in ("construction_none", "catch_only_none", "none", None):
        return None
    if lod == 0:
        vkey = "starbase_t2_asbuilt" if qd_layout == "ship_qd_plus_split_bqd" else "starbase_t1_upgrade"
        return build_ship_qd(dims, vkey)
    length = val(dims["shared"]["ship_qd_length_m"])
    w = 2.0 if qd_layout == "ship_qd_plus_split_bqd" else 2.4
    h = 2.2 if qd_layout == "ship_qd_plus_split_bqd" else 2.6
    mb = MeshBuilder()
    if lod == 2:
        mb.add_box((length * 0.5, 0.0, 0.0), (length, w * 0.85, h * 0.85), "MI_KitSteel_Painted")
        return mb
    for sy in (-0.5, 0.5):
        for sz in (-0.5, 0.5):
            mb.add_beam((0.0, sy * w, sz * h), (length, sy * w * 0.7, sz * h * 0.7), 0.26, 0.26, "MI_KitSteel_Painted")
    mb.add_box((length, 0.0, 0.0), (1.8, w * 0.9, h * 0.9), "MI_KitSteel_Dark")
    return mb


def build_parameterised_tower(
    dims: dict,
    variant_key: str,
    *,
    height_m: float | None = None,
    section_count: int | None = None,
    arm_length_m: float | None = None,
    qd_layout: str | None = None,
    qd_z_m: float | None = None,
    lod: int = 0,
    carriage_z_m: float | None = None,
    arm_open_deg: float = 0.0,
) -> MeshBuilder:
    """Assemble any Starship launch or catch-only tower parameterised by height, section count, arm length, and QD layout."""
    v = dims["variants"][variant_key]
    h = float(height_m if height_m is not None else val(v["tower_height_m"]))
    n_sec = int(section_count if section_count is not None else val(v.get("section_count", dims["shared"]["truss_section_count"])))
    arm_len = float(arm_length_m if arm_length_m is not None else val(v["chopstick_length_m"]))
    qdl = str(qd_layout if qd_layout is not None else v.get("qd_layout", "ship_qd_plus_split_bqd"))
    ship_catch = bool(v.get("ship_catch_capable", True))
    if qd_z_m is None:
        qd_z_entry = v.get("qd_z_m")
        qd_z = float(val(qd_z_entry)) if isinstance(qd_z_entry, dict) else (h * 0.63)
    else:
        qd_z = float(qd_z_m)

    sec_h = h / n_sec
    mb = MeshBuilder()

    # 1. Stacked parameterised lattice sections
    truss = build_truss_section_param(dims, sec_h, lod=lod)
    for i in range(n_sec):
        _merge_mesh(mb, truss, 0.0, 0.0, i * sec_h)

    # 2. Crown + lightning mast
    _merge_mesh(mb, build_tower_crown_param(dims, lod=lod), 0.0, 0.0, h)

    # 3. Carriage rails & elevator shaft sized to parameterised height
    _merge_mesh(mb, build_carriage_rails_param(dims, h, lod=lod), 0.0, 0.0, 0.0)
    _merge_mesh(mb, build_elevator_shaft_param(dims, h, lod=lod), 0.0, 0.0, 0.0)
    if lod == 0:
        _merge_mesh(mb, build_elevator_car(dims), 0.0, 0.0, min(24.0, h * 0.25))

    # 4. Carriage & parameterised chopsticks (supports open-angle pose for catch-animation verification)
    rail_top = h - 10.0
    default_carr = min(float(val(dims["shared"]["carriage_rest_altitude_m"])), rail_top)
    carr_z = float(carriage_z_m if carriage_z_m is not None else default_carr)
    if lod == 2:
        mb.add_box((6.2, 0.0, carr_z), (6.5, 14.5, 10.5), "MI_KitSteel_Painted")
    else:
        _merge_mesh(mb, build_carriage(dims), 0.0, 0.0, carr_z)

    arm_l = build_chopstick_param(dims, arm_len, "L", ship_catch=ship_catch, lod=lod)
    arm_r = build_chopstick_param(dims, arm_len, "R", ship_catch=ship_catch, lod=lod)
    if abs(arm_open_deg) > 1e-4:
        _merge_mesh_yaw(mb, arm_l, 6.4, -5.75, carr_z, -arm_open_deg)
        _merge_mesh_yaw(mb, arm_r, 6.4, +5.75, carr_z, +arm_open_deg)
    else:
        _merge_mesh(mb, arm_l, 6.4, -5.75, carr_z)
        _merge_mesh(mb, arm_r, 6.4, +5.75, carr_z)

    # 5. QD layout
    qd_mesh = build_ship_qd_param(dims, qdl, lod=lod)
    if qd_mesh is not None:
        _merge_mesh(mb, qd_mesh, 6.0, 0.0, min(qd_z, h - 12.0))
    elif qdl == "construction_none":
        # Construction-state tower crane boom atop crown (dated Dec 18, 2026)
        mb.add_beam((0.0, 0.0, h + 1.5), (18.0, 6.0, h + 14.0), 0.9, 0.9, "MI_KitSteel_Painted")
        mb.add_beam((0.0, 0.0, h + 1.5), (-10.0, -3.0, h + 6.0), 0.7, 0.7, "MI_KitSteel_Dark")

    return mb


def build_parameterised_olm(dims: dict, variant_key: str, *, lod: int = 0) -> MeshBuilder:
    """Build per-mount OLM / catch apron with explicit flame trench & water deluge details and LOD0/LOD1/LOD2."""
    k24 = dims["tower_olm_kit24"]["variants"][variant_key]
    deluge_type = k24["deluge_type"]
    trench_len = float(val(k24["flame_trench_length_m"]))
    trench_w = float(val(k24["flame_trench_width_m"]))
    n_nozzles = int(val(k24["deluge_nozzle_count"]))
    mb = MeshBuilder()

    if deluge_type == "perimeter_washdown_ring":
        # Generic catch-only recovery pad: concrete catch apron, blast curb, 12-nozzle washdown deluge ring, drain grating
        apron_w = 38.0
        mb.add_box((0.0, 0.0, 0.4), (apron_w, apron_w, 0.8), "MI_KitConcrete")
        # Perimeter blast deflector curb
        for sx in (-1.0, 1.0):
            mb.add_box((sx * (apron_w * 0.5 - 0.6), 0.0, 1.3), (1.2, apron_w, 1.0), "MI_KitConcrete")
        for sy in (-1.0, 1.0):
            mb.add_box((0.0, sy * (apron_w * 0.5 - 0.6), 1.3), (apron_w, 1.2, 1.0), "MI_KitConcrete")
        # Central drain sump grating
        mb.add_box((0.0, 0.0, 0.84), (10.0, 10.0, 0.12), "MI_KitSteel_Dark")
        if lod <= 1:
            # Washdown deluge ring manifold around r=14.5 m
            ring_r = 14.5
            n_seg = 12 if lod == 0 else 8
            for i in range(n_seg):
                a0 = 2.0 * math.pi * i / n_seg
                a1 = 2.0 * math.pi * (i + 1) / n_seg
                p0 = (ring_r * math.cos(a0), ring_r * math.sin(a0), 1.15)
                p1 = (ring_r * math.cos(a1), ring_r * math.sin(a1), 1.15)
                mb.add_tube(p0, p1, 0.24, "MI_KitDeluge_Manifold", segments=6)
            # Supply header pipe
            mb.add_tube((-apron_w * 0.5, 0.0, 1.15), (-ring_r, 0.0, 1.15), 0.34, "MI_KitDeluge_Manifold", segments=6)
        if lod == 0:
            # 12 radial washdown deluge nozzles + central slatted grate bars
            ring_r = 14.5
            for i in range(max(1, n_nozzles)):
                ang = 2.0 * math.pi * i / max(1, n_nozzles)
                nx, ny = ring_r * math.cos(ang), ring_r * math.sin(ang)
                ix, iy = (ring_r - 1.2) * math.cos(ang), (ring_r - 1.2) * math.sin(ang)
                mb.add_tube((nx, ny, 1.25), (ix, iy, 1.55), 0.14, "MI_KitSteel_Painted", segments=6)
            for gx in (-4.0, -2.0, 0.0, 2.0, 4.0):
                mb.add_box((gx, 0.0, 0.92), (0.18, 9.6, 0.08), "MI_KitHeatStain")
        return mb

    if deluge_type == "excavated_trench_stubs":
        # SLC-37A construction state (Dec 18, 2026): excavated concrete flame trench, retaining walls,
        # 6 staged OLM pier stubs, recessed deluge header stubs, and central drain sump.
        hl = trench_len * 0.5
        hw = trench_w * 0.5
        wall_h = 8.5
        # Trench floor slab & retaining walls
        mb.add_box((0.0, 0.0, 0.35), (trench_len, trench_w + 8.0, 0.7), "MI_KitConcrete")
        for sy in (-1.0, 1.0):
            mb.add_box((0.0, sy * (hw + 2.0), wall_h * 0.5), (trench_len, 4.0, wall_h), "MI_KitConcrete")
        # 6 staged foundation pier stubs for future OLM ring (merged massing block at LOD2)
        if lod == 2:
            mb.add_box((0.0, 0.0, 3.2), (18.0, 18.0, 6.4), "MI_KitConcrete")
            return mb
        for i in range(6):
            ang = 2.0 * math.pi * i / 6.0 + math.pi / 6.0
            px, py = 10.5 * math.cos(ang), 10.5 * math.sin(ang)
            mb.add_box((px, py, 3.2), (3.4, 3.4, 6.4), "MI_KitConcrete")
        if lod <= 1:
            # Recessed deluge water supply header stubs & drain sump
            mb.add_box((0.0, 0.0, 0.75), (8.0, 8.0, 0.25), "MI_KitSteel_Dark")
            for sy in (-1.0, 1.0):
                mb.add_tube((-hl * 0.85, sy * (hw - 2.0), 1.4), (-12.0, sy * (hw - 2.0), 1.4), 0.48, "MI_KitDeluge_Manifold", segments=6)
        if lod == 0:
            # Retaining wall buttress ribs & rebar/formwork caps on pier stubs
            for bx in (-hl * 0.75, -hl * 0.45, -hl * 0.15, hl * 0.15, hl * 0.45, hl * 0.75):
                for sy in (-1.0, 1.0):
                    mb.add_box((bx, sy * (hw + 4.4), wall_h * 0.45), (1.4, 1.6, wall_h * 0.9), "MI_KitConcrete")
            for i in range(6):
                ang = 2.0 * math.pi * i / 6.0 + math.pi / 6.0
                px, py = 10.5 * math.cos(ang), 10.5 * math.sin(ang)
                mb.add_box((px, py, 6.6), (2.6, 2.6, 0.5), "MI_KitSteel_Painted")
        return mb

    # Full Starship Pad B-class OLM (lc39a_t1, generic_launch_tower, slc37b_assumption):
    # Concrete flame trench + split water-cooled flame deflector + 6 legs + water-cooled deck collar
    # + 20 hold-down clamps + split LOX/LCH4 Booster QDs + deluge ring manifold + 16 radial deluge nozzles.
    hl = trench_len * 0.5
    hw = trench_w * 0.5
    deck_z = 18.0
    wall_h = 10.0

    # 1. Concrete flame trench floor & side retaining walls
    mb.add_box((0.0, 0.0, 0.4), (trench_len, trench_w + 8.0, 0.8), "MI_KitConcrete")
    for sy in (-1.0, 1.0):
        mb.add_box((0.0, sy * (hw + 2.0), wall_h * 0.5), (trench_len, 4.0, wall_h), "MI_KitConcrete")

    # 2. Split water-cooled stainless-clad flame deflector (two curved buckets + ridge cap)
    mb.add_box((0.0, 0.0, 6.2), (3.2, trench_w * 0.82, 11.2), "MI_KitHeatStain")
    n_def_steps = 5 if lod == 0 else (3 if lod == 1 else 1)
    for sx in (-1.0, 1.0):
        for s in range(n_def_steps):
            t = (s + 0.5) / n_def_steps
            dx = sx * (2.0 + t * (hl * 0.55))
            dz = max(1.2, 11.0 * (1.0 - t) ** 1.45)
            seg_len = (hl * 0.55) / n_def_steps + 0.8
            mb.add_box((dx, 0.0, dz * 0.5), (seg_len, trench_w * 0.78, dz), "MI_KitHeatStain")

    # 3. OLM ring deck & 6 support legs
    if lod == 2:
        mb.add_box((0.0, 0.0, deck_z), (22.0, 22.0, 3.2), "MI_KitSteel_Dark")
        for i in range(6):
            ang = 2.0 * math.pi * i / 6.0 + math.pi / 6.0
            mb.add_box((9.5 * math.cos(ang), 9.5 * math.sin(ang), deck_z * 0.5), (2.8, 2.8, deck_z), "MI_KitConcrete")
        # Split BQD massing opposite tower (+X)
        mb.add_box((12.5, 0.0, deck_z + 3.0), (4.0, 8.0, 5.5), "MI_KitSteel_Painted")
        return mb

    ring_r = 9.2
    n_ring = 16 if lod == 0 else 8
    for i in range(n_ring):
        a0 = 2.0 * math.pi * i / n_ring
        a1 = 2.0 * math.pi * (i + 1) / n_ring
        mx = ring_r * math.cos(0.5 * (a0 + a1))
        my = ring_r * math.sin(0.5 * (a0 + a1))
        chord = 2.0 * ring_r * math.sin(math.pi / n_ring) + 0.5
        yaw = math.degrees(0.5 * (a0 + a1))
        mb.add_box((mx, my, deck_z), (4.6, chord, 3.0), "MI_KitSteel_Dark", yaw_deg=yaw)
        # Water-cooled steel deck collar on inner rim (full at LOD0)
        if lod == 0:
            ix = (ring_r - 2.5) * math.cos(0.5 * (a0 + a1))
            iy = (ring_r - 2.5) * math.sin(0.5 * (a0 + a1))
            mb.add_box((ix, iy, deck_z + 1.35), (1.8, chord * 0.78, 0.65), "MI_KitDeluge_Manifold", yaw_deg=yaw)

    for i in range(6):
        ang = 2.0 * math.pi * i / 6.0 + math.pi / 6.0
        px, py = 10.2 * math.cos(ang), 10.2 * math.sin(ang)
        mb.add_tube((px, py, 0.6), (px * 0.92, py * 0.92, deck_z - 1.2), 1.55, "MI_KitConcrete", segments=10 if lod == 0 else 6)

    # 4. Hold-down clamps (20 at LOD0, 10 at LOD1)
    n_clamps = 20 if lod == 0 else 6
    for i in range(n_clamps):
        ang = 2.0 * math.pi * i / n_clamps
        cx, cy = 6.2 * math.cos(ang), 6.2 * math.sin(ang)
        mb.add_box((cx, cy, deck_z + 2.2), (1.2, 0.75, 1.6), "MI_KitSteel_Painted", yaw_deg=math.degrees(ang))

    # 5. Split LOX & LCH4 Booster QD enclosures on mount opposite tower (+X)
    for sy, mat_bqd in ((-3.2, "MI_KitCryo_LOX"), (3.2, "MI_KitCryo_CH4")):
        mb.add_box((12.4, sy, deck_z + 3.2), (3.8, 3.0, 5.8), "MI_KitSteel_Painted")
        mb.add_box((10.3, sy, deck_z + 3.8), (1.8, 1.4, 2.2), mat_bqd)

    # 6. Deluge ring manifold, twin water supply headers, and 16 directional deluge nozzles
    man_r = 7.4
    n_mseg = 16 if lod == 0 else 8
    for i in range(n_mseg):
        a0 = 2.0 * math.pi * i / n_mseg
        a1 = 2.0 * math.pi * (i + 1) / n_mseg
        mb.add_tube(
            (man_r * math.cos(a0), man_r * math.sin(a0), deck_z - 1.9),
            (man_r * math.cos(a1), man_r * math.sin(a1), deck_z - 1.9),
            0.32, "MI_KitDeluge_Manifold", segments=6,
        )
    for sy in (-1.0, 1.0):
        mb.add_tube((-hl * 0.85, sy * (hw - 2.2), 2.0), (-man_r, sy * 3.5, deck_z - 1.9), 0.45, "MI_KitDeluge_Manifold", segments=6)

    if lod == 0:
        for i in range(max(1, n_nozzles)):
            ang = 2.0 * math.pi * i / max(1, n_nozzles)
            nx, ny = man_r * math.cos(ang), man_r * math.sin(ang)
            ix, iy = (man_r - 1.6) * math.cos(ang), (man_r - 1.6) * math.sin(ang)
            mb.add_tube((nx, ny, deck_z - 1.8), (ix, iy, deck_z - 2.6), 0.16, "MI_KitSteel_Painted", segments=6)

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
    "SM_Pad1_Structures": build_pad1_structures,
    "SM_OLM_PadB": build_olm_pad_b,
    "SM_Pad2_Structures": build_pad2_structures,
    "SM_TankFarm_LOX": build_tank_farm_lox,
    "SM_TankFarm_CH4": build_tank_farm_ch4,
    "SM_TankFarm_Vertical": build_tank_farm_vertical,
    "SM_TankFarm_Starbase": build_tank_farm_starbase,
    "SM_Gigabay": build_gigabay,
    "SM_MegaBay": build_megabay,
    "SM_Starfactory": build_starfactory,
    "SM_ProductionSite_Starbase": build_production_site_starbase,
    "SM_DelugeDeflector_PadB": build_deluge_deflector_pad_b,
    "SM_DelugeFarm_Starbase": build_deluge_farm_starbase,
    "SM_SPMT_Booster": build_spmt_booster,
    "SM_SPMT_Ship": build_spmt_ship,
    "SM_RolloutCorridor_Starbase": build_rollout_corridor_starbase,
    "SM_Tower_LC39A": build_tower_lc39a,
    "SM_Tower_SLC37A": build_tower_slc37a,
    "SM_Pad_LC39A_Starship": build_pad_lc39a_starship,
    "SM_Pad_SLC37_Starship": build_pad_slc37_starship,
    "SM_Pad_LC39B_SLS": build_pad_lc39b_sls,
    "SM_Illinois_PadPair": build_illinois_pad_pair,
    "SM_Illinois_PadArray": build_illinois_pad_array,
    "SM_PadStyle_Starbase_PadB": lambda d: build_pad_style(d, "starbase_pad_b"),
    "SM_PadStyle_Starbase_PadA_Upgrade": lambda d: build_pad_style(d, "starbase_pad_a_upgrade"),
    "SM_PadStyle_Florida_Starship": lambda d: build_pad_style(d, "florida_starship"),
    "SM_PadStyle_SLC37_Construction": lambda d: build_pad_style(d, "slc37_construction"),
    "SM_PadStyle_LC39B_SLS": lambda d: build_pad_style(d, "lc39b_sls"),
    "SM_PadStyle_Fictional": lambda d: build_pad_style(d, "fictional"),
    # Issue #24: parameterised Florida & generic tower/OLM parts + LOD0/LOD1/LOD2 + catch-only chopsticks
    "SM_Chopstick_CatchOnly_L": lambda d: build_chopstick_param(d, val(d["variants"]["generic_catch_only"]["chopstick_length_m"]), "L", ship_catch=True, lod=0),
    "SM_Chopstick_CatchOnly_R": lambda d: build_chopstick_param(d, val(d["variants"]["generic_catch_only"]["chopstick_length_m"]), "R", ship_catch=True, lod=0),
    "SM_Tower_LC39A_LOD0": lambda d: build_parameterised_tower(d, "lc39a_t1", lod=0),
    "SM_Tower_LC39A_LOD1": lambda d: build_parameterised_tower(d, "lc39a_t1", lod=1),
    "SM_Tower_LC39A_LOD2": lambda d: build_parameterised_tower(d, "lc39a_t1", lod=2),
    "SM_Tower_SLC37A_LOD0": lambda d: build_parameterised_tower(d, "slc37a_t1", lod=0),
    "SM_Tower_SLC37A_LOD1": lambda d: build_parameterised_tower(d, "slc37a_t1", lod=1),
    "SM_Tower_SLC37A_LOD2": lambda d: build_parameterised_tower(d, "slc37a_t1", lod=2),
    "SM_Tower_Generic": lambda d: build_parameterised_tower(d, "generic_launch_tower", lod=0),
    "SM_Tower_Generic_LOD0": lambda d: build_parameterised_tower(d, "generic_launch_tower", lod=0),
    "SM_Tower_Generic_LOD1": lambda d: build_parameterised_tower(d, "generic_launch_tower", lod=1),
    "SM_Tower_Generic_LOD2": lambda d: build_parameterised_tower(d, "generic_launch_tower", lod=2),
    "SM_Tower_CatchOnly": lambda d: build_parameterised_tower(d, "generic_catch_only", lod=0),
    "SM_Tower_CatchOnly_LOD0": lambda d: build_parameterised_tower(d, "generic_catch_only", lod=0),
    "SM_Tower_CatchOnly_LOD1": lambda d: build_parameterised_tower(d, "generic_catch_only", lod=1),
    "SM_Tower_CatchOnly_LOD2": lambda d: build_parameterised_tower(d, "generic_catch_only", lod=2),
    "SM_OLM_LC39A": lambda d: build_parameterised_olm(d, "lc39a_t1", lod=0),
    "SM_OLM_LC39A_LOD0": lambda d: build_parameterised_olm(d, "lc39a_t1", lod=0),
    "SM_OLM_LC39A_LOD1": lambda d: build_parameterised_olm(d, "lc39a_t1", lod=1),
    "SM_OLM_LC39A_LOD2": lambda d: build_parameterised_olm(d, "lc39a_t1", lod=2),
    "SM_OLM_SLC37A": lambda d: build_parameterised_olm(d, "slc37a_t1", lod=0),
    "SM_OLM_SLC37A_LOD0": lambda d: build_parameterised_olm(d, "slc37a_t1", lod=0),
    "SM_OLM_SLC37A_LOD1": lambda d: build_parameterised_olm(d, "slc37a_t1", lod=1),
    "SM_OLM_SLC37A_LOD2": lambda d: build_parameterised_olm(d, "slc37a_t1", lod=2),
    "SM_OLM_Generic": lambda d: build_parameterised_olm(d, "generic_launch_tower", lod=0),
    "SM_OLM_Generic_LOD0": lambda d: build_parameterised_olm(d, "generic_launch_tower", lod=0),
    "SM_OLM_Generic_LOD1": lambda d: build_parameterised_olm(d, "generic_launch_tower", lod=1),
    "SM_OLM_Generic_LOD2": lambda d: build_parameterised_olm(d, "generic_launch_tower", lod=2),
    "SM_Pad_CatchOnly": lambda d: build_parameterised_olm(d, "generic_catch_only", lod=0),
    "SM_Pad_CatchOnly_LOD0": lambda d: build_parameterised_olm(d, "generic_catch_only", lod=0),
    "SM_Pad_CatchOnly_LOD1": lambda d: build_parameterised_olm(d, "generic_catch_only", lod=1),
    "SM_Pad_CatchOnly_LOD2": lambda d: build_parameterised_olm(d, "generic_catch_only", lod=2),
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
        tf_tris = p["SM_TankFarm_Starbase"]["triangles"] if "SM_TankFarm_Starbase" in p else 0
        df_tris = p["SM_DelugeFarm_Starbase"]["triangles"] if "SM_DelugeFarm_Starbase" in p else 0
        p1s_tris = p["SM_Pad1_Structures"]["triangles"] if "SM_Pad1_Structures" in p else 0
        p2s_tris = p["SM_Pad2_Structures"]["triangles"] if "SM_Pad2_Structures" in p else 0
        ps_tris = p["SM_ProductionSite_Starbase"]["triangles"] if "SM_ProductionSite_Starbase" in p else 0
        rc_tris = (
            (p["SM_SPMT_Booster"]["triangles"] if "SM_SPMT_Booster" in p else 0)
            + (p["SM_SPMT_Ship"]["triangles"] if "SM_SPMT_Ship" in p else 0)
            + (p["SM_RolloutCorridor_Starbase"]["triangles"] if "SM_RolloutCorridor_Starbase" in p else 0)
        )
        report["scene_instanced_triangles"] = t1_tris + t2_tris + tf_tris + df_tris + p1s_tris + p2s_tris + ps_tris + rc_tris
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
