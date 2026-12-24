"""Blender (4.x) film of a full Starship flight, matched to the Flight 16 broadcast (SpaceX webcast on X,
Dec 21, 2026, watched by replay): the water deluge seen from under the pad, ignition, liftoff with the 33 engines
seen from below, clearing the tower, hot staging, the boostback burn (13 engines), the landing burn (13 engines,
then 5) and the booster catch in the chopsticks. After the booster is caught the ship continues: an orbital shot
opens the payload door, the Pez dispenser deploys Starlink V3 satellites, then the ship fires its deorbit burn,
re-enters belly first inside a glowing plasma sheath (tools/blender/flight16_plasma.py), relights three
sea-level Raptors about 1 km up to flip upright, comes down on two and is caught on the tower's chopsticks
by the pins under its forward flaps.

The ship's plume is six distinct Raptor jets, smaller than Super Heavy's 33-engine column. The orbital door,
Pez dispenser and Starlink V3 satellites are built in code by tools/blender/flight16_pez.py. Door size,
satellite size, the 24-sat stack and the deploy timing are ASSUMED and labelled there.

The launch site is rebuilt after Pad 2 at Starbase as the broadcast shows it: a square lattice tower with a big
X-brace on every face of each module, a carriage with two truss chopsticks and orange catch rails, the ship quick
disconnect arm, the launch ring on a concrete plinth over a flame trench that runs out to one side, the deluge
plate under the ring and a tank farm of horizontal tanks.

Each frame's mission time, engines lit and telemetry go to telemetry.json beside the frames; the overlay is drawn
afterwards by tools/blender/flight16_finish.py, so a re-grade or a new overlay doesn't need a re-render.

  blender -b -P tools/blender/flight16_film.py -- --out /tmp/f16 --res 640x360 --samples 16          # cloud CPU
  blender -b -P tools/blender/flight16_film.py -- --out ~/f16 --res 3840x2160 --samples 128 --gpu --oidn   # Mac 4K
  python3 tools/blender/flight16_finish.py /tmp/f16 flight16.mp4

Every figure here is a game assumption read off the broadcast or published approximations, noted beside it.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import starship_scene as ss  # noqa: E402
import flight16_pez as pez  # noqa: E402
import flight16_sky as sky  # noqa: E402
import flight16_plasma as plasma  # noqa: E402

MOUNT_H = ss.MOUNT_H
# Pad 2: the tower stands closer to the mount than Pad 1's, so its chopsticks are about 10 m shorter (NSF, Aug 2025).
TOWER = dict(ss.TOWER, pos=(0.0, 28.0), w=15.0)   # wider than Pad 1 kit's 12 m, judged against the stack in the photos
BOOSTER_H = ss.VEHICLE["booster_h"]
SHIP_H = 52.0                              # matches ss.VEHICLE["ship_h"]; kept numeric so tests can exec the constants
REST_Z = MOUNT_H + 0.6                     # booster bell exits when the stack sits on the mount
HULL_R = 4.5                               # Super Heavy radius (9 m diameter)
SHIP_PIN_Z = 39.6                          # underside of the catch pins above the ship's base, as starship_scene.SHIP_PIN_Z
SHIP_CATCH_YAW = -math.pi / 2              # a pin over each arm, tiles facing away from the tower (Flights 15 and 16)
SHIP_FWD_FOLD = 48.0                       # degrees the forward flaps fold back for the landing (read off the catch views)
TOWER_STEEL = (0.46, 0.46, 0.47)           # bare grey steel, as the tower and arms look in the Booster 23 photos

# --- The catch (Pad 2, V3 booster). Game assumptions shaped by SpaceX's Booster 23 photos and the Flight 16 replay. ---
FIN_ANGLES_DEG = (0.0, 90.0, 180.0)        # as starship_scene.BOOSTER_FIN_ANGLES: two fins opposite, on the arms, one between
FIN_SPAN = 4.5                             # grid fins as starship_scene.GRID_FIN (Booster 23 photos): radial span,
FIN_GAP = 0.5                              # gap to the hull,
FIN_DEPTH = 0.7                            # depth along the booster,
FIN_DOWN = 8.6                             # and their centres' distance below the booster's top
FIN_R = HULL_R + FIN_GAP + FIN_SPAN / 2    # radius of the grid fins' centres
FIN_W = 5.6                                # grid fin width at the root, tangential
FIN_LOW = BOOSTER_H - FIN_DOWN - FIN_DEPTH / 2   # underside of the grid fins above the booster's base
CROWN_H = 7.0                              # the enclosed crown house on top of the tower
TOWER_MODULE = 6.0                         # bay height: the photos show 45-degree zigzag bracing on 12 m faces
TOWER_BRACE = (0.64, 0.64, 0.66)           # the tower's girders and diagonals, paler than the arms in the photos
ARM_Z = TOWER["h"] - 22.0                  # chopsticks' lower chord, just under the crown as in SpaceX's photos
ARM_X = 6.8                                # each closed arm's centreline, either side of the booster
SHIP_ARM_X = 6.2                           # the arms close tighter on the ship, whose pins reach out less than the fins
ARM_HALF = 1.2                             # half-width of an arm's truss; the catch rail runs on its inner top chord
CHORD_UP = 4.2                             # upper chords above the lower chord (a deep truss, as photographed)
RAIL_DZ = 4.7                              # catch rail centre above ARM_Z (0.7 m square)
SLED_H = 0.5                               # the catch sled riding on each rail, what the grid fin lands on
RAIL_TOP = RAIL_DZ + 0.35 + SLED_H         # top of the sleds above ARM_Z
ARM_TIP_Y = -9.0                           # the arms reach this far past the booster's centre
ARMS_CLOSE = (4.5, 1.5)                    # start closing this long before contact, taking this long


def fin_spots():
    """(x, y, x_min, x_max) of each grid fin's centre and how far it reaches across x, in the booster's own frame."""
    out = []
    for d in FIN_ANGLES_DEG:
        a = math.radians(d)
        cx, cy = FIN_R * math.cos(a), FIN_R * math.sin(a)
        tx = abs(math.sin(a)) * FIN_W / 2 + abs(math.cos(a)) * FIN_SPAN / 2
        out.append((cx, cy, cx - tx, cx + tx))
    return out


def catch_base_z(above=0.0):
    """Booster base height when its grid fins rest on the arms' catch sleds, plus `above` metres."""
    return ARM_Z + RAIL_TOP - FIN_LOW + above


def ship_catch_base_z(above=0.0):
    """Ship base height when its catch pins rest on the arms' catch rails, plus `above` metres."""
    return ARM_Z + RAIL_TOP - SHIP_PIN_Z + above


def arm_closure(t, t_catch):
    """0 open .. 1 closed: the arms are closed before the grid fins reach them, then hold."""
    lead, take = ARMS_CLOSE
    return min(1.0, max(0.0, (t - (t_catch - lead)) / take))

# --- Mission timeline (seconds from liftoff, T+). Game assumptions read off the Flight 16 broadcast. -------------------
T_DELUGE = -6.0          # deluge water starts
T_IGNITION = -3.0        # engine start sequence (33 engines light over ~2 s)
T_STAGE_SEP = 160.0      # hot staging (the broadcast's STAGE SEP mark sits between T+2:30 and T+2:47)
T_BOOSTBACK = (168.0, 215.0)
T_LANDING_13 = 372.0     # landing burn starts on 13 engines
T_LANDING_5 = 380.0      # then 5 engines for the last seconds (Ram: "13 engines, then 5")
T_CATCH = 386.0          # booster in the chopsticks (the broadcast shows it held at T+6:31)
T_SECO = 510.0           # ship engines cut off (overlay milestone; game assumption)
T_DOOR = 1700.0          # payload door opens in orbit (deploy began about 29 minutes after liftoff on Flight 16)
T_DEPLOY = 1760.0        # Pez dispenser starts sliding Starlink V3s out (game assumption)
GATEWAY_LINKS = False    # signal beams from the satellites (film dressing). Off: Ram asked for just the deploy, no signals (Dec 23)
# The ship's return, read off the Flight 16 broadcast's clock and engine display (T+ 21:35:27 to 22:31:22).
T_DEORBIT = (77727.0, 77737.0)  # deorbit burn: one Raptor for about 10 seconds
T_ENTRY = 79200.0        # entry interface, about 120 km up (the plasma was already glowing at T+22:07, 91 km up)
T_PLASMA = (79260.0, 79860.0, 80900.0)  # plasma glow starts, peaks (T+22:11), fades (T+22:28)
T_FLIP = 81065.0         # belly flop to vertical as the three sea-level Raptors relight, about 1 km up
FLIP_TAKES = 11.0        # it swings upright, leans past vertical to stop its sideways slide, then stands straight
BELLY_TILT_DEG = 80.0    # the belly-flop fall: long axis 80 degrees off vertical, belly down (game assumption)
T_SHIP_LANDING_3 = 81066.0  # landing burn on 3 sea-level Raptors (T+22:31:06)
T_SHIP_LANDING_2 = 81076.0  # then 2, down into the arms (T+22:31:16)
T_SHIP_CATCH = 81082.0   # catch pins on the chopsticks, engines off (T+22:31:22)

# The ship's path home: (T+ s, metres of its base above the caught height), (T+ s, metres toward the tower from the
# catch point) and (T+ s, tilt off vertical in degrees). Heights follow the broadcast's altitude; the slide past the
# tower and back follows SpaceX's camera under the tower. The numbers between are game assumptions.
RETURN_ABOVE = [(81058, 1530), (81062, 1235), (81066, 900), (81068, 700), (81070, 520), (81072, 355), (81074, 205),
                (81076, 88), (81078, 30), (81080, 6), (81082, 0), (81090, 0)]
RETURN_Y = [(81058, 185), (81066, 150), (81068, 130), (81070, 92), (81072, 48), (81074, 14), (81076, 2), (81078, 0),
            (81090, 0)]
RETURN_TILT = [(81058, 80), (81065, 80), (81067, 62), (81069, 22), (81071, -8), (81073, -14), (81076, 0),
               (81090, 0)]

# Telemetry keyframes (T+ s, km/h) and (T+ s, km). Ascent read off the broadcast (T+18: 252 km/h, 0.5 km;
# T+2:47 ship 6,159 km/h); the rest are game assumptions of the same shape.
STACK_SPEED = [(0, 0), (18, 252), (60, 1550), (100, 3300), (140, 5000), (160, 5700)]
STACK_ALT = [(0, 0), (18, 0.5), (60, 9), (100, 28), (140, 55), (160, 68)]
SHIP_SPEED = STACK_SPEED + [(167, 6159), (250, 9500), (400, 17000), (510, 26515), (600, 26434),
                            (1700, 26500), (77727, 26500), (77737, 26300), (79200, 26900), (79620, 26903),
                            (79836, 26613), (79998, 25905), (80160, 24603), (80430, 20408), (80592, 15406),
                            (80700, 11382), (80862, 3960), (80916, 1653), (80970, 602), (81024, 440), (81046, 400),
                            (81066, 330), (81070, 270), (81076, 130), (81082, 0)]
SHIP_ALT = STACK_ALT + [(200, 95), (300, 130), (400, 150), (510, 165), (600, 182), (1700, 275), (77727, 275),
                        (79200, 120), (79620, 91.4), (79836, 81.6), (79998, 76.3), (80160, 70.3), (80430, 61.7),
                        (80592, 53.5), (80700, 45.7), (80862, 32.5), (80916, 22.6), (80970, 13.3), (81024, 5.5),
                        (81046, 3.0), (81066, 1.0), (81070, 0.6), (81076, 0.25), (81082, 0.1)]
BOOSTER_SPEED = STACK_SPEED + [(168, 5100), (215, 1200), (260, 900), (330, 3300), (372, 1500), (380, 420), (386, 0)]
BOOSTER_ALT = STACK_ALT + [(190, 88), (230, 98), (260, 92), (330, 35), (372, 2.4), (380, 0.35), (386, 0.1)]

# Film: (name, T+ start, T+ end, title for the cut list). Times overlap nothing; the cuts skip the long coasts.
SHOTS = [
    ("deluge", -4.0, -0.5),         # under the pad: the water, then the engines lighting
    ("rise_below", 1.0, 4.0),       # from the trench mouth, tilting up at the 33 engines as the stack climbs
    ("clear_tower", 5.0, 8.5),      # low three-quarter view, the stack clearing the tower
    ("hot_staging", 158.5, 162.5),  # ship engines light while the booster is still firing, then they part
    ("ship_ascent", 163.0, 167.0),  # ship continues on six Raptors after staging
    ("boostback", 172.0, 175.5),    # the booster turns back on 13 engines
    ("landing_burn", 377.0, 381.5), # above the tower: 13 engines, then 5
    ("catch", 382.0, 386.0),        # booster into the chopsticks as they close
    ("ship_orbit", 1696.0, 1704.0), # ship in orbit: payload door opens
    ("pez_deploy", 1759.0, 1783.0), # all 24 Starlink V3s leave the Pez slot one by one and drift off in a line
    ("deorbit_burn", 77729.0, 77734.0),  # tail first, one Raptor fires the deorbit burn
    ("reentry", 79780.0, 79788.0),  # belly first inside the plasma sheath over the Pacific, about 83 km up
    ("reentry_flapcam", 79996.0, 80002.0),  # onboard view past the aft flap, the glow along the belly, 76 km up
    ("ship_flip", 81062.0, 81073.5),  # belly flop, three engines relight about 1 km up, the swing to vertical
    ("ship_landing", 81073.5, 81078.5),  # from the ground: straight down to the open arms, three engines, then two
    ("ship_catch", 81078.5, 81084.0),  # between the arms as they close, catch pins onto the rails
]


def lerp_keys(keys, t):
    if t <= keys[0][0]:
        return keys[0][1]
    for (t0, v0), (t1, v1) in zip(keys, keys[1:]):
        if t <= t1:
            f = (t - t0) / (t1 - t0)
            f = f * f * (3 - 2 * f)            # smooth between keys
            return v0 + (v1 - v0) * f
    return keys[-1][1]


def glide(keys, t):
    """A smooth path through the keys that never stops at one (monotone cubic), for things that move."""
    if t <= keys[0][0]:
        return keys[0][1]
    if t >= keys[-1][0]:
        return keys[-1][1]
    xs, ys = [k[0] for k in keys], [k[1] for k in keys]
    i = max(j for j in range(len(xs) - 1) if xs[j] <= t)
    sl = [(ys[j + 1] - ys[j]) / (xs[j + 1] - xs[j]) for j in range(len(xs) - 1)]

    def slope(j):
        if j == 0 or j == len(xs) - 1:
            return sl[0] if j == 0 else sl[-1]
        a, b = sl[j - 1], sl[j]
        return 0.0 if a * b <= 0 else 2 * a * b / (a + b)
    h = xs[i + 1] - xs[i]
    f = (t - xs[i]) / h
    return ((2 * f ** 3 - 3 * f ** 2 + 1) * ys[i] + (f ** 3 - 2 * f ** 2 + f) * h * slope(i)
            + (3 * f ** 2 - 2 * f ** 3) * ys[i + 1] + (f ** 3 - f ** 2) * h * slope(i + 1))


def booster_engines_lit(t):
    """Indices into booster_layout() (0-2 centre, 3-12 middle ring, 13-32 outer ring) lit at time t."""
    if t < T_IGNITION:
        return []
    if t < T_IGNITION + 2.0:                     # start sequence: centre, then middle, then outer, ~2 s
        n = int(33 * (t - T_IGNITION) / 2.0) + 1
        return list(range(min(33, n)))
    if t < T_STAGE_SEP:
        return list(range(33))
    if t < T_STAGE_SEP + 3.0:                    # hot staging: the booster throttles down to its 3 centre engines
        return [0, 1, 2]
    if T_BOOSTBACK[0] <= t < T_BOOSTBACK[1]:
        return list(range(13))
    if T_LANDING_13 <= t < T_LANDING_5:
        return list(range(13))
    if T_LANDING_5 <= t < T_CATCH:
        return [0, 1, 2, 3, 8]                   # 3 centre + 2 opposite middle-ring engines (game assumption)
    return []


def ship_engines_lit(t):
    """Indices into ship_layout() (0-2 sea level, 3-5 vacuum) lit at time t."""
    if t < T_STAGE_SEP:
        return []
    if t < T_STAGE_SEP + 1.0:
        return [0, 1, 2]
    if t < T_SECO:
        return [0, 1, 2, 3, 4, 5]
    if T_DEORBIT[0] <= t < T_DEORBIT[1]:
        return [0]                               # one sea-level Raptor, as reported for Flight 16
    if T_SHIP_LANDING_3 <= t < T_SHIP_LANDING_2:
        return [0, 1, 2]
    if T_SHIP_LANDING_2 <= t < T_SHIP_CATCH:
        return [0, 1]
    return []


def plasma_heat(t):
    """Brightness of the re-entry plasma, 0 to 1: rises from entry to peak heating, then fades as the ship slows."""
    a, peak, b = T_PLASMA
    if t <= a or t >= b:
        return 0.0
    f = (t - a) / (peak - a) if t < peak else (b - t) / (b - peak)
    return f * f * (3 - 2 * f)


def flip_tilt_deg(t):
    """The ship's long axis off vertical: lying on its belly in the fall, then swung upright and a little past."""
    return glide(RETURN_TILT, t)


def liftoff_height(t):
    """Height of the stack above its rest on the ring, metres (pad shots only)."""
    return 0.0 if t <= 0 else 0.5 * 4.5 * t * t


# --- Pad 2 -------------------------------------------------------------------------------------------------------------
def concrete(name="PadConcrete", c=(0.42, 0.41, 0.39)):
    return ss.mat_metal(name, c, 0.85, 0.0, 0.1)


APRON_Z = 8.0              # grade: the flat concrete apron; the trench floor under the mount is 8 m below it
TRENCH_ANG = math.radians(-40.0)   # the trench runs NW-SE, about 40 degrees off the tower's face (NOAA aerial, Jan 2026)
TRENCH_ENDS = (-50.0, 65.0)        # where each arm's floor ramps back up to grade, along the trench (aerial)
TRENCH_W = (9.0, 13.0)             # half-width at the mount and at the arms' ends (aerial)
MOUNT_HALF = 14.0                  # the launch mount is about 28 m square (aerial)
RING_HOLE = 6.5                    # the deck's round opening


def trench_local(v):
    """World (x, y) to the trench's own frame, where the trench runs along x."""
    c, s = math.cos(-TRENCH_ANG), math.sin(-TRENCH_ANG)
    return (v[0] * c - v[1] * s, v[0] * s + v[1] * c)


def trench_world(v):
    c, s = math.cos(TRENCH_ANG), math.sin(TRENCH_ANG)
    return (v[0] * c - v[1] * s, v[0] * s + v[1] * c)


def trench_floor(x):
    """Trench floor height at x along the trench: flat under the mount, ramping up to grade at both ends."""
    flat = 16.0
    if abs(x) <= flat:
        return 0.0
    end = TRENCH_ENDS[0] if x < 0 else TRENCH_ENDS[1]
    return APRON_Z * min(1.0, (abs(x) - flat) / (abs(end) - flat))


def trench_half_width(x):
    flat = 16.0
    if abs(x) <= flat:
        return TRENCH_W[0]
    end = TRENCH_ENDS[0] if x < 0 else TRENCH_ENDS[1]
    return TRENCH_W[0] + (TRENCH_W[1] - TRENCH_W[0]) * min(1.0, (abs(x) - flat) / (abs(end) - flat))


def _quad(bm, pts):
    vs = [bm.verts.new(p) for p in pts]
    bm.faces.new(vs)


def build_pad2():
    """Pad 2 after the public-domain NOAA aerial of January 2026 (Wikimedia Commons), NASASpaceflight's and Space
    Explored's descriptions (2025) and SpaceX's photos. The ground is a flat concrete apron at grade. The flame trench
    is cut down through it on a NW-SE line about 40 degrees off the tower: some 115 m long and 18 to 26 m wide, with
    vertical walls, its floor 8 m down under the mount and ramping back up to grade at both ends. The launch mount, a
    28 m square steel block with a round opening, 20 clamps and a railing, stands over the trench on two side walls,
    with a sloped concrete berm against its side away from the tower. Under it, the two-sided water-cooled flame
    bucket. Two booster quick disconnects with hoods, their service building, and the horizontal tank farm to the
    north-east."""
    objs = []
    rot = Matrix.Rotation(TRENCH_ANG, 3, "Z")
    x0, x1 = TRENCH_ENDS
    ex, ey, thick = 170.0, 150.0, 3.0              # apron extent in the trench's frame, and its depth above the flats
    xs = [x0 + (x1 - x0) * i / 40 for i in range(41)]
    for ft in (-16.0, 16.0):
        if ft not in xs:
            xs.append(ft)
    xs.sort()

    # Apron with the trench cut into it, built in the trench's frame: two side strips, the end blocks, the walls and
    # the floor.
    con, fl = bmesh.new(), bmesh.new()
    for s in (-1, 1):
        for a, b in zip(xs, xs[1:]):
            wa, wb = trench_half_width(a), trench_half_width(b)
            _quad(con, [(a, s * wa, APRON_Z), (b, s * wb, APRON_Z), (b, s * ey, APRON_Z), (a, s * ey, APRON_Z)])
            fa, fb_ = trench_floor(a), trench_floor(b)
            _quad(fl, [(a, s * wa, fa), (b, s * wb, fb_), (b, s * wb, APRON_Z), (a, s * wa, APRON_Z)])    # wall
    for a, b in zip(xs, xs[1:]):
        wa, wb = trench_half_width(a), trench_half_width(b)
        _quad(fl, [(a, -wa, trench_floor(a)), (b, -wb, trench_floor(b)), (b, wb, trench_floor(b)),
                   (a, wa, trench_floor(a))])
    _quad(con, [(-ex, -ey, APRON_Z), (x0, -ey, APRON_Z), (x0, ey, APRON_Z), (-ex, ey, APRON_Z)])
    _quad(con, [(x1, -ey, APRON_Z), (ex, -ey, APRON_Z), (ex, ey, APRON_Z), (x1, ey, APRON_Z)])
    ss.box(con, (0, -ey - 0.3, APRON_Z - thick / 2), (2 * ex, 0.6, thick))       # the apron's edge, down to the flats
    ss.box(con, (0, ey + 0.3, APRON_Z - thick / 2), (2 * ex, 0.6, thick))
    ss.box(con, (-ex - 0.3, 0, APRON_Z - thick / 2), (0.6, 2 * ey, thick))
    ss.box(con, (ex + 0.3, 0, APRON_Z - thick / 2), (0.6, 2 * ey, thick))
    # The berm: a sloped concrete bank against the mount on the side away from the tower, a short one on the tower
    # side clear of the tower's legs.
    top = MOUNT_H - 3.0
    for s, (bx0, bx1), (tx0, tx1), out in ((-1, (-28.0, 28.0), (-14.0, 14.0), 34.0), (1, (-6.0, 24.0), (0.0, 14.0), 22.0)):
        y_in, y_top, y_out = s * MOUNT_HALF, s * (MOUNT_HALF + 3.0), s * out
        b = [(bx0, y_in, APRON_Z), (bx1, y_in, APRON_Z), (bx1, y_out, APRON_Z), (bx0, y_out, APRON_Z)]
        t = [(tx0, y_in, top), (tx1, y_in, top), (tx1, y_top, top), (tx0, y_top, top)]
        bm2 = bmesh.new()
        vb = [bm2.verts.new(p) for p in b]
        vt = [bm2.verts.new(p) for p in t]
        bm2.faces.new(vt)
        for i in range(4):
            j = (i + 1) % 4
            bm2.faces.new([vb[i], vb[j], vt[j], vt[i]])
        bmesh.ops.recalc_face_normals(bm2, faces=bm2.faces[:])
        bmesh.ops.rotate(bm2, cent=(0, 0, 0), matrix=rot, verts=bm2.verts[:])
        objs.append(ss.new_obj("Berm", bm2, concrete("BermConcrete", (0.56, 0.55, 0.52)), smooth=False))
    for bm_ in (con, fl):
        bmesh.ops.rotate(bm_, cent=(0, 0, 0), matrix=rot, verts=bm_.verts[:])
    wet = bpy.data.materials.get("WetConcrete") or concrete("WetConcrete", (0.32, 0.32, 0.31))
    objs.append(ss.new_obj("Apron", con, wet, smooth=False))
    objs.append(ss.new_obj("Trench", fl, concrete("TrenchConcrete", (0.22, 0.21, 0.20)), smooth=False))

    # Launch mount, in the trench's frame: two steel side walls astride the trench, open at both trench ends.
    st = bmesh.new()
    half, hole, deck, tw = MOUNT_HALF, RING_HOLE, 3.0, TRENCH_W[0]
    mtop = MOUNT_H - deck
    for s in (-1, 1):
        ss.box(st, (0, s * (tw + half) / 2, mtop / 2), (2 * half, half - tw, mtop))
        for x in (-half + 0.4, -half / 2, 0.0, half / 2, half - 0.4):                  # ribs facing the trench
            ss.box(st, (x, s * (tw - 0.2), mtop / 2), (0.6, 0.5, mtop))
        ss.box(st, (s * (half - 0.6), 0, mtop - 1.5), (1.2, 2 * tw, 3.0))              # lintels over the trench
    for s in (-1, 1):
        ss.box(st, (0, s * (half + hole) / 2, mtop + deck / 2), (2 * half, half - hole, deck))
        ss.box(st, (s * (half + hole) / 2, 0, mtop + deck / 2), (half - hole, 2 * hole, deck))
    for (xa, ya), (xb, yb) in (((-half, -half), (half, -half)), ((half, -half), (half, half)),
                               ((half, half), (-half, half)), ((-half, half), (-half, -half))):
        ss.beam(st, (xa, ya, MOUNT_H + 1.1), (xb, yb, MOUNT_H + 1.1), 0.1)               # deck railing
    bmesh.ops.rotate(st, cent=(0, 0, 0), matrix=rot, verts=st.verts[:])
    # The ring round the opening, closed on its inner face and left open in the middle: capping its ends would lay
    # two steel discs across the opening and hide the booster's engines from below. Its underside hangs a little
    # below the deck's, so the two faces don't lie in one plane (in one plane they shade each other black).
    lip = mtop - 0.3
    ss.lathe(st, [(hole, lip), (hole * 1.45, lip), (hole * 1.45, MOUNT_H - 0.01), (hole, MOUNT_H - 0.01),
                  (hole, lip)], (0, 0, 0), 64)
    for i in range(20):
        a = 2 * math.pi * i / 20
        r = hole - 0.7                                    # clamp arms reach in from the rim to the booster's skirt
        ss.box(st, (r * math.cos(a), r * math.sin(a), MOUNT_H + 0.5), (2.0, 0.5, 1.0), Matrix.Rotation(a, 3, "Z"))
    # Two booster quick disconnects on the far side from the tower: hoods with a plate to the booster.
    gse = trench_world((2.0, -50.0))
    for sx in (-1, 1):
        x = sx * 3.2
        ss.box(st, (x, -10.2, MOUNT_H + 2.2), (3.6, 3.4, 4.4))                   # hood
        ss.box(st, (x * 0.8, -7.0, MOUNT_H + 1.2), (2.2, 2.6, 2.0))             # QD plate carrier
        ss.beam(st, (x, -12.0, MOUNT_H - 1.0), (gse[0] + x, gse[1] + 5.0, APRON_Z + 6.0), 0.9)
    ss.box(st, (gse[0], gse[1], APRON_Z + 6.0), (18.0, 10.0, 12.0))             # GSE service building
    objs.append(ss.new_obj("MountSteel", st, ss.mat_metal("RingSteel", (0.42, 0.42, 0.43), 0.45, 0.8), smooth=False))

    # The flame bucket on the trench floor: a steel-clad ridge under the opening that splits the exhaust both ways.
    fb = bmesh.new()
    ridge, foot, wid = 6.0, 12.0, tw
    vs = [fb.verts.new(v) for v in ((-foot, -wid, 0.5), (foot, -wid, 0.5), (0, -wid, ridge),
                                    (-foot, wid, 0.5), (foot, wid, 0.5), (0, wid, ridge))]
    for f in ((0, 2, 1), (3, 4, 5), (0, 3, 5, 2), (2, 5, 4, 1), (0, 1, 4, 3)):
        fb.faces.new([vs[i] for i in f])
    bmesh.ops.recalc_face_normals(fb, faces=fb.faces[:])
    bmesh.ops.rotate(fb, cent=(0, 0, 0), matrix=rot, verts=fb.verts[:])
    objs.append(ss.new_obj("FlameBucket", fb, ss.mat_metal("BucketSteel", (0.32, 0.31, 0.3), 0.45, 0.8),
                           smooth=False))

    # Tank farm: rows of horizontal tanks north-east of the pad (aerial).
    tk = bmesh.new()
    for row in range(3):
        for k in range(7):
            x, y = 85.0 + 7.0 * k, 55.0 + 30.0 * row
            m = Matrix.Translation((x, y, APRON_Z + 3.2)) @ Matrix.Rotation(math.pi / 2, 4, "X")
            bm2 = bmesh.new()
            ss.lathe(bm2, [(2.6, -12.0), (2.6, 12.0)], (0, 0, 0), 24, cap_bottom=True, cap_top=True)
            bmesh.ops.transform(bm2, matrix=m, verts=bm2.verts[:])
            me = bpy.data.meshes.new("tmp")
            bm2.to_mesh(me)
            bm2.free()
            tk.from_mesh(me)
            bpy.data.meshes.remove(me)
    objs.append(ss.new_obj("TankFarm", tk, ss.mat_metal("TankWhite", (0.78, 0.78, 0.76), 0.35, 0.3)))
    return objs


def pad_ground():
    """The flats, lagoons, beach and Gulf around the pad out to the horizon (flight16_sky.mat_coast), lowered to sit
    just under the apron's grade, so the ground reads the same from the launch cameras and from above."""
    for ob in ss.build_ground(wet=0.5):        # damp, not flooded: puddles, not a mirror
        if ob.name.startswith("Pad") or ob.name.startswith("Sea"):
            bpy.data.objects.remove(ob)          # the apron in build_pad2 is the pad's surface; the Gulf is in the coast
        elif ob.name.startswith("Land"):
            # The flats, as a frame around the apron: a whole plane at this height would cut across the trench.
            mat, z = sky.mat_coast(), ob.location.z + APRON_Z - 1.5
            bpy.data.objects.remove(ob)
            bm = bmesh.new()
            outer, inner = 60000.0, 100.0        # out to the horizon seen from the ship's landing approach
            for (xa, xb, ya, yb) in ((-outer, outer, inner, outer), (-outer, outer, -outer, -inner),
                                     (-outer, -inner, -inner, inner), (inner, outer, -inner, inner)):
                _quad(bm, [(xa, ya, z), (xb, ya, z), (xb, yb, z), (xa, yb, z)])
            ss.new_obj("Land", bm, mat, smooth=False)
        else:
            ob.location.z += APRON_Z - (0.0 if ob.name.startswith("Site") else 1.5)


# --- Tower, chopsticks, quick disconnect ------------------------------------------------------------------------------
def build_tower2(lights=True):
    """Pad 2 tower after SpaceX's Booster 23 photos: four thick pale round legs; every face braced in a zigzag at
    about 45 degrees, one diagonal per 6 m bay between girders; inside, plan bracing, a platform every other bay,
    stair flights with handrails lit warm, and pipe runs up the pad face; on top, the enclosed crown house with
    ribbed walls, a railing and the mast; rails on the pad face for the carriage; the elevator column behind."""
    tx, ty = TOWER["pos"]
    w, h = TOWER["w"], TOWER["h"]
    hw = w / 2
    corners = [(tx - hw, ty - hw), (tx + hw, ty - hw), (tx + hw, ty + hw), (tx - hw, ty + hw)]
    legs, st, stair, crown, glow = (bmesh.new() for _ in range(5))
    for (x, y) in corners:
        ss.lathe(legs, [(1.0, 0.0), (1.0, h)], (x, y, 0.0), 24, cap_top=True)
    z, k = 0.0, 0
    while z < h - 0.1:
        z1 = min(h, z + TOWER_MODULE)
        for i in range(4):
            (x0, y0), (x1, y1) = corners[i], corners[(i + 1) % 4]
            ss.beam(st, (x0, y0, z1), (x1, y1, z1), 0.55)                      # girder
            a, b = ((x0, y0), (x1, y1)) if (k + i) % 2 else ((x1, y1), (x0, y0))
            ss.beam(st, (*a, z + 0.3), (*b, z1 - 0.3), 0.5)                    # zigzag diagonal
        ss.beam(st, (*corners[0], z1), (*corners[2], z1), 0.3)                  # plan bracing
        if k % 2 == 0:
            ss.box(st, (tx, ty, z1 - 0.1), (w - 2.2, w - 2.2, 0.15))           # grated platform
        # Stair flight with its handrail, switching back from bay to bay, and a work light every other bay.
        sx0, sx1 = (tx - hw + 2.0, tx + hw - 2.0) if k % 2 else (tx + hw - 2.0, tx - hw + 2.0)
        for dy, dz, wd in ((-0.6, 0.0, 0.35), (0.6, 0.0, 0.35), (-0.6, 1.0, 0.12), (0.6, 1.0, 0.12)):
            ss.beam(stair, (sx0, ty - 2.5 + dy, z + 0.3 + dz), (sx1, ty - 2.5 + dy, z1 - 0.3 + dz), wd)
        if k % 2:
            ss.box(glow, (tx, ty - 2.5, z1 - 0.5), (0.5, 0.5, 0.25))
        z, k = z1, k + 1
    for dx in (-2.2, -1.4, 1.6):                                               # pipe runs up the pad face
        ss.lathe(st, [(0.22, 0.0), (0.22, h)], (tx + dx, ty - hw + 0.9, 0.0), 10)
    # Crown house: ribbed walls a little proud of the legs, a railing round the roof, and the mast.
    cw = w + 1.2
    ss.box(crown, (tx, ty, h + CROWN_H / 2), (cw, cw, CROWN_H))
    for i in range(4):
        (x0, y0), (x1, y1) = corners[i], corners[(i + 1) % 4]
        n = 14
        for j in range(n + 1):
            f = j / n
            x, y = x0 + (x1 - x0) * f, y0 + (y1 - y0) * f
            ox, oy = (x - tx) / hw * 0.65, (y - ty) / hw * 0.65
            ss.box(crown, (x + ox, y + oy, h + CROWN_H / 2), (0.18, 0.18, CROWN_H - 0.4))
        ss.beam(st, (x0 * 1.0, y0, h + CROWN_H + 1.1), (x1, y1, h + CROWN_H + 1.1), 0.1)
    for (x, y) in corners:
        ss.beam(st, (x, y, h + CROWN_H), (x, y, h + CROWN_H + 1.2), 0.12)
    ss.box(st, (tx, ty - hw - 1.2, h - 0.3), (w + 1.2, 2.4, 0.5))                  # ledge under the crown, pad side
    ss.beam(st, (tx + 3, ty + 3, h + CROWN_H), (tx + 3, ty + 3, h + CROWN_H + 14.0), 0.45)
    for s in (-1, 1):
        ss.box(st, (tx + s * 3.2, ty - hw - 0.6, h / 2), (0.7, 0.5, h))         # carriage rails, pad face
    ss.box(st, (tx, ty + hw + 2.4, h / 2), (4.2, 3.4, h))                       # elevator column, back face
    objs = [ss.new_obj("Tower", st, ss.mat_metal("TowerBrace", TOWER_BRACE, 0.45, 0.7), smooth=False),
            ss.new_obj("TowerLegs", legs, ss.mat_metal("TowerLegs", (0.82, 0.82, 0.83), 0.35, 0.2)),
            ss.new_obj("TowerStairs", stair, ss.mat_metal("StairSteel", (0.75, 0.45, 0.16), 0.5, 0.5), smooth=False),
            ss.new_obj("TowerCrown", crown, ss.mat_metal("CrownCladding", (0.5, 0.49, 0.47), 0.6, 0.5), smooth=False),
            ss.new_obj("TowerGlow", glow, ss.mat_emit("StairLight", (1.0, 0.7, 0.35), 30), False)]
    if lights:
        lb, rb = bmesh.new(), bmesh.new()
        for zl in range(20, int(h) - 5, 30):
            for (x, y) in corners:
                ss.box(lb, (x, y - 1.1, zl), (0.5, 0.3, 0.3))
        for zb in range(40, int(h), 40):
            for (x, y) in corners:
                ss.box(rb, (x + 1.1, y, zb), (0.4, 0.4, 0.4))
        objs.append(ss.new_obj("TowerLights", lb, ss.mat_emit("WorkLight", (1.0, 0.95, 0.85), 8), False))
        objs.append(ss.new_obj("Beacons", rb, ss.mat_emit("Beacon", (1.0, 0.05, 0.02), 20), False))
    return objs


def box_truss(bm, root, d, L, half, top, drop, n, chord=0.55, web=0.28):
    """A Pratt box truss along d from root: four chords (two at the bottom, two at `top`), a vertical and a diagonal
    on each side face per panel, and cross-bracing top and bottom. The bottom chords sit `drop(f)` below root at
    distance f along the arm, so the truss can be deep at the root and shallow at the tip, as in SpaceX's photos.
    Returns the (bottom-in, bottom-out, top-in, top-out) points of every panel."""
    side = Vector((d.y, -d.x, 0.0)).normalized()
    up = Vector((0, 0, 1))
    pts = []
    for k in range(n + 1):
        f = L * k / n
        base = root + d * f
        lo = base - up * drop(f)
        pts.append((lo + side * half, lo - side * half, base + up * top + side * half, base + up * top - side * half))
    for k, (bi, bo, ti, to) in enumerate(pts):
        ss.beam(bm, bi, ti, web * 1.2)                                         # verticals
        ss.beam(bm, bo, to, web * 1.2)
        ss.beam(bm, ti, to, web)
        ss.beam(bm, bi, bo, web)
        if k:
            pbi, pbo, pti, pto = pts[k - 1]
            for a, b in ((pbi, bi), (pbo, bo), (pti, ti), (pto, to)):
                ss.beam(bm, a, b, chord)                                       # chords
            ss.beam(bm, pti, bi, web)                                          # Pratt diagonals, both faces
            ss.beam(bm, pto, bo, web)
            ss.beam(bm, pti, to, web * 0.7)                                    # top and bottom cross-bracing
            ss.beam(bm, pbi, bo, web * 0.7)
    return pts


def build_chopsticks(arm_z, closure, arm_x=ARM_X):
    """Carriage wrapping the tower at arm_z and Pad 2's two chopsticks, open (closure 0) to closed (1).
    Each arm is a triangular truss: one lower chord, two upper chords and a zigzag web, with a long brace down to
    the carriage. The orange catch rail runs on the inner upper chord with a single catch sled where the grid fin
    lands, and a telescopic pusher reaches in to steady the booster (NSF, Aug 2025)."""
    tx, ty = TOWER["pos"]
    w = TOWER["w"]
    hw = w / 2
    st, rail, sled = bmesh.new(), bmesh.new(), bmesh.new()
    # Carriage: an open steel frame wrapping the tower, from the braces' feet up to the arms' top chords.
    z0, z1 = arm_z - 14.0, arm_z + CHORD_UP + 1.0
    fx, fy0, fy1 = hw + 1.8, ty - hw - 2.4, ty + hw + 1.0
    frame = [(tx - fx, fy0), (tx + fx, fy0), (tx + fx, fy1), (tx - fx, fy1)]
    for (x, y) in frame:
        ss.beam(st, (x, y, z0), (x, y, z1), 0.9)
    for zz in (z0, (z0 + z1) / 2, z1):
        for i in range(4):
            ss.beam(st, (*frame[i], zz), (*frame[(i + 1) % 4], zz), 0.7)
    for i in range(4):
        ss.beam(st, (*frame[i], z0), (*frame[(i + 1) % 4], (z0 + z1) / 2), 0.4)
        ss.beam(st, (*frame[(i + 1) % 4], (z0 + z1) / 2), (*frame[i], z1), 0.4)
    open_a = math.radians(32.0 * (1.0 - closure))
    root_y = ty - hw - 2.6
    L = root_y - ARM_TIP_Y
    fins = fin_spots()
    for s in (-1, 1):
        root = Vector((tx + s * arm_x, root_y, arm_z))
        d = Vector((s * math.sin(open_a), -math.cos(open_a), 0.0))
        inward = Vector((d.y, -d.x, 0.0)) * s                                    # toward the other arm
        lo = root
        up_in = root + inward * ARM_HALF + Vector((0, 0, CHORD_UP))
        # Deep at the root, shallow from mid-arm out to the tip, as the arms look in the Booster 23 photos.
        box_truss(st, root, d, L, ARM_HALF, CHORD_UP, lambda f: 5.0 * max(0.0, 1.0 - f / (0.45 * L)) ** 1.3, 12)
        # The long braces under each arm, from the carriage's foot out along the arm, and a gusset between them.
        foot = Vector((tx + s * arm_x, root_y + 0.6, arm_z - 13.5))
        for off in (-ARM_HALF, ARM_HALF):
            o = inward * off
            ss.beam(st, foot + o, lo + o + d * (L * 0.5), 0.9)
            ss.beam(st, foot + o + Vector((0, 0, 5.0)), lo + o + d * (L * 0.25) + Vector((0, 0, -2.4)), 0.5)
        ss.beam(st, foot + Vector((0, 0, 2.5)), lo + d * (L * 0.36) + Vector((0, 0, -1.2)), 0.4)
        # A frame at the tip, where the catch rail ends.
        tip = lo + d * L
        ss.box(st, tip + Vector((0, 0, CHORD_UP / 2)), (0.5, 0.5, CHORD_UP + 0.6))
        # Catch rail on the inner top chord, and the sled under the grid fin on this side.
        r0, r1 = up_in + d * 4.0 + Vector((0, 0, RAIL_DZ - CHORD_UP)), up_in + d * (L - 1.0) + \
            Vector((0, 0, RAIL_DZ - CHORD_UP))
        ss.beam(rail, r0, r1, 0.7)
        fy = min((f for f in fins if (f[0] > 0) == (s > 0)), key=lambda f: -abs(f[0]), default=None)
        fy = fy[1] if fy else 0.0
        along = (root_y - fy) / max(0.2, math.cos(open_a))
        p = up_in + d * along + Vector((0, 0, RAIL_DZ - CHORD_UP + 0.35 + SLED_H / 2))
        ss.box(sled, p, (1.1, 2.8, SLED_H), Matrix.Rotation(math.atan2(d.y, d.x) - math.pi / 2, 3, "Z"))
        # Telescopic pusher beside the booster's widest point, out when the arms are shut.
        pb = up_in + d * (root_y + 1.5) + Vector((0, 0, -1.6))
        ss.beam(st, pb, pb + inward * (0.4 + max(0.0, arm_x - ARM_HALF - HULL_R - 0.5) * closure), 0.45)
    steel = ss.mat_metal("TowerSteel", TOWER_STEEL, 0.45, 0.8)
    return [ss.new_obj("Chopsticks", st, steel, smooth=False),
            ss.new_obj("CatchRails", rail, ss.mat_metal("CatchRail", (0.75, 0.38, 0.12), 0.55, 0.2), smooth=False),
            ss.new_obj("CatchSleds", sled, ss.mat_metal("CatchSled", (0.55, 0.55, 0.56), 0.35, 0.8), smooth=False)]


def build_ship_qd(swung_in=1.0):
    """Ship quick disconnect arm, a separate arm on Pad 2 (NSF): a box truss from the tower's pad face toward the
    ship's lower barrel, its first half carrying the valve and control housing, a long brace under it to the tower,
    and the QD plate hanging from the tip onto the ship. swung_in 1 = mated, 0 = swung back along the tower."""
    tx, ty = TOWER["pos"]
    hw = TOWER["w"] / 2
    z = REST_Z + BOOSTER_H + 12.0                    # ship QD on the ship's lower barrel, below the chopsticks
    za = z + 3.5                                     # the arm runs a little above the plate it carries
    st = bmesh.new()
    root = Vector((tx - hw + 1.6, ty - hw - 0.8, za))
    mated = Vector((0.0, HULL_R + 1.6, za)) - root  # tip just off the ship's skin on the tower side
    d = mated.normalized()
    d.rotate(Matrix.Rotation(math.radians(-75.0 * (1.0 - swung_in)), 3, "Z"))   # swung back along the tower face
    L = mated.length
    box_truss(st, root, d, L, 1.3, 2.8, lambda f: 1.5 * max(0.0, 1.0 - f / (0.4 * L)), 8, 0.45, 0.22)
    tip = root + d * L
    ss.beam(st, tip, tip + Vector((0, 0, -3.0)), 0.6)                            # hanger
    ss.box(st, tip + d * 0.6 + Vector((0, 0, -3.6)), (3.0, 1.0, 3.2),
           Matrix.Rotation(math.atan2(d.y, d.x) + math.pi / 2, 3, "Z"))         # QD plate against the ship
    yaw = Matrix.Rotation(math.atan2(d.y, d.x), 3, "Z")
    ss.box(st, root + d * (L * 0.24) + Vector((0, 0, 1.4)), (L * 0.4, 2.8, 3.6), yaw)   # valve and control housing
    ss.beam(st, root + Vector((0, 0, -13.0)), root + d * (L * 0.55) + Vector((0, 0, -0.6)), 0.8)
    ss.beam(st, root + Vector((0, 0, -7.0)), root + d * (L * 0.3) + Vector((0, 0, -1.2)), 0.5)
    return [ss.new_obj("ShipQD", st, ss.mat_metal("TowerSteel", TOWER_STEEL, 0.45, 0.8), smooth=False)]


# --- Deluge -------------------------------------------------------------------------------------------------------------
def mat_water():
    m = bpy.data.materials.get("DelugeWater") or bpy.data.materials.new("DelugeWater")
    nt, out = ss._nodes(m)
    b = nt.nodes.new("ShaderNodeBsdfPrincipled")
    b.inputs["Base Color"].default_value = (0.86, 0.92, 0.98, 1)
    b.inputs["Roughness"].default_value = 0.25
    b.inputs["IOR"].default_value = 1.33        # white water: no refraction, which costs a lot of samples for little
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.4
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lw.outputs["Facing"], mix.inputs["Fac"])
    nt.links.new(b.outputs["BSDF"], mix.inputs[1])
    nt.links.new(tr.outputs["BSDF"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    ss.setp(m, "blend_method", "BLEND")
    return m


def bucket_z(x):
    """Height of the flame bucket's surface at x (its ridge runs along Y under the mount)."""
    return max(0.5, 6.0 - 5.5 * abs(x) / 12.0)


def build_deluge(seed=7):
    """Water jets fired up from the flame bucket's ridge and halves and inward from the mount's plate (each a thin
    spray cone), and a mist volume.
    Returns (jets root, mist objects); the film scales the jets with the flow and grows the mist."""
    rnd = random.Random(seed)
    jets = bmesh.new()
    for i in range(70):                                   # plate nozzles, fanning up toward the engines
        x, y = rnd.uniform(-7.0, 7.0), rnd.uniform(-4.6, 4.6)
        z0 = bucket_z(x) + 0.1
        h = rnd.uniform(0.75, 1.0) * (MOUNT_H - 3.0 - z0)
        lean = Vector((-x, y, 0)) * rnd.uniform(0.02, 0.06)
        base, tip = Vector((x, y, z0)), Vector((x, y, z0 + h)) + lean
        ss.lathe(jets, [(0.04, 0.0), (0.12, h * 0.5), (0.32, h)], (0, 0, 0), 8)
        last = len(jets.verts)
        vs = jets.verts[:][last - 24:]
        bmesh.ops.translate(jets, verts=vs, vec=base)
        tilt = (tip - base).normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()
        bmesh.ops.transform(jets, matrix=tilt, verts=vs, space=Matrix.Translation(-base))
    for i in range(48):                                   # ring nozzles spraying inward and up
        a = 2 * math.pi * i / 48
        base = Vector((7.2 * math.cos(a), 7.2 * math.sin(a), MOUNT_H + 0.3))
        tip = Vector((5.4 * math.cos(a), 5.4 * math.sin(a), MOUNT_H + 4.5))
        ss.beam(jets, base, tip, 0.18)
    jets_ob = ss.new_obj("DelugeJets", jets, mat_water(), smooth=True)
    jets_ob.rotation_euler.z = TRENCH_ANG                 # the bucket's ridge lies across the trench
    mist = []
    mat = ss.mat_volume("DelugeMist", 0.03, (0.95, 0.97, 1.0), scale=0.12, anisotropy=0.5)
    for i, (z, r) in enumerate(((10.0, 7.0),)):
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=8, radius=1.0)
        ob = ss.new_obj(f"Mist{i}", bm, mat, False)
        ob.location = (0, 0, z)
        ob.scale = (r, r, r * 0.6)
        mist.append(ob)
    return jets_ob, mist


def build_trench_steam(seed=11, pad_ring=True, trench_from=20.0):
    """Steam pouring out both ways along the flame trench and rolling up around the pad."""
    rnd = random.Random(seed)
    mat = ss.mat_volume("Steam", 0.4, (0.97, 0.97, 0.98), scale=0.05, anisotropy=0.3,
                        emission=((1.0, 0.55, 0.25), 0.02))
    out = []
    for i in range(16):
        x = (1 if i % 2 == 0 else -1) * (trench_from + 9.0 * (i // 2) * 1.6 + rnd.uniform(-3, 3))
        rr = 9.0 + 0.9 * i + rnd.uniform(-2, 3)
        wx, wy = trench_world((x, rnd.uniform(-4, 4)))
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=8, radius=1.0)
        ob = ss.new_obj(f"Trench{i}", bm, mat, False)
        ob["full"] = (wx, wy, trench_floor(x) + rr * 0.55, rr * 1.4, rr * 1.2, rr * 0.9, i)
        out.append(ob)
    for i in range(10 if pad_ring else 0):
        a = rnd.uniform(0, 2 * math.pi)
        rr = rnd.uniform(14, 26)
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=8, radius=1.0)
        ob = ss.new_obj(f"PadSteam{i}", bm, mat, False)
        d = rnd.uniform(25, 45)
        ob["full"] = (d * math.cos(a), d * math.sin(a), APRON_Z + rr * 0.5, rr * 1.3, rr * 1.3, rr * 0.8, i + 4)
        out.append(ob)
    return out


# --- Vehicles with switchable plumes ------------------------------------------------------------------------------------
def tint_methalox():
    """Methane-oxygen exhaust in daylight, as in SpaceX's Booster 23 photos: white-yellow at the bells, then a
    translucent pink-violet column rather than a sooty orange one."""
    for name in ("PlumeVolume", "ShipPlumeVolume"):
        m = bpy.data.materials.get(name)
        if not m or m.get("methalox"):
            continue
        for n in m.node_tree.nodes:
            if n.type == "VALTORGB":
                for e in n.color_ramp.elements:
                    p = e.position
                    if p < 0.2:
                        e.color = (0.32, 0.12, 0.38, 1)
                    elif p < 0.55:
                        e.color = (0.85, 0.35, 0.62, 1)
                    elif p < 0.9:
                        e.color = (1.0, 0.72, 0.62, 1)
                    else:
                        e.color = (1.0, 0.80, 0.78, 1)
        m["methalox"] = True
    m = bpy.data.materials.get("ShipPlumeVolumeAir")          # the ship's landing flame: white, then violet and pink
    if m and not m.get("methalox"):
        for n in m.node_tree.nodes:
            if n.type == "VALTORGB":
                for e, c in zip(n.color_ramp.elements, ((0.85, 0.30, 0.38), (0.78, 0.36, 0.80), (0.55, 0.42, 1.0),
                                                        (0.92, 0.88, 1.0))):
                    e.color = (*c, 1)
        m["methalox"] = True


class Stack:
    """Booster and ship under their own roots, each with plume sets that the film switches per frame."""

    def __init__(self, sea_level=True, booster_len=60.0, ship_len=40.0, light_scale=1.0, ship_sea_level=None,
                 fwd_fold=0.0):
        self.root = bpy.data.objects.new("Stack", None)
        bpy.context.collection.objects.link(self.root)
        self.booster_root = bpy.data.objects.new("BoosterRoot", None)
        self.ship_root = bpy.data.objects.new("ShipRoot", None)
        for o in (self.booster_root, self.ship_root):
            bpy.context.collection.objects.link(o)
            o.parent = self.root
        ss.build_booster(base=(0, 0, 0), fin_angles_deg=FIN_ANGLES_DEG).parent = self.booster_root
        ss.build_ship(base=(0, 0, 0), fwd_fold_deg=fwd_fold).parent = self.ship_root
        self.ship_root.location = (0, 0, BOOSTER_H)
        lay = ss.booster_layout()
        self.booster_sets = {}
        for key, idx in (("33", list(range(33))), ("13", list(range(13))), ("5", [0, 1, 2, 3, 8]),
                         ("3", [0, 1, 2])):
            eng = [lay[i] for i in idx]
            objs = ss.build_plume((0, 0, 0), eng, booster_len if key == "33" else booster_len * 0.8,
                                  1.0 if key == "33" else 0.7, sea_level)
            for o in objs:
                o.parent = self.booster_root
                if o.type == "LIGHT":
                    o.data.energy *= light_scale
            self.booster_sets[key] = objs
        sl = [e for e in ss.ship_layout()]
        self.ship_sets = {}
        ship_sl = sea_level if ship_sea_level is None else ship_sea_level
        for key, idx in (("1", [0]), ("2", [0, 1]), ("3", [0, 1, 2]), ("6", list(range(6))), ("v3", [3, 4, 5])):
            eng = [sl[i] for i in idx]
            objs = ss.build_ship_plume((0, 0, 0), eng, ship_len, 0.8, sea_level=ship_sl and key != "v3")
            for o in objs:
                o.parent = self.ship_root
                if o.type == "LIGHT":
                    o.data.energy *= light_scale
            self.ship_sets[key] = objs
        tint_methalox()
        self.show(None, None)

    @staticmethod
    def _set(objs, on, grow=1.0):
        for o in objs:
            o.hide_render = not on
            if on and o.type != "LIGHT":
                o.scale = (1.0, 1.0, max(0.05, grow))

    def show(self, booster_key, ship_key, grow=1.0):
        for k, objs in self.booster_sets.items():
            self._set(objs, k == booster_key, grow)
        for k, objs in self.ship_sets.items():
            self._set(objs, k == ship_key, 1.0)


def booster_key(t):
    n = len(booster_engines_lit(t))
    return {0: None, 3: "3", 5: "5", 13: "13", 33: "33"}.get(n, "33" if n > 13 else ("13" if n > 5 else "3"))


def ship_key(t):
    lit = ship_engines_lit(t)
    if lit == [3, 4, 5]:
        return "v3"
    return {0: None, 1: "1", 2: "2", 3: "3", 6: "6"}[len(lit)]


def hide_booster(stack):
    for o in [stack.booster_root] + list(stack.booster_root.children_recursive):
        o.hide_render = True


def hide_ship(stack):
    for o in [stack.ship_root] + list(stack.ship_root.children_recursive):
        o.hide_render = True


# --- Shots ------------------------------------------------------------------------------------------------------------
def pad_set(arm_z=None, closure=0.0, qd=1.0, sun=sky.PAD_SUN, clouds=False):
    sky.pad_world(*sun, clouds=clouds)
    pad_ground()
    build_pad2()
    build_tower2()
    arms = build_chopsticks(arm_z if arm_z else ARM_Z, closure)
    ship_qd = build_ship_qd(qd) if qd is not None else []
    return arms, ship_qd


EXPOSURE = {"deluge": -1.2, "rise_below": -1.6, "hot_staging": -0.2, "boostback": -0.2,
            "ship_orbit": -0.1, "pez_deploy": -0.1, "deorbit_burn": -0.2, "reentry": -0.6, "reentry_flapcam": 0.0,
            "ship_flip": -0.3, "ship_landing": -0.3, "ship_catch": -0.3}


def track(pos, target, lens, fstop=0.0):
    cam = ss.camera(pos, target, lens, fstop)
    cam.data.clip_end = 1.0e7                         # the Earth is 70-100 km below in the high shots
    return cam


def use_gpu(sc):
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("METAL", "OPTIX", "CUDA", "HIP"):
        try:
            prefs.compute_device_type = kind
            break
        except TypeError:
            continue
    prefs.get_devices()
    for d in prefs.devices:
        d.use = d.type != "CPU"       # GPU alone: sharing frames with the CPU crashed Cycles' light sampling (5.3.1)
    sc.device = "GPU"


def film(out: Path, res, samples, fps, only=None, gpu=False, oidn=False, step=1):
    meta = []
    for name, t0, t1 in SHOTS:
        if only and name not in only:
            continue
        ss.clear()
        builder = SHOT_BUILDERS[name]
        pose = builder()
        ss.setup_render(res, samples)
        bpy.context.scene.view_settings.exposure = EXPOSURE.get(name, -0.4)
        sc = bpy.context.scene.cycles
        ss.setp(sc, "volume_step_rate", 12.0 if not gpu else 4.0)
        ss.setp(sc, "volume_max_steps", 256)
        if not gpu:                                   # CPU: fewer bounces, the temporal denoise covers the noise
            sc.max_bounces, sc.diffuse_bounces, sc.glossy_bounces = 4, 2, 2
            sc.transmission_bounces, sc.transparent_max_bounces, sc.volume_bounces = 2, 6, 0
        if gpu:
            use_gpu(sc)
        if oidn:
            sc.use_denoising = True
            sc.denoiser = "OPENIMAGEDENOISE"
        d = out / name
        d.mkdir(parents=True, exist_ok=True)
        n = int(round((t1 - t0) * fps))
        frames = []
        for f in range(0, n, step):
            t = t0 + f / fps
            pose(t)
            path = d / f"{f + 1:04d}.png"
            frames.append(telemetry(t) | {"file": path.name})
            if path.exists():
                continue
            bpy.context.scene.render.filepath = str(path.resolve())
            bpy.ops.render.render(write_still=True)
            print(f"= {path}", flush=True)
        (d / "telemetry.json").write_text(json.dumps(frames, indent=1))
        meta.append(name)
    order = [s[0] for s in SHOTS if (not only or s[0] in only)]
    (out / "shots.json").write_text(json.dumps({"order": order, "fps": fps}, indent=1))


def telemetry(t):
    stage = t >= T_STAGE_SEP
    return {
        "t": round(t, 3),
        "booster_lit": booster_engines_lit(t),
        "ship_lit": ship_engines_lit(t),
        "booster_speed": round(lerp_keys(BOOSTER_SPEED, t) if stage else lerp_keys(STACK_SPEED, max(0, t))),
        "booster_alt": round(lerp_keys(BOOSTER_ALT, t) if stage else lerp_keys(STACK_ALT, max(0, t)), 1),
        "ship_speed": round(lerp_keys(SHIP_SPEED, max(0, t))),
        "ship_alt": round(lerp_keys(SHIP_ALT, max(0, t)), 1),
    }


def _noise_w(t, speed_steam=0.15, speed_plume=1.5):
    for name, speed in (("Steam", speed_steam), ("PlumeVolume", speed_plume), ("ShipPlumeVolume", speed_plume),
                        ("ShipPlumeVolumeAir", 4.0),
                        ("DelugeMist", 0.4)):
        m = bpy.data.materials.get(name)
        if m and "noise_node" in m:
            m.node_tree.nodes[m["noise_node"]].inputs["W"].default_value = t * speed


def _grow_steam(objs, t, start):
    for o in objs:
        x, y, z, sx, sy, sz, i = o["full"]
        k = min(1.0, max(0.0, (t - start - 0.12 * i) / 3.0))
        o.hide_render = k <= 0.01
        o.location = (x * (0.85 + 0.15 * k), y * (0.85 + 0.15 * k), z * k + 0.4 * max(0.0, t - start))
        o.scale = (sx * max(k, 0.05), sy * max(k, 0.05), sz * max(k, 0.05))


def _deluge_flow(jets, mist, t):
    flow = min(1.0, max(0.0, (t - T_DELUGE) / 1.5))
    jets.hide_render = flow <= 0.01
    jets.scale = (1.0, 1.0, max(0.05, flow))
    for i, m in enumerate(mist):
        m.hide_render = flow <= 0.01
        k = 0.3 + 0.7 * flow + 0.25 * max(0.0, t - T_IGNITION)
        base = 7.0
        m.scale = (base * k, base * k, base * 0.6 * k)


def shot_deluge():
    pad_set(qd=1.0)
    stack = Stack(booster_len=14.0, light_scale=0.08)   # the plume strikes the deluge plate under the ring
    stack.root.location = (0, 0, REST_Z)
    jets, mist = build_deluge()
    steam = []
    for (x, y, z, e) in ((5.5, 5.5, 14.0, 3000.0), (-5.5, -5.5, 14.0, 3000.0), (14.0, 0.0, 6.0, 5000.0)):
        L = bpy.data.objects.new("Flood", bpy.data.lights.new("Flood", "AREA"))
        L.data.energy, L.data.size, L.data.color = e, 3.0, (0.95, 0.97, 1.0)
        L.location = (x, y, z)
        L.rotation_euler = (Vector((0, 0, 5.0)) - Vector((x, y, z))).to_track_quat("-Z", "Y").to_euler()
        bpy.context.collection.objects.link(L)             # pad floodlights under the mount
    # Lamps in the mount's round opening, shining up at the engines and the bore: without them the opening, the
    # booster's base and its bells show as a black hole above the water until the engines light.
    for (x, y, e, rot) in ((0.0, 0.0, 9000.0, 0.0), (3.5, 0.0, 2500.0, 0.6), (-3.5, 0.0, 2500.0, -0.6)):
        L = bpy.data.objects.new("BoreLamp", bpy.data.lights.new("BoreLamp", "AREA"))
        L.data.energy, L.data.size, L.data.color = e, 4.0, (1.0, 0.95, 0.88)
        L.location = (x, y, MOUNT_H - 4.5)
        L.rotation_euler = (math.pi, rot, 0.0)             # facing up, the side lamps leaning out to the bore walls
        ss.setp(L, "visible_camera", False)
        bpy.context.collection.objects.link(L)

    def pose(t):
        h = liftoff_height(t)
        stack.root.location = (0, 0, REST_Z + h)
        bk = booster_key(t)
        grow = min(1.0, max(0.05, (t - T_IGNITION) / 1.5)) * (1.0 + min(1.5, h / 10.0))
        stack.show(bk, None, grow)
        _deluge_flow(jets, mist, t)
        _grow_steam(steam, t, T_IGNITION + 0.5)
        _noise_w(t)
        # Down in the trench at the foot of the flame bucket, looking up through the water and the mount's opening.
        track((*trench_world((10.5, -5.0)), 2.2), (*trench_world((-0.8, 0.8)), REST_Z + 2.0 + 0.5 * h), 12.0)
    return pose


def shot_rise_below():
    pad_set(qd=0.0)
    stack = Stack(booster_len=40.0)
    jets, mist = build_deluge()
    steam = build_trench_steam(pad_ring=False, trench_from=34.0)

    def pose(t):
        h = liftoff_height(t)
        stack.root.location = (0, 0, REST_Z + h)
        stack.show("33", None, 1.0 + min(1.0, h / 25.0))
        _deluge_flow(jets, mist, t)
        _grow_steam(steam, t, T_IGNITION + 0.5)
        _noise_w(t)
        # From the plinth edge, a wide lens tilting up at the base of the booster and its 33 lit engines.
        track((-16.0, -24.0, MOUNT_H + 1.0), (0.0, 0.0, REST_Z + h + 2.0), 16.0)
    return pose


def shot_clear_tower():
    pad_set(qd=0.0)
    stack = Stack(booster_len=90.0)
    steam = build_trench_steam()
    aim = Vector()

    def pose(t):
        h = liftoff_height(t)
        stack.root.location = (0, 0, REST_Z + h)
        stack.show("33", None, 1.0 + min(1.2, h / 60.0))
        _grow_steam(steam, t, T_IGNITION + 0.5)
        _noise_w(t)
        aim[:] = (0.0, 0.0, REST_Z + h + 30.0)
        track((-180.0, -150.0, APRON_Z + 3.0), tuple(aim), 22.0)
    return pose


def high_world(alt_m, sun_el=sky.PAD_SUN[0], sun_az=sky.PAD_SUN[1], down=(0.0, 0.0, -1.0), seed=0.0):
    """Sky and Earth for a vehicle alt_m up (ascent, hot staging, boostback, re-entry): the sky darkens with altitude,
    the limb glows on the sun's side and fades on the far side, and the Earth below is a true-size curved cap
    (flight16_sky.altitude_world). Ram's v2 notes, Dec 23, 2026."""
    return sky.altitude_world(alt_m, sky.sun_vector(sun_el, sun_az), down=down, seed=seed,
                              coast_x=sky.GULF_COAST_X if alt_m < 150000.0 else None)


def shot_hot_staging():
    high_world(68000)
    stack = Stack(sea_level=False, booster_len=110.0, ship_len=62.0, ship_sea_level=False)
    # Hot staging: the ship lights inside the vented ring, then pulls away while the booster's centre engines
    # still burn; the ring glows where the ship's exhaust pours through the vents.
    glow = bpy.data.objects.new("StagingGlow", bpy.data.lights.new("StagingGlow", "POINT"))
    glow.data.color = (1.0, 0.55, 0.25)
    glow.data.shadow_soft_size = 4.0
    bpy.context.collection.objects.link(glow)

    def pose(t):
        sep = max(0.0, t - T_STAGE_SEP - 0.6)
        stack.ship_root.location = (0, 0, BOOSTER_H + 2.0 * sep * sep + 1.5 * sep)
        stack.booster_root.rotation_euler = (math.radians(1.5 * sep * sep), 0, 0)   # booster starts to pitch away
        stack.show(booster_key(t), ship_key(t), 1.0)
        on = T_STAGE_SEP <= t < T_STAGE_SEP + 3.0
        glow.hide_render = not on
        glow.location = (0, 0, BOOSTER_H + 0.5 + sep)
        glow.data.energy = 4.0e5 if on else 0
        _noise_w(t)
        # From above and to the side, looking down the stack at the Earth below (as the broadcast's long shots).
        track((-130.0, -170.0, BOOSTER_H + 70.0), (0.0, 0.0, BOOSTER_H + 2.0 + 0.8 * sep * sep), 32.0)
    return pose


def shot_ship_ascent():
    """Ship pulling away after hot staging, six distinct Raptor jets, booster falling behind."""
    high_world(72000)
    stack = Stack(sea_level=False, booster_len=50.0, ship_len=22.0, ship_sea_level=False)

    def pose(t):
        sep = max(0.0, t - T_STAGE_SEP - 0.6)
        stack.ship_root.location = (0, 0, BOOSTER_H + 8.0 + 3.0 * sep + 1.2 * sep * sep)
        stack.booster_root.location = (10.0 * sep, 4.0 * sep, -14.0 * sep)
        stack.booster_root.rotation_euler = (math.radians(10.0 + 8.0 * sep), 0, 0)
        stack.show(booster_key(t), ship_key(t), 1.0)
        _noise_w(t)
        ship_z = stack.ship_root.location.z
        # From the side and a little below, so the six jets separate and the limb shows low in the frame: the
        # sky black above, the limb bright on the sun's side (Ram's v2 notes). The booster is still nearby early
        # in the shot, and its wider column is the scale reference.
        track((-108.0, -132.0, ship_z - 8.0), (0.0, 0.0, ship_z + 2.0), 28.0)
    return pose


def shot_boostback():
    high_world(90000)
    stack = Stack(sea_level=False, booster_len=120.0)
    stack.ship_root.hide_render = True
    for o in stack.ship_root.children_recursive:
        o.hide_render = True
    stack.root.location = (0, 0, -BOOSTER_H / 2)
    pivot = bpy.data.objects.new("Pivot", None)
    bpy.context.collection.objects.link(pivot)
    stack.root.parent = pivot

    def pose(t):
        # The flip: the booster turns about its middle toward home while its 13 inner engines fire.
        f = min(1.0, max(0.0, (t - T_BOOSTBACK[0] - 4.0) / 4.0))
        pivot.rotation_euler = (math.radians(60 + 100 * f), 0, 0)
        for o in stack.ship_root.children_recursive:
            o.hide_render = True
        stack.show("13", None, 1.0)
        for objs in stack.ship_sets.values():
            for o in objs:
                o.hide_render = True
        _noise_w(t)
        track((-90.0, -40.0, 60.0), (0.0, 0.0, -10.0), 35.0)
    return pose


def shot_landing_burn():
    pad_set(closure=0.0, qd=0.0, sun=sky.PAD_SUN)      # the launch's sky: the booster returns six minutes later
    stack = Stack(booster_len=70.0)
    for o in [stack.ship_root] + list(stack.ship_root.children_recursive):
        o.hide_render = True
    arm_z = ARM_Z
    steam = build_trench_steam()

    def pose(t):
        # Descending fast over the tower on 13 engines, then slowing on 5 (game-assumption profile).
        if t < T_LANDING_5:
            z = catch_base_z(380.0 * ((T_LANDING_5 - t) / 8.0) ** 1.6 + 45.0)
        else:
            z = catch_base_z(45.0 * ((T_CATCH - t) / (T_CATCH - T_LANDING_5)) ** 1.5)
        stack.root.location = (0.0, 0.0, z)
        stack.show(booster_key(t), None, 1.0)
        for o in [stack.ship_root] + list(stack.ship_root.children_recursive):
            o.hide_render = True
        _grow_steam(steam, t, T_LANDING_5 - 2.0)
        _noise_w(t)
        # From the launch's clear-the-tower camera position, so the sky and ground behind match the liftoff.
        track((-180.0, -150.0, APRON_Z + 3.0), (0.0, 0.0, max(arm_z - 10.0, z + 40.0)), 35.0)
    return pose


def shot_catch():
    sky.pad_world(*sky.PAD_SUN)                         # same sky, sun and clouds as the launch shots
    pad_ground()
    build_pad2()
    build_tower2()
    build_ship_qd(0.0)
    stack = Stack(booster_len=40.0)
    for o in [stack.ship_root] + list(stack.ship_root.children_recursive):
        o.hide_render = True
    arm_z = ARM_Z
    steam = build_trench_steam()
    state = {"arms": []}

    def pose(t):
        # The grid fins come down onto the closed arms' catch rails and the booster hangs from them.
        z = catch_base_z(45.0 * max(0.0, (T_CATCH - t) / (T_CATCH - T_LANDING_5)) ** 1.5)
        stack.root.location = (0.0, 0.0, z)
        stack.show(booster_key(t), None, 1.0)
        for o in [stack.ship_root] + list(stack.ship_root.children_recursive):
            o.hide_render = True
        # The arms close while the fins are still above them, closed about 1.5 s before contact (5 m above).
        closure = arm_closure(t, T_CATCH)
        for o in state["arms"]:
            bpy.data.objects.remove(o, do_unlink=True)
        state["arms"] = build_chopsticks(arm_z, closure)
        _grow_steam(steam, t, T_LANDING_5 - 2.0)
        _noise_w(t)
        # Three-quarter view across the arms: the booster comes down into the frame and settles on its grid fins.
        k = min(1.0, max(0.0, (t - (T_CATCH - 4.0)) / 4.0))
        track((-85.0, -45.0, arm_z + 12.0), (0.0, 3.0, arm_z + 20.0 - 12.0 * k), 28.0)
    return pose


def shot_ship_orbit():
    """Ship in a 275 km orbit. Payload door opens on the Pez slot. Door size is ASSUMED."""
    pez.light_orbit(down=(-0.08, 0.40, -0.91), sun_from=(-0.62, -0.70, 0.44), seed=1.3)
    stack = Stack(sea_level=False, ship_len=20.0, ship_sea_level=False)
    hide_booster(stack)
    stack.ship_root.location = (0, 0, 0)
    stack.ship_root.rotation_euler = (0.0, 0.0, 0.0)
    hardware = pez.attach_payload_hardware(stack.ship_root)

    def pose(t):
        hide_booster(stack)
        stack.show(None, None, 1.0)
        door = min(1.0, max(0.0, (t - T_DOOR) / 3.0))
        pez.set_door_open(hardware, door)
        pez.stack_in_bay(hardware["sats"], first_out=0.7 * door)
        _noise_w(t)
        # Close on the leeward door, as the door stills: ship upright, Earth limb behind.
        k = min(1.0, max(0.0, (t - (T_DOOR - 2.0)) / 6.0))
        track((-22.0 + 4.0 * k, -8.0 - 2.0 * k, 32.4), (-2.4, 0.2, 31.0), 27.0)
    pose.pez_hardware = hardware
    return pose


DEPLOY_DOWN = (-0.46, 0.18, -0.87)   # toward the Earth's centre in the deploy shot (out of frame, below the camera)


def shot_pez_deploy():
    """All 24 Starlink V3s leave the Pez slot one after another, keep going, so they draw a straight line away from the ship.
    Sat size, stack count and deploy timing are ASSUMED (flight16_pez).

    Background (Ram's v2 note): only the black of the sky, with Starship and the light from the satellites. No Earth
    or limb in frame; each satellite carries a glowing light. Signal beams to gateways are off (GATEWAY_LINKS)."""
    pez.light_black_sky(sun_from=(-0.48, -0.58, 0.66))
    stack = Stack(sea_level=False, ship_len=20.0, ship_sea_level=False)
    hide_booster(stack)
    stack.ship_root.location = (0, 0, 0)
    stack.ship_root.rotation_euler = (0.0, 0.0, 0.0)
    hardware = pez.attach_payload_hardware(stack.ship_root)
    pez.set_door_open(hardware, 1.0)
    sats = hardware["sats"]
    pez.stack_in_bay(sats, first_out=0.35)
    if GATEWAY_LINKS:
        centre = Vector(DEPLOY_DOWN).normalized() * (sky.RE + 275e3)
        pez.add_gateway_links(hardware, centre=centre, show_gateways=False, tail=True)
    pez.add_sat_beacons(hardware)
    # With no Earth to reflect, the steel needs a big soft light behind the camera to read against the black.
    pez.area("ShipKey", (-70.0, -190.0, 95.0), (-2.0, 0.0, 30.0), (70.0, 70.0), 6.0e5, (1.0, 0.97, 0.93))
    span = pez.deploy_duration()

    def pose(t):
        hide_booster(stack)
        stack.show(None, None, 1.0)
        pez.set_door_open(hardware, 1.0)
        pez.pose_deployed_sats(sats, t, T_DEPLOY, hardware=hardware)
        pez.pose_gateway_links(hardware, t, T_DEPLOY)
        pez.pose_sat_beacons(hardware, sats, t, T_DEPLOY)
        _noise_w(t)
        # Start close on the slot as the first ones come out, then pull back and pan along the train, so the line
        # of satellites reads across the frame with the ship at the right; the first ones drift off the left edge.
        k = min(1.0, max(0.0, (t - T_DEPLOY - 1.0) / (0.6 * span)))
        k = k * k * (3.0 - 2.0 * k)
        lerp = lambda a, b: tuple(x + (y - x) * k for x, y in zip(a, b))
        track(lerp((-30.0, -36.0, 36.0), (-150.0, -140.0, 66.0)), lerp((-8.0, 0.0, 31.0), (-84.0, 0.0, 31.0)),
              28.0 - 8.0 * k)
    pose.pez_hardware = hardware
    pose.pez_sats = sats
    return pose


# --- Ship return: deorbit burn, re-entry, flip ------------------------------------------------------------------------
def orient(ob, nose, belly):
    """Turn a ship so its nose (local +Z) points along `nose` and its tiled belly (local +X) toward `belly`."""
    z = Vector(nose).normalized()
    b = Vector(belly)
    x = (b - z * b.dot(z)).normalized()
    ob.rotation_euler = Matrix((x, z.cross(x), z)).transposed().to_euler()


def return_world(alt_m, down=(0.0, 0.0, -1.0), sun_from=(0.3, 0.9, 0.15), seed=3.4):
    """The sky and the Earth from above for the deorbit and re-entry shots (flight16_sky.altitude_world): black sky,
    thin limb, and below it the open Pacific, where Flight 16 came through its plasma."""
    sky.altitude_world(alt_m, sun_from, down=down, seed=seed,
                       coast_x=None)


def shot_deorbit_burn():
    """Tail first in orbit, one Raptor fires the deorbit burn; the Earth below, the sky black."""
    return_world(275e3, down=(0.0, 0.10, -1.0), sun_from=(0.55, -0.35, 0.30))
    stack = Stack(sea_level=False, ship_len=22.0, ship_sea_level=False)
    hide_booster(stack)
    # The ship travels toward +Y. The burn is retrograde: engines toward +Y, nose toward -Y, belly toward the Earth.
    stack.ship_root.location = (0.0, 0.0, 0.0)
    orient(stack.ship_root, (0.0, -1.0, 0.0), (0.0, 0.0, -1.0))
    pez.area("Fill", (-34.0, -20.0, 22.0), (0.0, -26.0, 0.0), (20, 20), 3000, (0.85, 0.91, 1.0))

    def pose(t):
        hide_booster(stack)
        stack.show(None, ship_key(t), 1.0)
        _noise_w(t)
        k = (t - SHOTS_T0["deorbit_burn"]) / 6.0
        # From behind and to the side: the one lit engine among the six bells, the hull stretching away toward the nose.
        track((-48.0 + 8.0 * k, 36.0 - 6.0 * k, 10.0 - 2.0 * k), (0.0, -12.0, -1.0), 26.0)
    return pose


RETURN_SUN = (-0.45, 0.62, 0.64)         # mid-morning over the Pacific: the sea and clouds below are in full daylight


def _entry_pose(stack, aoa=plasma.ENTRY_AOA_DEG):
    """Belly first along +Y at the entry angle of attack. Returns the ship's centre in the world."""
    a = math.radians(aoa)
    nose = Vector((0.0, math.cos(a), math.sin(a)))
    belly = Vector((0.0, math.sin(a), -math.cos(a)))
    stack.ship_root.location = (0.0, 0.0, 0.0)
    orient(stack.ship_root, nose, belly)
    return nose * (SHIP_H / 2)


def shot_reentry():
    """Belly first at about 83 km: the plasma sheath outlines the tiled side and a glowing trail streams behind."""
    return_world(83e3, sun_from=RETURN_SUN)
    stack = Stack(sea_level=False, ship_len=16.0, ship_sea_level=False)
    hide_booster(stack)
    centre = _entry_pose(stack)
    glow = plasma.build_plasma(stack.ship_root)
    pez.area("Fill", (-60.0, 10.0, 40.0), tuple(centre), (30, 30), 1200, (0.7, 0.8, 1.0))

    def pose(t):
        hide_booster(stack)
        stack.show(None, None, 1.0)
        plasma.set_plasma(glow, plasma_heat(t), t, sheath=14.0, glow=0.38, light=1.2e3)
        k = (t - SHOTS_T0["reentry"]) / 8.0
        jit = Vector((0.0, 0.35 * math.sin(23.0 * t), 0.3 * math.sin(31.0 * t + 1.0)))   # buffeting chase camera
        # A chase view from the side and a little behind and above: the ship, its sheath and the trail across frame.
        pos = centre + Vector((-140.0 + 12.0 * k, -70.0 + 14.0 * k, 60.0)) + jit
        track(tuple(pos), tuple(centre + Vector((0.0, -30.0 + 6.0 * k, -4.0))), 34.0)
    return pose


def shot_reentry_flapcam():
    """Onboard camera on the ship's side looking aft, as on the Flight 16 broadcast: the dark hull across the top of
    the frame, the aft flap beyond it, the glow pouring off the belly and the blue, cloudy Pacific far below."""
    return_world(76e3, sun_from=RETURN_SUN)
    stack = Stack(sea_level=False, ship_len=16.0, ship_sea_level=False)
    hide_booster(stack)
    _entry_pose(stack)
    cam_at, aim_at = Vector(FLAPCAM[0]), Vector(FLAPCAM[1])
    glow = plasma.build_plasma(stack.ship_root, clear=(tuple(cam_at), 2.0))         # no glow on the lens
    bpy.context.view_layer.update()
    mw = stack.ship_root.matrix_world.copy()

    def pose(t):
        hide_booster(stack)
        stack.show(None, None, 1.0)
        heat = plasma_heat(t)
        plasma.set_plasma(glow, heat, t, sheath=0.0, glow=0.42, light=1.8e3)
        shake = Vector((0.03 * math.sin(41.0 * t), 0.03 * math.sin(67.0 * t + 0.5), 0.0))
        cam = track(tuple(mw @ (cam_at + shake)), tuple(mw @ aim_at), 13.0)
        # Bolted to the leeward side, looking down past the hull's flank: the hull is up in the frame, the Earth beyond.
        up = (mw.to_3x3() @ Vector((0.0, 1.0, 0.0))).normalized()
        fwd = (mw @ aim_at - mw @ cam_at).normalized()
        right = fwd.cross(up).normalized()
        cam.rotation_euler = Matrix((right, right.cross(fwd), -fwd)).transposed().to_euler()
    return pose


FLAPCAM = ((-5.2, -6.4, 21.0), (4.0, -7.4, 16.5))   # the onboard camera and what it looks at, in the ship's frame


def pose_return(stack, t):
    """Put the ship on its way home at time t (RETURN_ABOVE, RETURN_Y, RETURN_TILT). Returns its middle."""
    tilt = math.radians(flip_tilt_deg(t))
    # Belly down with the nose away from the tower, then up to vertical; the ship turns about its middle.
    stack.ship_root.rotation_euler = (0.0, tilt, SHIP_CATCH_YAW)
    centre = Vector((0.0, glide(RETURN_Y, t), ship_catch_base_z(glide(RETURN_ABOVE, t)) + SHIP_H / 2))
    # local +Z after the tilt and the yaw
    up = Matrix.Rotation(SHIP_CATCH_YAW, 3, "Z") @ Matrix.Rotation(tilt, 3, "Y") @ Vector((0.0, 0.0, 1.0))
    stack.ship_root.location = tuple(centre - up * (SHIP_H / 2))
    return centre


def return_stack():
    stack = Stack(booster_len=40.0, ship_len=40.0, ship_sea_level=True, fwd_fold=SHIP_FWD_FOLD)
    hide_booster(stack)
    return stack


def shot_ship_flip():
    """Falling on its belly, then three Raptors relight about 1 km up and swing the ship upright."""
    pad_set(closure=0.0, qd=0.0, sun=sky.SHIP_SUN, clouds=sky.SHIP_CLOUDS)
    stack = return_stack()

    def pose(t):
        hide_booster(stack)
        c = pose_return(stack, t)
        stack.show(None, ship_key(t), 1.0)
        _noise_w(t)
        # A chase view square to the swing, a little above the ship, the flats and lagoons inland behind it.
        track((c.x + 150.0, c.y - 78.0, c.z + 34.0), (c.x, c.y, c.z - 13.0), 32.0)
    return pose


def shot_ship_landing():
    """From the ground beside the pad: the ship comes straight down to the open arms, three engines, then two."""
    pad_set(closure=0.0, qd=0.0, sun=sky.SHIP_SUN, clouds=sky.SHIP_CLOUDS)
    stack = return_stack()

    def pose(t):
        hide_booster(stack)
        c = pose_return(stack, t)
        stack.show(None, ship_key(t), 1.0)
        hide_booster(stack)
        _noise_w(t)
        z = max(ARM_Z + 6.0, 0.55 * c.z + 0.45 * ARM_Z)
        track((-215.0, -170.0, APRON_Z + 4.0), (4.0, 6.0, z), 24.0)
    return pose


def shot_ship_catch():
    """The ship comes down between the arms as they close; its catch pins settle onto the rails, flaps above them."""
    sky.pad_world(*sky.SHIP_SUN, clouds=sky.SHIP_CLOUDS)
    pad_ground()
    build_pad2()
    build_tower2()
    build_ship_qd(0.0)
    stack = return_stack()
    arm_z = ARM_Z
    state = {"arms": []}

    def pose(t):
        hide_booster(stack)
        pose_return(stack, t)
        stack.show(None, ship_key(t), 1.0)
        hide_booster(stack)
        closure = arm_closure(t, T_SHIP_CATCH + 1.0)
        for o in state["arms"]:
            bpy.data.objects.remove(o, do_unlink=True)
        state["arms"] = build_chopsticks(arm_z, closure, SHIP_ARM_X)
        _noise_w(t)
        # From just above the arms, closing in on the pins, the flaps and the nose standing clear over the rails.
        k = min(1.0, max(0.0, (t - (T_SHIP_CATCH - 3.5)) / 4.5))
        k = k * k * (3.0 - 2.0 * k)
        track((-92.0 + 66.0 * k, -88.0 + 6.0 * k, arm_z + 24.0 - 4.0 * k), (0.0, 1.0, arm_z - 1.0 + 7.5 * k), 30.0 + 8.0 * k)
    return pose


SHOT_BUILDERS = {"deluge": shot_deluge, "rise_below": shot_rise_below, "clear_tower": shot_clear_tower,
                 "hot_staging": shot_hot_staging, "ship_ascent": shot_ship_ascent, "boostback": shot_boostback,
                 "landing_burn": shot_landing_burn, "catch": shot_catch, "ship_orbit": shot_ship_orbit,
                 "pez_deploy": shot_pez_deploy, "deorbit_burn": shot_deorbit_burn, "reentry": shot_reentry,
                 "reentry_flapcam": shot_reentry_flapcam, "ship_flip": shot_ship_flip,
                 "ship_landing": shot_ship_landing, "ship_catch": shot_ship_catch}
SHOTS_T0 = {name: t0 for name, t0, _ in SHOTS}


def stills(out: Path, res, samples, names, gpu=False, oidn=False):
    """One frame of each named shot at its most telling moment, e.g. for 4K stills. name@T asks for mission time T."""
    moments = {"deluge": -3.2, "rise_below": 2.5, "clear_tower": 7.5, "hot_staging": 161.0, "ship_ascent": 165.5,
               "boostback": 173.5, "landing_burn": 381.0, "catch": 386.0, "ship_orbit": 1702.0, "pez_deploy": 1776.0,
               "deorbit_burn": 77732.0, "reentry": 79785.0, "reentry_flapcam": 80000.0, "ship_flip": 81068.0,
               "ship_landing": 81076.5, "ship_catch": 81083.5}
    out.mkdir(parents=True, exist_ok=True)
    built = None
    for item in names:
        name, _, when = item.partition("@")
        t, item = float(when) if when else moments[name], item.replace("@", "_")
        if name != built:
            ss.clear()
            pose, built = SHOT_BUILDERS[name](), name
        ss.setup_render(res, samples)
        bpy.context.scene.view_settings.exposure = EXPOSURE.get(name, -0.4)
        ss.setp(bpy.context.scene.cycles, "volume_step_rate", 6.0)
        if oidn:
            bpy.context.scene.cycles.use_denoising = True
        if gpu:
            use_gpu(bpy.context.scene.cycles)
        pose(t)
        bpy.context.scene.render.filepath = str((out / f"{item}.png").resolve())
        bpy.ops.render.render(write_still=True)
        (out / f"{item}.json").write_text(json.dumps(telemetry(t)))
        print(f"= {out / item}.png", flush=True)


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--res", default="640x360")
    ap.add_argument("--samples", type=int, default=16)
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--shots", default="all")
    ap.add_argument("--stills", action="store_true", help="one frame per shot instead of the film")
    ap.add_argument("--gpu", action="store_true", help="render on the GPU (Metal on a Mac)")
    ap.add_argument("--oidn", action="store_true", help="denoise in Blender with OpenImageDenoise")
    a = ap.parse_args(argv)
    res = tuple(int(v) for v in a.res.split("x"))
    names = None if a.shots == "all" else a.shots.split(",")
    if a.stills:
        stills(a.out, res, a.samples, names or [s[0] for s in SHOTS], a.gpu, a.oidn)
    else:
        film(a.out, res, a.samples, a.fps, names, a.gpu, a.oidn)


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
