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

The launch site is Pad 2 at Starbase (tools/blender/flight16_site.py): the tower standing corner-on to a pyramid mount
over a flame trench, the chopsticks and ship arm, the clamps and booster disconnects that let go at liftoff, the
deluge and the two tank farms.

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
import flight16_exhaust as exhaust  # noqa: E402
import flight16_plasma as plasma  # noqa: E402
import flight16_site as site  # noqa: E402
import flight16_highway as highway  # noqa: E402
import flight16_fuel as fuel  # noqa: E402
import flight16_cloud as cloud  # noqa: E402
import flight16_air as air  # noqa: E402

MOUNT_H = ss.MOUNT_H
# Pad 2: the tower stands closer to the mount than Pad 1's, so its chopsticks are about 10 m shorter (NSF, Aug 2025).
# It stands corner-on to the mount (Ram's Pad 2 video, Dec 25, 2026), so from the front it looks 17 m across, not 12.
TOWER = dict(ss.TOWER, pos=(0.0, 28.0), w=12.2)
BOOSTER_H = ss.VEHICLE["booster_h"]
SHIP_H = 52.0                              # matches ss.VEHICLE["ship_h"]; kept numeric so tests can exec the constants
REST_Z = MOUNT_H + 0.6                     # booster bell exits when the stack sits on the mount
HULL_R = 4.5                               # Super Heavy radius (9 m diameter)
SHIP_PIN_Z = 39.6                          # underside of the catch pins above the ship's base, as starship_scene.SHIP_PIN_Z
SHIP_CATCH_YAW = -math.pi / 2              # a pin over each arm, tiles facing away from the tower (Flights 15 and 16)
SHIP_FWD_FOLD = 48.0                       # degrees the forward flaps fold back for the landing (read off the catch views)

# --- The catch (Pad 2, V3 booster). Game assumptions shaped by SpaceX's Booster 23 photos and the Flight 16 replay. ---
FIN_ANGLES_DEG = (0.0, -90.0, 180.0)       # two fins opposite, on the arms; the middle one away from the tower (S43/B23 on Pad 2)
FIN_SPAN = 4.5                             # grid fins as starship_scene.GRID_FIN (Booster 23 photos): radial span,
FIN_GAP = 0.5                              # gap to the hull,
FIN_DEPTH = 0.72                           # depth along the booster,
FIN_DOWN = 8.6                             # and their centres' distance below the booster's top
FIN_R = HULL_R + FIN_GAP + FIN_SPAN / 2    # radius of the grid fins' centres
FIN_W = 4.5                                # grid fin width, tangential
FIN_LOW = BOOSTER_H - FIN_DOWN - FIN_DEPTH / 2   # underside of the grid fins above the booster's base
CROWN_H = 8.5                              # the crown house at the tower's top, reaching out over the pad-side corner
ARM_Z = TOWER["h"] - 22.0                  # chopsticks' lower chord, just under the crown as in SpaceX's photos
ARM_X = 6.8                                # each closed arm's centreline, either side of the booster
SHIP_ARM_X = 6.3                           # the arms close right up to the ship's hull: its pins stand out only ~0.3 m
ARM_HALF = 1.2                             # half-width of an arm's truss; the catch rail runs on its inner top chord
CHORD_UP = 4.2                             # upper chords above the lower chord (a deep truss, as photographed)
RAIL_DZ = 4.7                              # catch rail centre above ARM_Z (0.7 m square)
SLED_H = 0.5                               # the catch sled riding on each rail, what the grid fin lands on
RAIL_TOP = RAIL_DZ + 0.35 + SLED_H         # top of the sleds above ARM_Z
ARM_TIP_Y = -9.0                           # the arms reach this far past the booster's centre
RAIL_TRAVEL = 0.45                         # the rails settle this far down on their cylinders under a caught vehicle
TOUCH_SPEED = 1.1                          # m/s, how fast it is still coming down when it touches them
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


def rail_sink(s):
    """How far the landing rails have sunk under the load, metres, s seconds after touchdown. The cylinders under the rails
    take up the last of the fall and settle, a heavily damped spring (the travel is a game assumption)."""
    if s <= 0.0:
        return 0.0
    a, b, w = RAIL_TRAVEL, 2.4, 2.8
    return a * (1.0 - math.exp(-b * s) * (math.cos(w * s) + (b - TOUCH_SPEED / a) / w * math.sin(w * s)))


def settle(t, t_catch):
    """Metres the caught vehicle hangs above (+) or below (-) the unloaded rails, on top of its landing profile: it comes
    in the last metres at TOUCH_SPEED, and after touchdown it goes down with the rails."""
    d = t_catch - t
    return TOUCH_SPEED * d * max(0.0, 1.0 - d / 3.0) if d > 0.0 else -rail_sink(-d)


def arm_closure(t, t_catch):
    """0 open .. 1 closed: the arms are closed before the grid fins reach them, then hold."""
    lead, take = ARMS_CLOSE
    return min(1.0, max(0.0, (t - (t_catch - lead)) / take))

# --- Mission timeline (seconds from liftoff, T+). Game assumptions read off the Flight 16 broadcast. -------------------
T_DELUGE = -6.0          # deluge water starts, out of the trench first
T_RING = -4.9            # and off the deck's ring about a second later ("Critical Path", 386-394 s)
T_ARM_AWAY = -1.0        # the ship's quick disconnect plate lets go and draws back, as in the Flight 13 liftoff close-ups;
ARM_SWING = (3.0, 7.2)   # its arm only swings aside once the ship has climbed past it (same footage)
T_IGNITION = -3.0        # engine start sequence (33 engines light over ~2 s)
T_STAGE_SEP = 140.0      # hot staging: the broadcast shows the booster down to a few engines and the ship lighting at T+2:20
T_BOOSTBACK = (168.0, 215.0)
T_LANDING_13 = 366.0     # landing burn starts on 13 engines (T+6:06 on the broadcast)
T_LANDING_5 = 380.0      # then 5 engines for the last seconds (Ram: "13 engines, then 5")
T_CATCH = 386.0          # booster in the chopsticks (the broadcast shows it held at T+6:31)
T_SECO = 488.0           # ship engines cut off (T+8:08 in SpaceX's Flight 16 timeline)
T_ORBIT_BURN = (1556.0, 1576.0)  # orbital insertion burn on one sea-level Raptor (T+25:56 to 26:16, same timeline)
T_DOOR = 2027.0          # payload door opens in orbit, a minute before the deploy (game assumption)
T_DEPLOY = 2087.0        # Pez dispenser starts sliding Starlink V3s out (T+34:47 in SpaceX's timeline)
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
STACK_SPEED = [(0, 0), (18, 252), (60, 1550), (100, 3300), (128, 5387), (140, 5815)]
STACK_ALT = [(0, 0), (18, 0.5), (60, 9), (100, 28), (128, 46.1), (140, 56)]
SHIP_SPEED = STACK_SPEED + [(167, 6159), (250, 9500), (400, 17800), (488, 26180), (600, 26150),
                            (1556, 26140), (1576, 26500), (1700, 26500), (77727, 26500), (77737, 26300), (79200, 26900), (79620, 26903),
                            (79836, 26613), (79998, 25905), (80160, 24603), (80430, 20408), (80592, 15406),
                            (80700, 11382), (80862, 3960), (80916, 1653), (80970, 602), (81024, 440), (81046, 400),
                            (81066, 330), (81070, 270), (81076, 130), (81082, 0)]
SHIP_ALT = STACK_ALT + [(200, 95), (300, 130), (400, 150), (488, 163), (600, 182), (1700, 275), (77727, 275),
                        (79200, 120), (79620, 91.4), (79836, 81.6), (79998, 76.3), (80160, 70.3), (80430, 61.7),
                        (80592, 53.5), (80700, 45.7), (80862, 32.5), (80916, 22.6), (80970, 13.3), (81024, 5.5),
                        (81046, 3.0), (81066, 1.0), (81070, 0.6), (81076, 0.25), (81082, 0.1)]
BOOSTER_SPEED = STACK_SPEED + [(168, 5100), (215, 1200), (260, 900), (298, 3198), (312, 3615), (326, 4003), (333, 4142), (340, 4045),
                               (343, 3784), (345, 3571), (366, 1750), (380, 420), (386, 0)]
BOOSTER_ALT = STACK_ALT + [(190, 88), (230, 98), (260, 92), (298, 61.1), (312, 49.8), (326, 37.4), (333, 29.4), (340, 22.0),
                           (345, 16.4), (366, 2.6), (380, 0.35), (386, 0.1)]

# Film: (name, T+ start, T+ end, title for the cut list). Times overlap nothing; the cuts skip the long coasts.
SHOTS = [
    ("site_road", -2412.0, -2400.0),     # before loading: along Highway 4, from the air separation unit past Starhopper to the pad
    ("fuel_site", -2165.0, -2050.0),     # loading starts: vapour pours off the farm and rolls over the site
    ("fuel_frost", -2050.0, -270.0),      # frost climbs the booster as the tanks fill
    ("fuel_topping", -268.0, -130.0),    # nearly full: the frosted stack standing in the bank of vapour
    ("pad_drone", -16.0, -10.0),    # from a drone: the stack, the tower, the deluge farm and the propellant farm
    ("pad_wide", -10.0, -6.5),      # the whole stack on Pad 2's pyramid mount, cold vapour drifting off the farm
    ("deluge_top", -6.3, -3.2),     # straight down on the mount: water out of the trench, then off the deck's ring
    ("deluge", -3.2, -1.4),         # under the pad: the water, then the engines lighting
    ("liftoff_wide", -2.2, 3.0),    # the whole site: fire and steam race out wide from both ends of the trench, then climb
    ("ship_qd", -1.3, 0.2),         # up on the tower: the ship's quick disconnect lets go and draws back
    ("release", -0.4, 1.5),         # on the deck: the clamps drop away and the disconnects draw into their hoods
    ("rise_below", 1.5, 5.5),       # from in front of the mount, tilting up at the 33 engines as the stack climbs
    ("arm_away", 3.4, 7.4),         # the ship's disconnect arm swings aside as the booster climbs past it
    ("clear_tower", 5.5, 11.0),     # low three-quarter view, the stack clearing the tower
    ("ascent", 78.0, 82.0),         # climbing out over the Gulf: the coast and clouds sliding back underneath
    ("hot_staging", 138.0, 143.0),  # ship engines light while the booster is still firing, then they part
    ("ship_ascent", 144.0, 148.0),  # ship continues on six Raptors after staging
    ("boostback", 172.0, 175.5),    # the booster turns back on 13 engines
    ("booster_fall", 334.0, 340.0),  # engines off, sliding tail first into the atmosphere, the coast coming up below
    ("fin_steer", 342.0, 348.0),    # close on the grid fins, twisting one against the other to steer the fall
    ("fin_air", 349.0, 356.0),      # right beside one fin: air rushing up through its holes and swinging as it turns
    ("booster_glide", 357.0, 368.5),  # tracked from the ground: leaning on the air, vapour tearing off, then 13 engines light
    ("landing_burn", 377.0, 381.5), # above the tower: 13 engines, then 5
    ("catch", 382.0, 386.0),        # booster into the chopsticks as they close
    ("booster_rails", 384.6, 389.1),  # close: the grid fins touch down and the landing rails sink on their cylinders
    ("stand_lower", 400.0, 411.0),  # that night: the arms swing the caught booster beside the tower and lower it
    ("stand_touch", 411.5, 417.5),  # close: it settles on the transport stand and the arms let go
    ("stand_away", 418.0, 426.0),   # the transporter takes it away from the tower
    ("return_road", 430.0, 437.0),  # down Highway 4 with its escort, the towers lit behind
    ("return_home", 440.0, 448.0),  # back at the production site, into Megabay 1
    ("orbit_burn", 1554.6, 1562.6), # night: one Raptor lights and pushes the ship into orbit
    ("ship_orbit", 2023.0, 2031.0), # ship in orbit: payload door opens
    ("pez_deploy", 2086.0, 2110.0), # all 24 Starlink V3s leave the Pez slot one by one and drift off in a line
    ("sat_unfold", 2130.0, 2143.0), # close on one of them: dishes swing out, then two 25 m solar blankets stretch open
    ("deorbit_burn", 77729.0, 77734.0),  # tail first, one Raptor fires the deorbit burn
    ("reentry", 79780.0, 79788.0),  # belly first inside the plasma sheath over the Pacific, about 83 km up
    ("reentry_flapcam", 79996.0, 80002.0),  # onboard view past the aft flap, the glow along the belly, 76 km up
    ("flap_steer", 81010.0, 81017.0),  # after re-entry: falling belly down, the four flaps folding in and out to steer
    ("ship_flip", 81062.0, 81073.5),  # belly flop, three engines relight about 1 km up, the swing to vertical
    ("ship_landing", 81073.5, 81078.5),  # from the ground: straight down to the open arms, three engines, then two
    ("ship_catch", 81078.5, 81084.0),  # between the arms as they close, catch pins onto the rails
    ("ship_rails", 81080.2, 81085.7),  # from the tower's top: the pins touch down and the rails take the ship's weight
]

# Mission seconds per second of film, where a shot does not run in real time: the loading is a time-lapse, and the
# liftoff's close-ups run a little slow, as SpaceX shows them.
PACE = {"fuel_site": 23.0, "fuel_frost": 178.0, "fuel_topping": 23.0, "liftoff_wide": 0.65, "ship_qd": 0.35, "release": 0.4, "rise_below": 0.7}
# The booster's trip home happens hours later, so these shots carry a caption in place of the clock and dials.
CAPTIONS = {"stand_lower": "Lowered beside the tower", "stand_touch": "Onto the transport stand", "stand_away": "Leaving the launch pad",
            "return_road": "Highway 4 to the production site", "return_home": "Back at Megabay 1"}
FUEL_SHOTS = ("fuel_site", "fuel_frost", "fuel_topping")   # these carry the propellant panel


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
    if T_ORBIT_BURN[0] <= t < T_ORBIT_BURN[1] or T_DEORBIT[0] <= t < T_DEORBIT[1]:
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
    return 0.0 if t <= 0 else 0.5 * 3.6 * t * t


# --- Pad 2 -------------------------------------------------------------------------------------------------------------
def concrete(name="PadConcrete", c=(0.42, 0.41, 0.39)):
    return ss.mat_metal(name, c, 0.85, 0.0, 0.1)


APRON_Z = 5.0              # grade: the flat concrete apron; the mount stands 15 m over it, the trench floor lies 5 m under
TRENCH_ANG = math.radians(-45.0)   # the trench runs NW-SE, parallel with one face of the tower ("Critical Path", 388 s)
TRENCH_ENDS = (-44.0, 46.0)        # where the trench ends, along it (top view in SpaceX's "Critical Path")
TRENCH_W = (8.0, 8.5)              # half-width at the mount and at the ends (same view)
MOUNT_HALF = 11.0                  # the launch mount's deck is about 22 m square (same view, against the 9 m booster)
MOUNT_FOOT = 20.0                  # its two walls flare out to about 40 m long at grade, giving the pyramid outline
RING_HOLE = 6.5                    # the deck's round opening
HOODS = (-79.0, -18.0)              # the two booster quick disconnect hoods, degrees round the ring from the trench
BUCKET = (8.0, 12.0)               # flame bucket: ridge height and how far its curved foot reaches


def trench_local(v):
    """World (x, y) to the trench's own frame, where the trench runs along x."""
    c, s = math.cos(-TRENCH_ANG), math.sin(-TRENCH_ANG)
    return (v[0] * c - v[1] * s, v[0] * s + v[1] * c)


def trench_world(v):
    c, s = math.cos(TRENCH_ANG), math.sin(TRENCH_ANG)
    return (v[0] * c - v[1] * s, v[0] * s + v[1] * c)


def trench_floor(x):
    """Trench floor height at x along the trench: flat under the mount, ramping up to grade at both ends."""
    flat = 14.0
    if abs(x) <= flat:
        return 0.0
    end = TRENCH_ENDS[0] if x < 0 else TRENCH_ENDS[1]
    return APRON_Z * min(1.0, (abs(x) - flat) / (abs(end) - flat))


def trench_half_width(x):
    flat = 14.0
    if abs(x) <= flat:
        return TRENCH_W[0]
    end = TRENCH_ENDS[0] if x < 0 else TRENCH_ENDS[1]
    return TRENCH_W[0] + (TRENCH_W[1] - TRENCH_W[0]) * min(1.0, (abs(x) - flat) / (abs(end) - flat))


def _quad(bm, pts):
    vs = [bm.verts.new(p) for p in pts]
    bm.faces.new(vs)


def build_pad2():
    """Pad 2 after SpaceX's close-ups in "Critical Path" and "Holy Grail" and the Flight 16 broadcast. The mount is a
    truncated pyramid over the flame trench: two raked concrete walls astride the trench, the one away from the tower
    backed by a wide panelled slope with two corner facets and a pair of doorways; on top a 22 m square steel deck
    with a round opening ringed by 20 hooded clamps, and two armoured booster quick-disconnect housings, one over
    the slope with its cable chute running down it. A deep blue-grey steel beam closes the top of each trench mouth.
    Inside, the flame bucket is a ridge with a curved face of water-cooled pipes on each side. Low walls line the
    trench out to its ends. Around it a flat concrete apron, the walled plant and the tank farm."""
    objs = []
    rot = Matrix.Rotation(TRENCH_ANG, 3, "Z")
    x0, x1 = TRENCH_ENDS
    ex, ey, thick = 170.0, 150.0, 3.0              # apron extent in the trench's frame, and its depth above the flats
    xs = [x0 + (x1 - x0) * i / 40 for i in range(41)]
    for ft in (-14.0, 14.0):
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
    for bm_ in (con, fl):
        bmesh.ops.rotate(bm_, cent=(0, 0, 0), matrix=rot, verts=bm_.verts[:])
    objs.append(ss.new_obj("Apron", con, mat_apron(), smooth=False))
    objs.append(ss.new_obj("Trench", fl, concrete("TrenchConcrete", (0.22, 0.21, 0.20)), smooth=False))

    objs += build_mount(rot)

    objs += site.build_farms(APRON_Z) + site.build_ground_plan(APRON_Z) + highway.build(APRON_Z, TOWER, CROWN_H)
    return objs


def mat_apron():
    """The apron: pale concrete cast in big bays of slightly different greys, with scuffs and dark stains."""
    m = bpy.data.materials.get("ApronConcrete")
    if m:
        return m
    m = bpy.data.materials.new("ApronConcrete")
    m.use_nodes = True
    m.node_tree.nodes.clear()
    g = sky._G(m.node_tree)
    p = g.node("ShaderNodeNewGeometry").outputs["Position"]
    br = g.node("ShaderNodeTexBrick", Vector=p)
    for k, x in (("Scale", 1.0), ("Mortar Size", 0.05), ("Brick Width", 19.0), ("Row Height", 12.0), ("Bias", 0.0)):
        br.inputs[k].default_value = x
    for k, c in (("Color1", (0.37, 0.36, 0.335)), ("Color2", (0.47, 0.455, 0.42)), ("Mortar", (0.27, 0.26, 0.24))):
        br.inputs[k].default_value = (*c, 1)
    stain = g.smooth(g.noise(p, 0.05, 9.0, 0.68, 0.6), 0.35, 0.68, 0.70, 1.10)
    fine = g.smooth(g.noise(p, 0.8, 6.0, 0.7), 0.3, 0.7, 0.92, 1.06)
    b = g.node("ShaderNodeBsdfPrincipled", Roughness=0.85)
    g.put(b.inputs["Base Color"], g.scale_rgb(br.outputs["Color"], g.math("MULTIPLY", stain, fine)))
    g.nt.links.new(b.outputs[0], g.node("ShaderNodeOutputMaterial").inputs["Surface"])
    return m


def mat_panels(name="MountPanels", c=(0.50, 0.43, 0.33)):
    """The mount's cladding: long tan concrete panels, each a slightly different shade, with dark joints."""
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.node_tree.nodes.clear()
    g = sky._G(m.node_tree)
    p = g.node("ShaderNodeNewGeometry").outputs["Position"]
    c0, s0 = math.cos(TRENCH_ANG), math.sin(TRENCH_ANG)
    along = g.vmath("DOT_PRODUCT", p, (c0, s0, 0.0))                          # along the trench
    across = g.vmath("DOT_PRODUCT", p, (-s0, c0, 0.0))
    z = g.node("ShaderNodeSeparateXYZ", Vector=p).outputs["Z"]
    v = g.node("ShaderNodeCombineXYZ", X=g.math("ADD", along, g.math("MULTIPLY", across, 0.6)), Y=z).outputs[0]
    br = g.node("ShaderNodeTexBrick", Vector=v)
    for k, x in (("Scale", 1.0), ("Mortar Size", 0.03), ("Brick Width", 11.0), ("Row Height", 1.5), ("Bias", 0.0)):
        br.inputs[k].default_value = x
    br.inputs["Color1"].default_value = (*(k * 0.92 for k in c), 1)
    br.inputs["Color2"].default_value = (*(min(1.0, k * 1.06) for k in c), 1)
    br.inputs["Mortar"].default_value = (*(k * 0.55 for k in c), 1)
    stain = g.smooth(g.noise(p, 0.16, 8.0, 0.6), 0.3, 0.7, 0.72, 1.12)
    b = g.node("ShaderNodeBsdfPrincipled", Roughness=0.8)
    g.put(b.inputs["Base Color"], g.scale_rgb(br.outputs["Color"], stain))
    g.nt.links.new(b.outputs[0], g.node("ShaderNodeOutputMaterial").inputs["Surface"])
    return m


def _hull(points, name, mat, rot):
    """A convex block through these corners (trench frame), turned into place."""
    bm = bmesh.new()
    vs = [bm.verts.new(p) for p in points]
    res = bmesh.ops.convex_hull(bm, input=vs)
    bmesh.ops.delete(bm, geom=[v for v in res["geom_interior"] if isinstance(v, bmesh.types.BMVert)], context="VERTS")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=rot, verts=bm.verts[:])
    return ss.new_obj(name, bm, mat, smooth=False)


def build_mount(rot):
    """The pyramid mount over the trench, built in the trench's frame: x along the trench, -y away from the tower."""
    objs = []
    half, foot, tw = MOUNT_HALF, MOUNT_FOOT, TRENCH_W[0]
    deck, g0 = 1.6, APRON_Z - 0.3
    top = MOUNT_H - deck
    pan = mat_panels()
    # The wall away from the tower, with the slope behind it: a front facet and two corner facets.
    objs.append(_hull([(x, y, top) for x in (-half, half) for y in (-tw, -half)]
                      + [(sx * foot, y, g0) for sx in (-1, 1) for y in (-tw, -12.5)]
                      + [(sx * 8.8, -19.5, g0) for sx in (-1, 1)], "MountSlope", pan, rot))
    # The tower-side wall: the same raked outline, but thin, with only a slight batter.
    objs.append(_hull([(sx * half, y, top) for sx in (-1, 1) for y in (tw, half)]
                      + [(sx * foot, y, g0) for sx in (-1, 1) for y in (tw, tw + 1.6)]
                      + [(sx * 12.0, half + 1.5, g0) for sx in (-1, 1)], "MountRearWall", pan, rot))
    grey = mat_panels("TrenchWall", (0.40, 0.37, 0.32))
    lin = bmesh.new()
    for s in (-1, 1):                                      # smooth liners on the trench side of both walls
        for a, b in ((-1, 1),):
            f = [(a * foot, s * (tw - 0.05), g0), (b * foot, s * (tw - 0.05), g0),
                 (b * half, s * (tw - 0.05), top), (a * half, s * (tw - 0.05), top)]
            _quad(lin, f)
        for sx in (-1, 1):                                 # the low walls along the trench, out to its ends
            x0, x1 = sx * (foot - 0.5), (TRENCH_ENDS[0] if sx < 0 else TRENCH_ENDS[1])
            ss.box(lin, ((x0 + x1) / 2, s * (TRENCH_W[1] + 0.5), APRON_Z + 0.7), (abs(x1 - x0), 0.9, 1.6))
    bmesh.ops.rotate(lin, cent=(0, 0, 0), matrix=rot, verts=lin.verts[:])
    objs.append(ss.new_obj("TrenchWalls", lin, grey, smooth=False))

    # Doorways at the foot of the slope: two dark openings with sloped hoods beside the central chute.
    dark, pale = bmesh.new(), bmesh.new()
    for x in (-5.0, 5.0):
        ss.box(dark, (x, -18.6, APRON_Z + 1.5), (2.2, 1.6, 3.0))
        ss.box(pale, (x, -18.0, APRON_Z + 3.9), (2.8, 2.8, 0.35), Matrix.Rotation(math.radians(28), 3, "X"))
        ss.box(pale, (x + (1.3 if x < 0 else -1.3), -18.5, APRON_Z + 1.5), (0.25, 2.2, 3.0))
    # The deck: a steel slab with a round opening, a rounded pipe along its trench edges and a deep beam under them.
    st, blue = bmesh.new(), bmesh.new()
    seg = 64
    outer, inner = [], []
    for i in range(seg):
        a = 2 * math.pi * (i + 0.5) / seg
        k = half / max(abs(math.cos(a)), abs(math.sin(a)))
        outer.append((k * math.cos(a), k * math.sin(a)))
        inner.append((RING_HOLE * math.cos(a), RING_HOLE * math.sin(a)))
    for i in range(seg):
        j = (i + 1) % seg
        for z in (MOUNT_H, top):
            _quad(st, [(*inner[i], z), (*outer[i], z), (*outer[j], z), (*inner[j], z)])
        _quad(st, [(*outer[i], top), (*outer[j], top), (*outer[j], MOUNT_H), (*outer[i], MOUNT_H)])
    for s in (-1, 1):
        ss.box(blue, (s * (half - 0.5), 0, top - 2.2), (0.8, 2 * tw, 4.4))
        ss.box(blue, (0, s * (tw - 0.5), top - 0.9), (2 * half, 0.9, 1.8))
        ss.beam(st, (s * half, -tw, top - 0.1), (s * half, tw, top - 0.1), 1.0)
    # The chute under the front hood lies on the slope down to grade; the other's leg runs down the trench mouth.
    for ang in HOODS:
        m3 = Matrix.Rotation(math.radians(ang), 3, "Z")

        def place(pts, m3=m3):
            return [tuple(m3 @ Vector(p)) for p in pts]
        z0 = MOUNT_H - 0.2
        if ang == -90.0:
            ch = [(11.5, z0 + 1.6), (13.0, z0 + 0.4), (13.2, z0 - 2.2), (19.0, APRON_Z + 3.8), (20.6, APRON_Z + 1.0),
                  (20.6, APRON_Z - 0.2), (12.0, APRON_Z - 0.2), (11.0, z0 - 1.0)]
            objs.append(_hull(place([(x, y, z) for x, z in ch for y in (-1.6, 1.6)]), "CableChute", pan, rot))
        else:
            leg = [(11.5, z0 + 1.4), (13.2, z0 + 0.2), (15.6, APRON_Z + 8.6), (15.6, APRON_Z + 7.4), (11.6, APRON_Z + 7.4)]
            objs.append(_hull(place([(x, y, z) for x, z in leg for y in (-1.6, 1.6)]), "CableLeg", pan, rot))
    for bm_ in (dark, pale, st, blue):
        bmesh.ops.rotate(bm_, cent=(0, 0, 0), matrix=rot, verts=bm_.verts[:])
    # The ring round the opening, left open in the middle: capping its ends would lay two steel discs across the
    # opening and hide the booster's engines from below.
    mtop = MOUNT_H - 3.0
    lip = mtop - 0.3
    ss.lathe(blue, [(RING_HOLE + 0.6, lip), (RING_HOLE + 1.0, lip), (RING_HOLE + 0.4, MOUNT_H - 0.01),
                    (RING_HOLE, MOUNT_H - 0.01), (RING_HOLE + 0.6, lip)], (0, 0, 0), 64)
    objs.append(ss.new_obj("MountDeck", st, mat_panels("DeckPanels", (0.56, 0.53, 0.46)), smooth=False))
    objs.append(ss.new_obj("MountBeams", blue, site.weathered("MountMaroon", (0.085, 0.040, 0.034), (0.16, 0.08, 0.045), 0.6), smooth=False))
    objs.append(ss.new_obj("MountHoods", pale, ss.mat_metal("HoodPale", (0.62, 0.68, 0.70), 0.5, 0.2), smooth=False))
    objs.append(ss.new_obj("MountDoors", dark, concrete("DoorDark", (0.03, 0.03, 0.03)), smooth=False))

    # The flame bucket: pipes side by side, running down each curved face from the ridge to the trench floor.
    fb = bmesh.new()
    n, steps = 34, 10
    wid = 2 * tw / n
    for k in range(n):
        y0 = -tw + (k + 0.5) * wid
        for s in (-1, 1):
            prev = None
            for i in range(steps + 1):
                x = BUCKET[1] * i / steps
                z = bucket_z(x)
                ring = [fb.verts.new((s * x, y0 + wid * 0.5 * math.cos(b), z + wid * 0.45 * math.sin(b)))
                        for b in (math.pi * q / 5 for q in range(6))]
                if prev:
                    for q in range(5):
                        fb.faces.new((prev[q], ring[q], ring[q + 1], prev[q + 1]))
                prev = ring
    bmesh.ops.recalc_face_normals(fb, faces=fb.faces[:])
    bmesh.ops.rotate(fb, cent=(0, 0, 0), matrix=rot, verts=fb.verts[:])
    objs.append(ss.new_obj("FlameBucket", fb, ss.mat_metal("BucketPipes", (0.36, 0.29, 0.21), 0.55, 0.5), smooth=True))
    return objs


def pad_ground():
    """The flats, lagoons, beach and Gulf around the pad out to the horizon (flight16_sky.mat_coast), lowered to sit
    just under the apron's grade, so the ground reads the same from the launch cameras and from above."""
    for ob in ss.build_ground(wet=0.0):        # dry, as on launch day
        if ob.name.startswith(("Pad", "Sea", "Site")):
            bpy.data.objects.remove(ob)          # the apron and farms are built for Pad 2; the Gulf is in the coast
        elif ob.name.startswith("Land"):
            # The flats, as a frame around the apron: a whole plane at this height would cut across the trench.
            mat, z = sky.mat_coast(), ob.location.z + APRON_Z - 0.2
            bpy.data.objects.remove(ob)
            bm = bmesh.new()
            outer, inner = 60000.0, 100.0        # out to the horizon seen from the ship's landing approach
            for (xa, xb, ya, yb) in ((-outer, outer, inner, outer), (-outer, outer, -outer, -inner),
                                     (-outer, -inner, -inner, inner), (inner, outer, -inner, inner)):
                _quad(bm, [(xa, ya, z), (xb, ya, z), (xb, yb, z), (xa, yb, z)])
            ss.new_obj("Land", bm, mat, smooth=False)
        else:
            ob.location.z += APRON_Z - 0.2


# --- Tower, chopsticks, quick disconnect ------------------------------------------------------------------------------
def build_tower2(lights=True):
    return site.build_tower(TOWER, APRON_Z, CROWN_H, lights)


def build_chopsticks(arm_z, closure, arm_x=ARM_X):
    """The carriage at arm_z with its two arms, open (closure 0) to closed (1); site.set_arms swings them after."""
    arms, _ = site.build_arms(TOWER, arm_z, arm_x, ARM_HALF, CHORD_UP, RAIL_TOP, SLED_H, ARM_TIP_Y, TOWER["h"] - CROWN_H)
    site.set_arms(arms, closure)
    return arms


def build_ship_qd(swung_in=1.0):
    """The ship quick disconnect arm; its plate meets the ship's aft end just above the booster."""
    arm, _ = site.build_ship_qd(TOWER, REST_Z + BOOSTER_H + 2.2, HULL_R)
    site.swing_qd(arm, swung_in)
    return arm


# --- Deluge -------------------------------------------------------------------------------------------------------------
def bucket_z(x):
    """Height of the flame bucket's surface at x along the trench: steep at the ridge, curving out flat at the foot."""
    h, reach = BUCKET
    return 0.4 + (h - 0.4) * max(0.0, 1.0 - abs(x) / reach) ** 2


def build_water():
    """The deluge: it runs down both faces of the flame bucket and out along the trench, and off the deck's ring."""
    def bed(x):
        return max(trench_floor(x), bucket_z(x) if abs(x) < BUCKET[1] else 0.0)
    return site.Deluge(TRENCH_ANG, MOUNT_H, RING_HOLE, APRON_Z, bed, trench_half_width, TRENCH_ENDS[1], HOODS)


def build_trench_steam(seed=11, pad_ring=True, trench_from=20.0, big=1.0):
    """Steam pouring out both ends of the flame trench and rolling up into tall banks either side of the pad, white
    outside and lit orange near the fire (the static fire and liftoff in SpaceX's "Critical Path")."""
    rnd = random.Random(seed)
    mat = exhaust.mat_steam((0.0, 0.0, APRON_Z + 4.0))
    out = []
    for i in range(16):
        k = i // 2
        x = (1 if i % 2 == 0 else -1) * (trench_from + 12.0 * k + rnd.uniform(-3, 3))
        rr = (13.0 + 3.2 * k + rnd.uniform(-2, 3)) * big
        wx, wy = trench_world((x, rnd.uniform(-5, 5) * (1 + 0.5 * k)))
        ob = exhaust._puff(f"Trench{i}", mat)
        ob["full"] = (wx, wy, APRON_Z + rr * (0.5 + 0.08 * k), rr * 1.35, rr * 1.2, rr * 1.05, k)
        out.append(ob)
    for i in range(8 if pad_ring else 0):                   # a low skirt of steam over the apron
        a = 2 * math.pi * (i + rnd.uniform(-0.3, 0.3)) / 8
        rr, d = rnd.uniform(9, 14), rnd.uniform(38, 60)
        ob = exhaust._puff(f"PadSteam{i}", mat)
        ob["full"] = (d * math.cos(a), d * math.sin(a), APRON_Z + rr * 0.25, rr * 1.6, rr * 1.6, rr * 0.7, i % 4 + 4)
        out.append(ob)
    return out


def pad_cloud(*sources, voxel=1.7, fire=True, density=0.30, near=False):
    """The steam and vapour round the pad as one voxel cloud (flight16_cloud), lit from the trench when it burns."""
    mat = cloud.mat_cloud("PadCloud", 0.7 if near else density, fine=0.34 if near else 0.22, fires=[(*trench_world((x, 0.0)), APRON_Z + 7.0) for x in (-62.0, -36.0, 36.0, 62.0)] + [(0.0, 0.0, MOUNT_H + 2.0)] if fire else ())
    if near:                                               # the close shot sees less of it, so it gets finer voxels
        return cloud.Cloud("PadCloud", (-75.0, -75.0, APRON_Z - 1.0), (105.0, 105.0, 110.0), 0.75, mat, sources)
    return cloud.Cloud("PadCloud", (-245.0, -245.0, APRON_Z - 1.0), (245.0, 245.0, 235.0 if fire else 62.0), voxel, mat, sources)


def loading_fog(clear=None, voxel=1.0):
    """The fog that covers the whole site while propellant loads (Ram, Dec 29, 2026), from the farm out past the pad."""
    return cloud.FogBank((-345.0, -190.0, APRON_Z - 1.5), (195.0, 200.0, APRON_Z + 36.0), voxel, APRON_Z,
                         tuple(site.farm_point(100.0, 10.0))[:2], sky.sun_vector(*sky.PAD_SUN), clear=clear)


def hull_sheath(k=1.0):
    """Vapour sliding down the loaded booster."""
    sheath = site.Sheath(HULL_R, REST_Z + 1.0, REST_Z + 64.0, k=k)
    return cloud.Cloud("Sheath", (-27.0, -22.0, REST_Z - 9.0), (16.0, 16.0, REST_Z + 150.0), 0.55,
                       cloud.mat_cloud("SheathCloud", 0.55, fine=0.6), (sheath.at,), 0.9)


def build_trench_fire(light=1.0):
    """The fire leaving both mouths of the trench: it fills the mouth under the deck and rides up the end ramps."""
    mat = exhaust.mat_fire(0.13 * light)
    out = []
    for s in (-1, 1):
        for (x, z, sx, sy, sz) in ((13.0, 7.0, 10.0, 8.5, 6.5), (27.0, 8.5, 14.0, 9.5, 7.0), (43.0, 12.0, 14.0, 11.0, 8.0), (62.0, 8.0, 17.0, 17.0, 7.0)):
            ob = exhaust._puff("TrenchFire", mat)
            wx, wy = trench_world((s * x, 0.0))
            ob.location, ob.scale, ob.rotation_euler.z = (wx, wy, z), (sx, sy, sz), TRENCH_ANG
            out.append(ob)
        L = bpy.data.objects.new("FireLight", bpy.data.lights.new("FireLight", "POINT"))
        L.data.color, L.data.shadow_soft_size = (1.0, 0.36, 0.01), 6.0
        L["full"] = 1.0e5 * light
        L.location = (*trench_world((s * 24.0, 0.0)), APRON_Z + 6.0)
        bpy.context.collection.objects.link(L)
        out.append(L)
    return out


def _burn(fire, t, h):
    """The trench fire comes up with the engines and dies away as the stack climbs off the pad."""
    heat = min(1.0, max(0.0, (t - T_IGNITION - 0.4) / 0.8)) * math.exp(-max(0.0, h - 15.0) / 45.0)
    heat *= 0.86 + 0.14 * exhaust.rattle(0.7 * t, 9.0)[1]            # it flares and gutters
    for o in fire:
        if o.type == "LIGHT":
            o.data.energy = o["full"] * heat
        o.hide_render = heat <= 0.01
    return heat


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


BELL = {"booster": (2.5, 0.34), "ship": (3.3, 0.60)}     # thin-air plumes: how fast they open, how bright at the bells


class Stack:
    """Booster and ship under their own roots, each with plume sets that the film switches per frame."""

    def __init__(self, sea_level=True, booster_len=60.0, ship_len=40.0, light_scale=1.0, ship_sea_level=None,
                 fwd_fold=0.0, thin_air=False, bell_spread=None, rough=0.0):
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
            length = booster_len if key == "33" else booster_len * 0.8
            if sea_level:
                objs = exhaust.build_column(eng, length, 1.0 if key == "33" else 0.8, rough)
            else:
                objs = exhaust.build_bell(eng, booster_len, bell_spread or BELL["booster"][0], BELL["booster"][1],
                                          len(eng) / 33.0)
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
            if thin_air:
                objs = exhaust.build_bell(eng, ship_len, *BELL["ship"], 0.3)
            else:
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


def stand(stack):
    """The stack on the mount, frosted, the ship's black tiles facing away from the tower ("Critical Path", 1321 s)."""
    frost(stack)
    stack.root.location = (0, 0, REST_Z)
    stack.ship_root.rotation_euler.z = SHIP_CATCH_YAW


def frost(stack):
    """Loaded with cold propellant, the booster's tanks are frosted white from launch well into the climb."""
    m = bpy.data.materials.get("Frost") or ss.mat_metal("Frost", (0.80, 0.82, 0.85), 0.75, 0.0, 0.25)
    for o in stack.booster_root.children_recursive:
        if o.type == "MESH":
            for sl in o.material_slots:
                if sl.material and sl.material.name.startswith("Stainless"):
                    sl.material = m


def scorched(stack):
    """After staging and the fall the booster's steel is dulled by soot and heat. Clean steel would mirror an even sky so
    well that the hull vanished against it."""
    m = ss.mat_metal("ScorchedSteel", (0.46, 0.45, 0.44), 0.42, 0.78, 0.12, streak=True)
    for o in stack.booster_root.children_recursive:
        if o.type == "MESH":
            for sl in o.material_slots:
                if sl.material and sl.material.name.startswith("Stainless"):
                    sl.material = m


def hide_booster(stack):
    for o in [stack.booster_root] + list(stack.booster_root.children_recursive):
        o.hide_render = True


def hide_ship(stack):
    for o in [stack.ship_root] + list(stack.ship_root.children_recursive):
        o.hide_render = True


# --- Shots ------------------------------------------------------------------------------------------------------------
def pad_set(arm_z=None, closure=0.0, qd=1.0, sun=sky.PAD_SUN, clouds=False, released=False):
    sky.pad_world(*sun, clouds=clouds)
    pad_ground()
    build_pad2()
    build_tower2()
    arms = build_chopsticks(arm_z if arm_z else ARM_Z, closure)
    ship_qd = build_ship_qd(qd if qd is not None else 0.0)
    top = site.build_mount_top(TRENCH_ANG, MOUNT_H, RING_HOLE, HULL_R, REST_Z, HOODS)
    site.release(top, 1.0 if released else 0.0)
    return arms, ship_qd, top


def let_go(pad, t):
    """The pad lets the stack go: the ship's disconnect plate draws back in the last second, at T-0 the clamps drop back
    under their shields and the booster's disconnects draw into their hoods, and once the ship is past, its arm swings."""
    _, ship_qd, top = pad
    smooth = lambda q: q * q * (3 - 2 * q)  # noqa: E731
    a, b = ARM_SWING
    site.pose_qd(ship_qd, smooth(min(1.0, max(0.0, (t - T_ARM_AWAY) / 0.8))), smooth(min(1.0, max(0.0, (t - a) / (b - a)))))
    site.release(top, (t + 0.15) / 0.9)


EXPOSURE = {"site_road": 0.35, "stand_lower": 0.5, "stand_touch": 0.0, "stand_away": 0.5, "return_road": 1.4, "return_home": 0.3, "ship_qd": -0.9, "arm_away": -1.2, "fin_steer": -0.2, "fin_air": -0.2, "flap_steer": -0.3, "booster_rails": 0.4, "ship_rails": 0.4, "fuel_site": 0.15, "fuel_frost": -0.2, "fuel_topping": -0.4, "liftoff_wide": -0.7, "pad_drone": 0.15, "deluge_top": -0.05, "deluge": -1.2, "release": -1.2, "rise_below": -1.6, "hot_staging": -0.2, "boostback": -0.2, "booster_fall": -0.1, "booster_glide": -0.6,
            "orbit_burn": -0.1, "ship_orbit": -0.1, "pez_deploy": -0.1, "sat_unfold": -0.1, "deorbit_burn": -0.2, "reentry": -0.6, "reentry_flapcam": 0.0,
            "ship_flip": -0.3, "ship_landing": -0.3, "ship_catch": -0.3}


def track(pos, target, lens, fstop=0.0):
    cam = ss.camera(pos, target, lens, fstop)
    cam.data.clip_end = 1.0e7                         # the Earth is 70-100 km below in the high shots
    return cam


def track_shaken(pos, target, lens, t, amount=1.0):
    """track(), with the ground shaking under the camera. amount 1 throws the picture about 1.5% of its width."""
    k = amount * exhaust.shake(t, T_IGNITION)
    across, up, roll = exhaust.rattle(t)
    a, b = Vector(pos), Vector(target)
    d = b - a
    side = d.cross(Vector((0.0, 0.0, 1.0))).normalized()
    size = k * 0.015 * d.length * 24.89 / lens
    cam = track(pos, tuple(b + side * (across * size) + Vector((0.0, 0.0, up * size))), lens)
    cam.rotation_euler.rotate_axis("Z", math.radians(0.55 * roll * k))
    return cam


def film_s(name, t):
    """Seconds of film since the shot started."""
    return (t - SHOTS_T0[name]) / PACE.get(name, 1.0)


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


CLOUDY = ("fuel_site", "fuel_frost", "fuel_topping", "pad_drone", "pad_wide", "deluge_top", "deluge", "liftoff_wide", "ship_qd", "release", "arm_away",
          "rise_below", "clear_tower", "fin_air", "booster_glide")            # shots with a voxel cloud in them


NIGHT_SITE = tuple(CAPTIONS)     # the rollout film's night sets: many lamps, so its bounce settings and light tree


def night_site(sc):
    sc.max_bounces, sc.diffuse_bounces, sc.glossy_bounces, sc.transparent_max_bounces = 5, 3, 3, 8
    ss.setp(sc, "use_light_tree", True)
    bpy.context.scene.render.use_persistent_data = True


def march_clouds(sc):
    ss.setp(sc, "volume_biased", True)
    ss.setp(sc, "volume_step_rate", 10.0)
    ss.setp(sc, "volume_max_steps", 96)
    sc.volume_bounces = 0


def march_air(sc):
    """Close to the camera the jets through the grid fin are finer than a pad-sized cloud's marching steps."""
    ss.setp(sc, "volume_step_rate", 2.0)
    ss.setp(sc, "volume_max_steps", 320)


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
        if name in CLOUDY:                            # four times faster on the big clouds, and it looks the same
            march_clouds(sc)
        if not gpu:                                   # CPU: fewer bounces, the temporal denoise covers the noise
            sc.max_bounces, sc.diffuse_bounces, sc.glossy_bounces = 4, 2, 2
            sc.transmission_bounces, sc.transparent_max_bounces, sc.volume_bounces = 2, 6, 0
        if name in NIGHT_SITE:
            night_site(sc)
        if gpu:
            use_gpu(sc)
        if oidn:
            sc.use_denoising = True
            sc.denoiser = "OPENIMAGEDENOISE"
        d = out / name
        d.mkdir(parents=True, exist_ok=True)
        pace = PACE.get(name, 1.0)
        n = int(round((t1 - t0) / pace * fps))
        frames = []
        for f in range(0, n, step):
            t = t0 + f / fps * pace
            pose(t)
            path = d / f"{f + 1:04d}.png"
            frames.append(telemetry(t, name) | {"file": path.name})
            if path.exists():
                continue
            bpy.context.scene.render.filepath = str(path.resolve())
            bpy.ops.render.render(write_still=True)
            print(f"= {path}", flush=True)
        (d / "telemetry.json").write_text(json.dumps(frames, indent=1))
        meta.append(name)
    order = [s[0] for s in SHOTS if (not only or s[0] in only)]
    (out / "shots.json").write_text(json.dumps({"order": order, "fps": fps}, indent=1))


def telemetry(t, name=""):
    stage = t >= T_STAGE_SEP
    return ({"fuel": {k: round(v, 4) for k, v in fuel.fill(t).items()}} if name in FUEL_SHOTS else {}) | (
        {"caption": CAPTIONS[name]} if name in CAPTIONS else {}) | {
        "t": round(t, 3),
        "booster_lit": booster_engines_lit(t),
        "ship_lit": ship_engines_lit(t),
        "booster_speed": round(lerp_keys(BOOSTER_SPEED, t) if stage else lerp_keys(STACK_SPEED, max(0, t))),
        "booster_alt": round(lerp_keys(BOOSTER_ALT, t) if stage else lerp_keys(STACK_ALT, max(0, t)), 1),
        "ship_speed": round(lerp_keys(SHIP_SPEED, max(0, t))),
        "ship_alt": round(lerp_keys(SHIP_ALT, max(0, t)), 1),
    }


def _noise_w(t, speed_steam=0.15, speed_plume=1.5, heat=None):
    exhaust.animate(t, heat)
    for name, speed in (("Steam", speed_steam), ("PlumeVolume", speed_plume), ("ShipPlumeVolume", speed_plume),
                        ("ShipPlumeVolumeAir", 4.0)):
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


def shot_deluge():
    pad = pad_set(qd=1.0)
    stack = Stack(booster_len=14.0, light_scale=0.08)   # the plume strikes the deluge plate under the ring
    stack.root.location = (0, 0, REST_Z)
    water = build_water()
    steam = pad_cloud(exhaust.Billows(trench_world, APRON_Z, 34.0, 40, t_end=2.0, big=0.7).at)     # past both mouths
    fire = build_trench_fire(0.10)
    for (x, y, z, e) in ((5.5, 5.5, 14.0, 3000.0), (-5.5, -5.5, 14.0, 3000.0), (14.0, 0.0, 6.0, 5000.0)):
        L = bpy.data.objects.new("Flood", bpy.data.lights.new("Flood", "AREA"))
        L.data.energy, L.data.size, L.data.color = e, 3.0, (0.95, 0.97, 1.0)
        L.location = (x, y, z)
        L.rotation_euler = (Vector((0, 0, 5.0)) - Vector((x, y, z))).to_track_quat("-Z", "Y").to_euler()
        bpy.context.collection.objects.link(L)             # pad floodlights under the mount
    # Lamps in the mount's round opening, shining up at the engines and the bore: without them the opening, the
    # booster's base and its bells show as a black hole above the water until the engines light.
    bore = []
    for (x, y, e, rot) in ((0.0, 0.0, 9000.0, 0.0), (3.5, 0.0, 2500.0, 0.6), (-3.5, 0.0, 2500.0, -0.6)):
        L = bpy.data.objects.new("BoreLamp", bpy.data.lights.new("BoreLamp", "AREA"))
        L.data.energy, L.data.size, L.data.color = e, 4.0, (1.0, 0.95, 0.88)
        L.location = (x, y, MOUNT_H - 4.5)
        L.rotation_euler = (math.pi, rot, 0.0)             # facing up, the side lamps leaning out to the bore walls
        ss.setp(L, "visible_camera", False)
        bpy.context.collection.objects.link(L)
        bore.append((L, e))

    def pose(t):
        h = liftoff_height(t)
        stack.root.location = (0, 0, REST_Z + h)
        bk = booster_key(t)
        grow = min(1.0, max(0.05, (t - T_IGNITION) / 1.5)) * (1.0 + min(1.5, h / 10.0))
        stack.show(bk, None, grow)
        steam.set(t)
        heat = _burn(fire, t, h)
        for L, e in bore:                                  # the fire outshines the lamps once the engines are lit
            L.data.energy = e * (1.0 - 0.95 * heat)
        water.set(0.0, t - T_DELUGE, 1.0 - 0.35 * heat)    # and the exhaust tears into the water
        let_go(pad, t)
        _noise_w(t, heat=heat)
        # In the trench on the water's edge, looking up the flame bucket at the ring and the booster's engines.
        track_shaken((*trench_world((15.5, -6.0)), 4.6), (*trench_world((-1.0, 1.0)), REST_Z - 4.0 + 0.5 * h), 15.0, t, 0.9)
    return pose


def shot_pad_drone():
    """The drone view of the site in "Critical Path" (69 s): the loaded stack on the mount in front of the tower, the
    deluge farm behind its wall beside them, and the propellant farm venting along the road."""
    pad_set(qd=1.0)
    stack = Stack(booster_len=14.0)
    stand(stack)
    stack.show(None, None)
    vapour = site.build_farm_vapour(APRON_Z)
    sheath = hull_sheath()

    def pose(t):
        site.drift(vapour, t)
        sheath.set(t)
        _noise_w(t, heat=0.0)
        k = (t - SHOTS_T0["pad_drone"]) / 6.0
        a = math.radians(238.0 + 9.0 * k)                   # circling slowly round the front of the pad
        track((20.0 + 240.0 * math.cos(a), 20.0 + 240.0 * math.sin(a), 222.0 - 12.0 * k), (30.0, 28.0, 62.0 - 4.0 * k), 22.5)
    return pose


def shot_pad_wide():
    """The broadcast's view before liftoff: the stack on the pyramid mount, low from across the flats."""
    pad_set(qd=1.0)
    stack = Stack(booster_len=14.0)
    stand(stack)
    stack.show(None, None)
    vapour = site.build_farm_vapour(APRON_Z)
    sheath = hull_sheath()

    def pose(t):
        site.drift(vapour, t)
        sheath.set(t)
        _noise_w(t, heat=0.0)
        k = (t - SHOTS_T0["pad_wide"]) / 4.0
        track((4.0 * k, -335.0 + 12.0 * k, APRON_Z + 2.5), (6.0, 0.0, 57.0), 25.5)
    return pose


def shot_deluge_top():
    """Straight down from a drone, as SpaceX filmed the deluge test: the trench runs first, then the ring on the deck
    throws its petals of water out over the slopes. The stack stands in the ring."""
    pad_set(qd=1.0)
    stack = Stack(booster_len=14.0)
    stand(stack)
    stack.show(None, None)
    water = build_water()
    sheath = hull_sheath(0.6)

    def pose(t):
        water.set(t - T_RING, t - T_DELUGE)
        sheath.set(t)
        _noise_w(t, heat=0.0)
        k = (t - SHOTS_T0["deluge_top"]) / 3.1
        track((-26.0 + 3.0 * k, -58.0, 96.0 + 5.0 * k), (2.0, 1.0, 14.0), 24.0)
    return pose


def shot_liftoff_wide():
    """From far out on the flats, wide enough for the whole site (Ram, Dec 30): fire and steam race out low from both ends
    of the trench, and only then climb, slowly, while the stack lifts between the banks."""
    pad = pad_set(qd=1.0)
    stack = Stack(booster_len=60.0, rough=1.0)
    stand(stack)
    steam = pad_cloud(exhaust.Billows(trench_world, APRON_Z).at)
    fire = build_trench_fire(1.6)
    sheath = hull_sheath()

    def pose(t):
        h = liftoff_height(t)
        stack.root.location = (0, 0, REST_Z + h)
        stack.show(booster_key(t), None, 1.0)
        let_go(pad, t)
        steam.set(t)
        sheath.set(t, h)
        _noise_w(t, heat=_burn(fire, t, h))
        track_shaken((-255.0, -560.0, APRON_Z + 3.5), (2.0, 0.0, 108.0), 24.0, t, 0.25)
    return pose


RELEASE_CAM = ((-12.6, 0.4, MOUNT_H + 5.2), (-3.4, -5.3, MOUNT_H + 2.9), 27.0)     # square across the gap the disconnect crosses


def shot_release():
    """A pad camera on the mount's deck: the engines at full thrust below the ring, the clamps letting go and dropping
    under their shields, the booster's disconnect drawing back into its hood and the door swinging down."""
    pad = pad_set(qd=1.0)
    stack = Stack(booster_len=40.0, light_scale=0.12, rough=1.0)
    stand(stack)
    steam = pad_cloud(exhaust.Billows(trench_world, APRON_Z, 32.0).at)
    fire = build_trench_fire(0.3)
    ice = site.IceFall(HULL_R, REST_Z + 3.0, REST_Z + 40.0)

    def pose(t):
        h = liftoff_height(t)
        stack.root.location = (0, 0, REST_Z + h)
        stack.show("33", None, 1.0)
        let_go(pad, t)
        ice.set(t, liftoff_height, MOUNT_H)
        steam.set(t)
        _noise_w(t, heat=_burn(fire, t, h))
        track_shaken(RELEASE_CAM[0], RELEASE_CAM[1], RELEASE_CAM[2], t, 0.8)
    return pose


def _liftoff(qd_light, cams, amount, rough=1.0, length=110.0):
    """A liftoff shot: the stack, the steam, the falling ice and the pad letting go, seen by cams(t, h) -> pos, aim, lens."""
    pad = pad_set(qd=1.0)
    stack = Stack(booster_len=length, light_scale=qd_light, rough=rough)
    stand(stack)
    steam = pad_cloud(exhaust.Billows(trench_world, APRON_Z).at)
    fire = build_trench_fire(0.5)
    ice = site.IceFall(HULL_R, REST_Z + 6.0, REST_Z + 62.0)
    sheath = hull_sheath(0.4)

    def pose(t):
        h = liftoff_height(t)
        stack.root.location = (0, 0, REST_Z + h)
        stack.show("33" if t > T_IGNITION + 1.5 else None, None, 1.0)
        let_go(pad, t)
        ice.set(t, liftoff_height, MOUNT_H)
        steam.set(t)
        sheath.set(t, h)
        _noise_w(t, heat=_burn(fire, t, h))
        track_shaken(*cams(t, h), t, amount)
    return pose


QD_Z = REST_Z + BOOSTER_H + 3.2            # height of the ship's quick disconnect plate


def shot_ship_qd():
    """Beside the end of the ship's disconnect arm: the plate lets go, slides back with its hoses, and the ship is free."""
    def cams(t, h):
        k = film_s("ship_qd", t) / 4.3
        return (12.5 - 1.5 * k, 13.5, QD_Z + 5.0), (-0.6, 6.6 + 0.6 * k, QD_Z + 0.2), 34.0
    return _liftoff(0.4, cams, 0.5)


def shot_arm_away():
    """Level with the arm: the frosted booster rushes up past it while it swings aside, then the fire comes by."""
    def cams(t, h):
        k = film_s("arm_away", t) / 4.0
        return (54.0, 34.0 - 4.0 * k, QD_Z + 9.0), (1.0, 7.0, QD_Z - 1.0 + 3.0 * k), 30.0
    return _liftoff(1.0, cams, 0.8, length=150.0)


def shot_rise_below():
    pad = pad_set(qd=1.0)
    stack = Stack(booster_len=110.0, rough=1.0)
    stand(stack)
    blast = exhaust.GroundBlast(MOUNT_H + 0.5, liftoff_height, RING_HOLE + 2.0, view=math.atan2(-100.0, -62.0))
    steam = pad_cloud(exhaust.Billows(trench_world, APRON_Z).at, blast.at, near=True)
    fire = build_trench_fire(0.8)
    ice = site.IceFall(HULL_R, REST_Z + 6.0, REST_Z + 62.0)
    sheath = hull_sheath(0.5)

    def pose(t):
        h = liftoff_height(t)
        stack.root.location = (0, 0, REST_Z + h)
        stack.show("33", None, 1.0)
        let_go(pad, t)
        ice.set(t, liftoff_height, MOUNT_H)
        steam.set(t)
        sheath.set(t, h)
        _noise_w(t, heat=_burn(fire, t, h))
        # A long lens from the ground in front of the mount, following the lit engines up the tower, as in the
        # slow-motion liftoff close-ups.
        track_shaken((-62.0, -100.0, APRON_Z + 3.0), (0.0, 0.0, REST_Z + h - 5.0), 36.0, t, 1.2)
    return pose


def shot_clear_tower():
    pad = pad_set(qd=1.0)
    stack = Stack(booster_len=170.0, rough=0.8)
    stand(stack)
    blast = exhaust.GroundBlast(MOUNT_H + 0.5, liftoff_height, RING_HOLE + 2.0)
    steam = pad_cloud(exhaust.Billows(trench_world, APRON_Z, n=290, t_end=11.5).at, blast.at)
    fire = build_trench_fire(0.8)
    ice = site.IceFall(HULL_R, REST_Z + 6.0, REST_Z + 62.0)
    sheath = hull_sheath()
    aim = Vector()

    def pose(t):
        h = liftoff_height(t)
        stack.root.location = (0, 0, REST_Z + h)
        stack.show("33", None, 1.0)
        let_go(pad, t)
        ice.set(t, liftoff_height, MOUNT_H)
        steam.set(t)
        sheath.set(t, h)
        _noise_w(t, heat=_burn(fire, t, h))
        # Wide enough to keep the climbing banks of steam in the frame, then tilting up after the stack.
        aim[:] = (0.0, 0.0, 88.0 + 0.72 * max(0.0, h - 30.0))
        track_shaken((-300.0, -330.0, APRON_Z + 3.0), tuple(aim), 20.0, t, 0.5)
    return pose


# --- Propellant loading -------------------------------------------------------------------------------------------------
def _frost_booster(stack):
    """The booster's steel frosting over as its tanks fill; returns the material that fuel.set_frost moves."""
    m = fuel.climbing_frost()
    for o in stack.booster_root.children_recursive:
        if o.type == "MESH":
            for sl in o.material_slots:
                if sl.material and sl.material.name.startswith("Stainless"):
                    sl.material = m
    stack.root.location = (0, 0, REST_Z)
    stack.ship_root.rotation_euler.z = SHIP_CATCH_YAW
    return m


def shot_site_road():
    """Before loading starts: down Highway 4 from its turning circle, over the air separation unit, past the farms'
    black wall and Starhopper, to the stack on the pad."""
    pad_set(qd=1.0)
    stack = Stack(booster_len=14.0)
    stack.show(None, None)
    m = highway.frame((0, 0), 0)
    # film s, camera and aim in the farm frame
    keys = [(0.0, (672.0, 268.0, 74.0), (480.0, 150.0, 34.0)), (4.0, (560.0, 300.0, 74.0), (400.0, 135.0, 30.0)),
            (8.0, (370.0, 270.0, 62.0), (160.0, 85.0, 40.0)), (12.0, (235.0, 225.0, 44.0), (45.0, 45.0, 58.0))]

    def pose(t):
        s = film_s("site_road", t)
        cam, aim = (m @ Vector([glide([(k[0], k[i][j]) for k in keys], s) for j in range(3)]) for i in (1, 2))
        track(tuple(cam), tuple(aim), 20.0)
    return pose


def shot_fuel_site():
    """Loading starts at T-36 minutes, seen from the drone: vapour rises off the farm and rolls out over the site."""
    pad_set(qd=1.0)
    stack = Stack(booster_len=14.0)
    cold = _frost_booster(stack)
    stack.show(None, None)
    bank = loading_fog()

    def pose(t):
        s = film_s("fuel_site", t)
        k = s / 5.0
        bank.set(s, 0.12 + 0.88 * k)
        fuel.set_frost(cold, REST_Z, t)
        _noise_w(s, heat=0.0)
        a = math.radians(226.0 + 8.0 * k)
        track((20.0 + 270.0 * math.cos(a), 20.0 + 270.0 * math.sin(a), 178.0 - 10.0 * k), (4.0, 28.0, 60.0), 22.5)
    return pose


FUEL_AZ = -128.0                           # degrees: where the camera stands, round the stack
# (film s, height looked at above the booster's foot, m of height in the picture)
FUEL_MOVES = [(0.0, 30.0, 76.0), (1.0, 30.0, 76.0), (5.5, 46.0, 80.0), (8.5, 62.0, 146.0), (10.0, 62.0, 146.0)]


def shot_fuel_frost():
    """Half an hour of loading in ten seconds: frost climbs the booster behind the rising propellant, and the camera
    climbs with it and draws back to the whole stack."""
    pad_set(qd=1.0)
    stack = Stack(booster_len=14.0)
    cold = _frost_booster(stack)
    stack.show(None, None)
    n = (math.cos(math.radians(FUEL_AZ)), math.sin(math.radians(FUEL_AZ)))
    # Low in front of the stack, so the frost shows, and at its full height behind it.
    bank = loading_fog(lambda x, y: 1.0 - 0.80 * cloud._step(x * n[0] + y * n[1], -26.0, 4.0))

    def pose(t):
        s = film_s("fuel_frost", t)
        fuel.set_frost(cold, REST_Z, t)
        bank.set(s, 1.0)
        _noise_w(s, heat=0.0)
        z = REST_Z + glide([(a, b) for a, b, _ in FUEL_MOVES], s)
        high = glide([(a, c) for a, _, c in FUEL_MOVES], s)
        lens = 40.0
        d = high * lens / 14.0                                 # the camera's frame is 24.89 x 14 mm
        across = Vector((-n[1], n[0], 0.0)) * (0.10 * high * 16.0 / 9.0)        # leaves room for the panel on the left
        a = Vector((n[0] * d, n[1] * d, 0.05 * d))
        p = Vector((0.0, 0.0, z)) - across + a
        p.z = max(p.z, APRON_Z + 4.0)
        track(tuple(p), tuple(Vector((0.0, 0.0, z)) - across), lens)
    return pose


def shot_fuel_topping():
    """T-4:28 on the webcast: the frosted stack from across the flats, standing in the bank of vapour, tanks nearly full."""
    pad_set(qd=1.0)
    stack = Stack(booster_len=14.0)
    stand(stack)
    stack.show(None, None)
    bank = loading_fog()
    sheath = hull_sheath()

    def pose(t):
        s = film_s("fuel_topping", t)
        bank.set(s, 1.0)
        sheath.set(s)
        _noise_w(s, heat=0.0)
        track((8.0 - 1.0 * s, -335.0 + 2.5 * s, APRON_Z + 2.5), (-4.0, 0.0, 60.0), 25.5)
    return pose


def high_world(alt_m, sun_el=sky.PAD_SUN[0], sun_az=sky.PAD_SUN[1], down=(0.0, 0.0, -1.0), seed=0.0,
               coast_x=sky.GULF_COAST_X):
    """Sky and Earth for a vehicle alt_m up (ascent, hot staging, boostback, re-entry): the sky darkens with altitude,
    the limb glows on the sun's side and fades on the far side, and the Earth below is a true-size curved cap
    (flight16_sky.altitude_world). Ram's v2 notes, Dec 23, 2026."""
    return sky.altitude_world(alt_m, sky.sun_vector(sun_el, sun_az), down=down, seed=seed,
                              coast_x=coast_x if alt_m < 150000.0 else None)


def pitch_over(t):
    """How far the climbing stack leans over toward the east, degrees off vertical (game assumption)."""
    return lerp_keys([(10, 0), (40, 14), (80, 38), (140, 58), (170, 64), (250, 78)], t)


def lean(stack, t):
    """Lean the stack along its flight path. Returns the unit vector along its axis."""
    a = math.radians(pitch_over(t))
    stack.root.rotation_euler = (0.0, a, 0.0)
    return Vector((math.sin(a), 0.0, math.cos(a)))


def flown(t0, t):
    """Metres covered over the ground since t0, at the speed on the clock."""
    return lerp_keys(SHIP_SPEED, (t0 + t) / 2) / 3.6 * math.sin(math.radians(pitch_over(t))) * (t - t0)


def chase(target, az_deg, el_deg, dist, lens):
    """A chase camera circling the vehicle, so the land and sky swing past behind it."""
    a, e = math.radians(az_deg), math.radians(el_deg)
    d = Vector((math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e)))
    return track(tuple(Vector(target) + d * dist), tuple(target), lens)


def shot_ascent():
    """Climbing out over the Gulf on all 33 engines, the plume already opening out, the coast falling away behind."""
    high_world(17500, coast_x=-9000.0)
    stack = Stack(sea_level=False, booster_len=190.0, thin_air=True, bell_spread=0.8)
    frost(stack)
    t0 = SHOTS_T0["ascent"]

    def pose(t):
        u = lean(stack, t)
        stack.show("33", None, 1.0)
        _noise_w(t)
        sky.fly_over(flown(t0, t))
        k = (t - t0) / 4.0
        chase(u * 25.0, -100.0 + 16.0 * k, 5.0 + 4.0 * k, 360.0, 34.0)
    return pose


def shot_hot_staging():
    """Hot staging about 56 km up: the booster drops to three engines, the ship lights inside the vented ring and
    pulls away. Fire bursts out sideways through the ring, and with almost no air outside both plumes open into huge
    torn clouds. The Earth slides by underneath
    at the vehicle's real speed while the camera circles."""
    high_world(56000, coast_x=-45000.0)
    stack = Stack(sea_level=False, booster_len=240.0, ship_len=170.0, ship_sea_level=False, thin_air=True)
    glow = bpy.data.objects.new("StagingGlow", bpy.data.lights.new("StagingGlow", "POINT"))
    glow.data.color = (1.0, 0.55, 0.25)
    glow.data.shadow_soft_size = 4.0
    bpy.context.collection.objects.link(glow)
    glow.parent = stack.root
    burst = exhaust.StagingBurst(stack.root, BOOSTER_H - 1.5)
    t0 = SHOTS_T0["hot_staging"]

    def pose(t):
        u = lean(stack, t)
        sep = max(0.0, t - T_STAGE_SEP - 0.6)
        stack.ship_root.location = (0, 0, BOOSTER_H + 2.6 * sep * sep + 1.5 * sep)
        stack.booster_root.rotation_euler = (math.radians(2.2 * sep * sep), 0, 0)   # booster starts to swing away
        stack.show(booster_key(t), ship_key(t), 1.0)
        on = T_STAGE_SEP <= t < T_STAGE_SEP + 3.0
        glow.hide_render = not on
        glow.location = (0, 0, BOOSTER_H + 0.5 + sep)
        glow.data.energy = 9.0e5 * (0.8 + 0.2 * exhaust.rattle(t, 3.0)[0]) * max(0.35, 1.0 - (t - T_STAGE_SEP) / 2.0) if on else 0
        burst.set(t - T_STAGE_SEP)
        _noise_w(t)
        sky.fly_over(flown(t0, t))
        k = (t - t0) / 5.0
        chase(u * (BOOSTER_H - 14.0 + 1.2 * sep * sep), -104.0 + 20.0 * k, 5.0 + 4.0 * k, 330.0, 32.0)
    return pose


def shot_ship_ascent():
    """The ship pulling away on all six engines, its exhaust a wide bell, the booster turning and falling behind."""
    high_world(59000, coast_x=-52000.0)
    stack = Stack(sea_level=False, booster_len=120.0, ship_len=200.0, ship_sea_level=False, thin_air=True)
    t0 = SHOTS_T0["ship_ascent"]

    def pose(t):
        u = lean(stack, t)
        sep = max(0.0, t - T_STAGE_SEP - 0.6)
        ship_z = BOOSTER_H + 1.5 * sep + 2.6 * sep * sep
        stack.ship_root.location = (0, 0, ship_z)
        stack.booster_root.location = (0.0, -2.0 * sep, -4.0 * sep)
        stack.booster_root.rotation_euler = (math.radians(2.2 * sep * sep), 0, 0)
        stack.show(booster_key(t), ship_key(t), 1.0)
        _noise_w(t)
        sky.fly_over(flown(t0, t))
        k = (t - t0) / 4.0
        chase(u * (ship_z + 6.0), -88.0 + 16.0 * k, 4.0 + 3.0 * k, 270.0, 32.0)
    return pose


def shot_boostback():
    high_world(75000, coast_x=-60000.0)
    stack = Stack(sea_level=False, booster_len=200.0, thin_air=True)
    t0 = SHOTS_T0["boostback"]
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
        sky.fly_over(900.0 * (t - t0))
        k = (t - t0) / 3.5
        chase((0.0, 0.0, 0.0), -152.0 + 14.0 * k, 22.0, 250.0, 34.0)
    return pose


def _lone_booster(**kw):
    """The booster by itself, turning about its middle. Returns (stack, pivot, hide), and hide() goes after every show()."""
    stack = Stack(**kw)
    stack.root.location = (0, 0, -BOOSTER_H / 2)
    pivot = bpy.data.objects.new("Pivot", None)
    bpy.context.collection.objects.link(pivot)
    stack.root.parent = pivot

    def hide():
        for o in [stack.ship_root] + list(stack.ship_root.children_recursive):
            o.hide_render = True
    return stack, pivot, hide


def shot_booster_fall():
    """Engines off, 30 km up: the booster slides back into the atmosphere tail first, leaning on the thickening air, with
    the coast coming up below and the grid fins holding it straight."""
    high_world(26000, coast_x=-7000.0)
    stack, pivot, hide = _lone_booster(sea_level=False, booster_len=20.0)
    t0 = SHOTS_T0["booster_fall"]

    def pose(t):
        s = t - t0
        pivot.rotation_euler = (math.radians(24.0 + 1.6 * math.sin(0.9 * s)), math.radians(16.0 + 1.2 * math.sin(1.3 * s + 1.0)),
                                math.radians(5.0 * s))
        stack.show(None, None)
        hide()
        _noise_w(t)
        sky.fly_over(-420.0 * s)
        ss.set_fins(stack.booster_root, fin_twist(s))
        chase((0.0, 0.0, -4.0), 278.0 + 1.2 * s, 13.0, 205.0 - 5.0 * s, 32.0)
    return pose


def fin_twist(t, amount=1.0):
    """The three grid fins' angles in degrees, in FIN_ANGLES_DEG's order: the two opposite ones work together to lean the
    booster one way or against each other to roll it, the middle one leans it the other way (invented, but small, quick
    corrections as on the onboard views)."""
    lean_y = 9.0 * math.sin(1.9 * t) + 5.0 * math.sin(4.1 * t + 0.7)
    roll = 6.0 * math.sin(1.3 * t + 2.0) + 3.0 * math.sin(3.3 * t)
    lean_x = 10.0 * math.sin(1.6 * t + 1.1) + 5.0 * math.sin(3.7 * t + 2.2)
    return [amount * v for v in (lean_y + roll, lean_x + roll, -lean_y + roll)]


def shot_fin_steer():
    """Riding beside the booster's top 18 km up, looking down its side: the grid fins twist to and fro against the air,
    the booster answers, and the coast swings about far below."""
    high_world(18000, coast_x=-3500.0)
    stack, pivot, hide = _lone_booster(sea_level=False, booster_len=20.0)
    scorched(stack)
    t0 = SHOTS_T0["fin_steer"]
    zf = BOOSTER_H / 2 - FIN_DOWN

    def pose(t):
        s = t - t0
        a, m, b = fin_twist(s - 0.35)                             # the hull answers a moment after the fins move
        pivot.rotation_euler = (math.radians(17.0 + 0.10 * (a - b) / 2), math.radians(13.0 + 0.10 * m), math.radians(0.10 * (a + b)))
        stack.show(None, None)
        hide()
        ss.set_fins(stack.booster_root, fin_twist(s, 1.5))
        sky.fly_over(-300.0 * s)
        pos = Vector((-13.0 + 0.5 * s, -15.5, zf + 9.5 - 0.3 * s))
        track(tuple(Matrix.Rotation(math.radians(13.0), 3, "Y") @ (Matrix.Rotation(math.radians(17.0), 3, "X") @ pos)),
              tuple(pivot.rotation_euler.to_matrix() @ Vector((0.4, -2.6, zf - 2.0))), 22.0)
    return pose


def shot_fin_air():
    """Close beside the middle grid fin, 12 km up (Ram, Dec 30): first edge on, then rising to look down on its lattice.
    The air rushes up through the holes, one jet from each, and swings aside as the fin turns to steer."""
    high_world(12000, coast_x=-3500.0)
    stack, pivot, hide = _lone_booster(sea_level=False, booster_len=20.0)
    scorched(stack)
    t0 = SHOTS_T0["fin_air"]
    zf = BOOSTER_H / 2 - FIN_DOWN
    vapour = air.mat_air()
    jets = [air.FinAir(f"FinAir{i}", a, zf, HULL_R, ss.GRID_FIN, vapour, 0.07 if i == 1 else 0.14, 11.0, pivot, 40 * i)
            for i, a in enumerate(FIN_ANGLES_DEG)]

    def pose(t):
        s = t - t0
        a, m, b = fin_twist(s - 0.35, 1.3)
        pivot.rotation_euler = (math.radians(20.0 + 0.10 * (a - b) / 2), math.radians(14.0 + 0.10 * m), math.radians(0.10 * (a + b)))
        stack.show(None, None)
        hide()
        turns = fin_twist(s, 1.5)
        ss.set_fins(stack.booster_root, turns)
        for j, deg in zip(jets, turns):
            j.set(s, deg)
        sky.fly_over(-280.0 * s)
        k = min(1.0, max(0.0, (s - 1.5) / 4.5))
        k = k * k * (3 - 2 * k)
        frame = pivot.rotation_euler.to_matrix()
        track(tuple(frame @ Vector((-8.6 + 2.2 * k, -12.4 - 1.0 * k, zf + 0.5 + 6.2 * k))),
              tuple(frame @ Vector((0.1, -7.0, zf + 0.9 - 0.3 * k))), 26.0)
    return pose


def shot_booster_glide():
    """T+5:57 on the webcast, a tracking camera on the ground: the dark engine end fills the view as the booster slides
    down through the deep blue, vapour starts tearing off its side, it swings upright and 13 engines light."""
    high_world(7000, coast_x=-6000.0)
    stack, pivot, hide = _lone_booster(booster_len=95.0, rough=0.8)
    scorched(stack)
    vapour = cloud.Cloud("Slipstream", (-18.0, -18.0, 0.0), (26.0, 18.0, 92.0), 0.5, cloud.mat_cloud("SlipCloud", 0.16, fine=0.7),
                         (site.Slipstream(HULL_R, 78.0).at,), 1.0, stack.booster_root)
    t0 = SHOTS_T0["booster_glide"]

    def pose(t):
        s = t - t0
        lean_deg = lerp_keys([(357, 38), (362, 33), (366, 20), (369, 9)], t)
        pivot.rotation_euler = (math.radians(0.8 * math.sin(1.7 * s)), math.radians(lean_deg + 0.7 * math.sin(2.3 * s)), 0.0)
        lit = booster_key(t)
        stack.show(lit, None, min(1.0, max(0.05, (t - T_LANDING_13) / 0.5)))
        hide()
        ss.set_fins(stack.booster_root, fin_twist(s, 1.2))
        vapour.set(s, min(1.0, max(0.0, (t - 360.0) / 4.0)))
        _noise_w(t)
        jolt = exhaust.rattle(0.12 * t, 4.0)                    # an operator following it by hand
        k = s / 11.5
        foot = Vector((-math.sin(math.radians(lean_deg)), 0.0, -math.cos(math.radians(lean_deg)))) * (BOOSTER_H / 2)
        aim = foot * (0.12 + 1.08 * min(1.0, k * 1.15)) + Vector(jolt) * 1.6      # by ignition, on the engines and their fire
        chase(aim, -118.0 + 22.0 * k, -38.0 + 12.0 * k, 330.0 - 90.0 * k, 72.0)
    return pose


def shot_landing_burn():
    pad_set(closure=0.0, qd=0.0, sun=sky.PAD_SUN, released=True)      # the launch's sky: the booster returns six minutes later
    stack = Stack(booster_len=70.0)
    scorched(stack)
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
    """The grid fins come down onto the closed arms' landing rails and the booster hangs from them."""
    def cams(t):
        # Three-quarter view across the arms: the booster comes down into the frame and settles on its grid fins.
        k = min(1.0, max(0.0, (t - (T_CATCH - 4.0)) / 4.0))
        return (-85.0, -45.0, ARM_Z + 12.0), (0.0, 3.0, ARM_Z + 20.0 - 12.0 * k), 28.0
    return _booster_catch(cams)


def shot_booster_rails():
    """Close beside one arm: a grid fin touches down on the landing rail, and the rail sinks on its cylinders and holds."""
    def cams(t):
        k = film_s("booster_rails", t) / 4.5
        return (12.5 - 0.6 * k, -15.5 + 0.8 * k, ARM_Z + 7.4), (6.0, 0.2, ARM_Z + 5.4), 32.0
    return _booster_catch(cams)


def _booster_catch(cams):
    sky.pad_world(*sky.PAD_SUN)                         # same sky, sun and clouds as the launch shots
    pad_ground()
    build_pad2()
    build_tower2()
    build_ship_qd(0.0)
    site.release(site.build_mount_top(TRENCH_ANG, MOUNT_H, RING_HOLE, HULL_R, REST_Z, HOODS), 1.0)
    stack = Stack(booster_len=40.0)
    scorched(stack)
    for o in [stack.ship_root] + list(stack.ship_root.children_recursive):
        o.hide_render = True
    arm_z = ARM_Z
    steam = build_trench_steam()
    arms = build_chopsticks(arm_z, 0.0)

    def pose(t):
        # The grid fins come down onto the closed arms' catch rails and the booster hangs from them.
        z = catch_base_z(45.0 * max(0.0, (T_CATCH - t) / (T_CATCH - T_LANDING_5)) ** 1.5 + settle(t, T_CATCH))
        stack.root.location = (0.0, 0.0, z)
        stack.show(booster_key(t), None, 1.0)
        for o in [stack.ship_root] + list(stack.ship_root.children_recursive):
            o.hide_render = True
        site.set_rails(arms, rail_sink(t - T_CATCH))
        # The arms close while the fins are still above them, closed about 1.5 s before contact (5 m above).
        closure = arm_closure(t, T_CATCH)
        site.set_arms(arms, closure)
        _grow_steam(steam, t, T_LANDING_5 - 2.0)
        _noise_w(t)
        track(*cams(t))
    return pose


def shot_orbit_burn():
    """Night in orbit: one sea-level Raptor lights and carries the ship into its final orbit, just before the door opens
    (Ram, Dec 26, 2026). It starts close on the six bells, then draws back until the whole ship rides its blue plume."""
    pez.light_black_sky(sun_from=(-0.48, -0.58, 0.66), sun=0.9)
    stack = Stack(sea_level=False, ship_len=20.0, ship_sea_level=False)
    hide_booster(stack)
    stack.ship_root.location = (0, 0, 0)
    orient(stack.ship_root, (0.93, 0.0, 0.36), (0.36, 0.25, -0.90))
    engine = ss.ship_layout()[0]
    jet = exhaust.build_vacuum_jet(engine, watts=1.3e4)
    for o in jet:
        o.parent = stack.ship_root
    pez.area("BayGlow", (-7.0, -5.0, 1.5), (0.0, 0.0, 0.0), (5.0, 5.0), 900.0, (0.85, 0.92, 1.0))
    pez.area("ShipKey", (-20.0, -120.0, 70.0), (22.0, 0.0, 9.0), (60.0, 60.0), 1.6e5, (0.80, 0.88, 1.0))
    watts = jet[-1].data.energy
    t0 = SHOTS_T0["orbit_burn"]

    def pose(t):
        hide_booster(stack)
        stack.show(None, None, 1.0)
        lit = T_ORBIT_BURN[0] <= t < T_ORBIT_BURN[1]
        up = min(1.0, max(0.0, (t - T_ORBIT_BURN[0]) / 0.5))
        for o in jet:
            o.hide_render = not lit
        jet[1].scale = (0.45 + 0.55 * up, 0.45 + 0.55 * up, max(0.05, up))
        jet[2].data.energy = watts * up * (1.0 + 0.05 * math.sin(t * 41.0) * math.sin(t * 17.3))
        _noise_w(t)
        k = min(1.0, max(0.0, (t - t0 - 1.6) / 6.0))
        k = k * k * (3 - 2 * k)
        eye = Vector((-10.5, -9.0, 1.0)).lerp(Vector((-30.0, -62.0, 10.0)), k)
        at = Vector((1.0, 0.0, 0.3)).lerp(Vector((11.0, 0.0, 5.0)), k)
        track(tuple(eye), tuple(at), 30.0)
    return pose


def _return(name):
    """The booster's trip home is built from the rollout film's pad, transporter and site (flight16_return)."""
    import flight16_return
    return getattr(flight16_return, name)()


def shot_stand_lower():
    return _return("lower")


def shot_stand_touch():
    return _return("touch")


def shot_stand_away():
    return _return("away")


def shot_return_road():
    return _return("road")


def shot_return_home():
    return _return("home")


def shot_ship_orbit():
    """The payload door opens on the Pez slot, in the same black sky as the deploy that follows (Ram, Dec 25, 2026: no
    Earth before the deploy either). Door size is ASSUMED."""
    pez.light_black_sky(sun_from=(-0.48, -0.58, 0.66))
    pez.area("ShipKey", (-70.0, -190.0, 95.0), (-2.0, 0.0, 30.0), (70.0, 70.0), 6.0e5, (1.0, 0.97, 0.93))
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
        # Close on the leeward door, as the door stills: ship upright against the black.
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


SAT_OPEN = {"start": 1.2, "takes": 8.6, "later": 2.6, "gap": 46.0}   # film timing, ASSUMED: s into the shot, s to open, s and m between satellites


def shot_sat_unfold():
    """Ram (Dec 29, 2026): what a Starlink V3 looks like and how it opens after the deployment. Close on one: the dishes swing
    out at its corners, the folded solar blankets ride out on their booms, and both stretch open to about 60 m across.
    The next ones in the line open after it, with the ship behind. Same black sky as the deploy."""
    sun = (-0.62, -0.42, 0.66)
    pez.light_black_sky(sun_from=sun)
    pez.area("ShipKey", (-70.0, -190.0, 95.0), (-2.0, 0.0, 30.0), (70.0, 70.0), 6.0e5, (1.0, 0.97, 0.93))
    pez.area("ShipKeyLee", (-190.0, 40.0, 70.0), (0.0, 0.0, 28.0), (70.0, 70.0), 9.0e5, (1.0, 0.97, 0.93))
    pez.area("SatKey", (-265.0, -75.0, 85.0), (-225.0, -45.0, 31.0), (30.0, 30.0), 5.5e4, (1.0, 0.98, 0.95))
    stack = Stack(sea_level=False, ship_len=20.0, ship_sea_level=False)
    hide_booster(stack)
    stack.ship_root.location = (0, 0, 0)
    stack.ship_root.rotation_euler = (0.0, 0.0, 0.0)
    hardware = pez.attach_payload_hardware(stack.ship_root)
    pez.set_door_open(hardware, 1.0)
    for ob in hardware["sats"]:
        ob.hide_render = True                                     # the dispenser is empty by now
    # Each lies with its wings across the line of travel, turned a little differently.
    line = [((-225.0 + SAT_OPEN["gap"] * i, (-45.0, -30.0, -21.0)[i], 31.0 + (0.0, -4.0, 2.0)[i]),
             pez.sat_deployed((0.0, 0.0, 0.0), unfold=0.0)) for i in range(3)]
    t0 = SHOTS_T0["sat_unfold"]

    def pose(t):
        hide_booster(stack)
        stack.show(None, None, 1.0)
        _noise_w(t)
        s = t - t0
        for i, ((x, y, z), sat) in enumerate(line):
            sat.location = (x - 0.8 * s, y, z)
            sat.rotation_euler = (math.radians(4.0 + 0.5 * s - 3.0 * i), math.radians(-5.0 + 0.4 * s + 4.0 * i),
                                  math.radians(90.0 + 6.0 * i - 0.6 * s))
            pez.set_unfold(sat, (s - SAT_OPEN["start"] - SAT_OPEN["later"] * i) / SAT_OPEN["takes"])
        k = min(1.0, max(0.0, (s - 1.8) / 7.4))
        k = k * k * (3.0 - 2.0 * k)
        lerp = lambda a, b: tuple(p + (q - p) * k for p, q in zip(a, b))  # noqa: E731
        sx, sy, sz = line[0][1].location
        cx, cy, cz = lerp((-9.4, -6.0, 6.1), (-58.0, -11.0, 18.5))
        ax, ay, az = lerp((0.4, 0.2, -0.9), (8.0, -3.0, 5.0))
        track((sx + cx, sy + cy, sz + cz), (sx + ax, sy + ay, sz + az), 28.0 - 4.0 * k)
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
    jet = exhaust.build_vacuum_jet(ss.ship_layout()[0], watts=1.3e4)     # the same engine as in the orbital burn
    for o in jet:
        o.parent = stack.ship_root

    def pose(t):
        hide_booster(stack)
        stack.show(None, None, 1.0)
        for o in jet:
            o.hide_render = not ship_engines_lit(t)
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
        plasma.set_plasma(glow, plasma_heat(t), t, sheath=0.0, glow=0.42, light=1.2e3)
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


FLAPCAM = ((-4.6, -6.8, 16.5), (2.0, -5.6, 10.0))   # the onboard camera and what it looks at, in the ship's frame


def flap_fold(t):
    """((forward pair), (aft pair)): how far each flap is folded back, degrees. Falling on its belly the ship steers like a
    skydiver: more fold on one end or side drops it. At the flip the forward pair spreads and the aft pair folds away to
    throw the nose up, and for the landing the forward pair folds back clear of the arms (angles are game assumptions)."""
    k = 1.0 - min(1.0, max(0.0, t - T_FLIP + 1.0))                  # steering stops as the flip starts
    pitch = k * (9.0 * math.sin(1.5 * t) + 5.0 * math.sin(3.1 * t + 0.6))
    roll = k * (7.0 * math.sin(1.1 * t + 1.2) + 4.0 * math.sin(2.6 * t))
    f = glide([(T_FLIP - 1.0, 38.0), (T_FLIP + 1.0, 12.0), (T_FLIP + 3.0, 14.0), (T_FLIP + 7.0, SHIP_FWD_FOLD)], t)
    a = glide([(T_FLIP - 1.0, 24.0), (T_FLIP + 1.0, 62.0), (T_FLIP + 3.0, 58.0), (T_FLIP + 7.0, 10.0)], t)
    return (f + pitch + roll, f + pitch - roll), (a - pitch + 0.7 * roll, a - pitch - 0.7 * roll)


def shot_flap_steer():
    """Six kilometres up and out of the plasma, falling belly down at 440 km/h: from above its silver back, the four black
    flaps folding in and out to hold it steady, the coast below."""
    high_world(6500, *sky.SHIP_SUN, coast_x=1500.0)
    stack = Stack(booster_len=20.0, ship_len=20.0, ship_sea_level=True)
    hide_booster(stack)
    pez.area("Fill", (0.0, -40.0, 50.0), (0.0, 0.0, 0.0), (40, 40), 6000, (0.75, 0.85, 1.0))
    t0 = SHOTS_T0["flap_steer"]

    def pose(t):
        s = t - t0
        hide_booster(stack)
        stack.show(None, None, 1.0)
        hide_booster(stack)
        (f0, f1), (a0, a1) = flap_fold(t - 0.4)                    # the ship answers a moment after its flaps
        pitch, roll = math.radians(10.0 + 0.10 * (f0 + f1 - a0 - a1)), math.radians(0.22 * (f0 - f1 + a0 - a1))
        nose = Vector((-math.cos(pitch), 0.0, math.sin(pitch)))
        orient(stack.ship_root, nose, (0.0, math.sin(roll), -math.cos(roll)))
        stack.ship_root.location = -nose * (SHIP_H / 2)
        ss.set_flaps(stack.ship_root, *flap_fold(t))
        sky.fly_over(-35.0 * s)
        chase((0.0, 0.0, 0.0), -66.0 + 2.5 * s, 52.0 - 1.0 * s, 104.0 - 1.0 * s, 36.0)
    return pose


def pose_return(stack, t):
    """Put the ship on its way home at time t (RETURN_ABOVE, RETURN_Y, RETURN_TILT). Returns its middle."""
    tilt = math.radians(flip_tilt_deg(t))
    # Belly down with the nose away from the tower, then up to vertical; the ship turns about its middle.
    stack.ship_root.rotation_euler = (0.0, tilt, SHIP_CATCH_YAW)
    centre = Vector((0.0, glide(RETURN_Y, t), ship_catch_base_z(glide(RETURN_ABOVE, t) + settle(t, T_SHIP_CATCH)) + SHIP_H / 2))
    # local +Z after the tilt and the yaw
    up = Matrix.Rotation(SHIP_CATCH_YAW, 3, "Z") @ Matrix.Rotation(tilt, 3, "Y") @ Vector((0.0, 0.0, 1.0))
    stack.ship_root.location = tuple(centre - up * (SHIP_H / 2))
    ss.set_flaps(stack.ship_root, *flap_fold(t))
    return centre


def return_stack():
    stack = Stack(booster_len=40.0, ship_len=40.0, ship_sea_level=True, fwd_fold=SHIP_FWD_FOLD)
    hide_booster(stack)
    return stack


def shot_ship_flip():
    """Falling on its belly, then three Raptors relight about 1 km up and swing the ship upright."""
    pad_set(closure=0.0, qd=0.0, sun=sky.SHIP_SUN, clouds=sky.SHIP_CLOUDS, released=True)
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
    pad_set(closure=0.0, qd=0.0, sun=sky.SHIP_SUN, clouds=sky.SHIP_CLOUDS, released=True)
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
    def cams(t):
        # From just above the arms, closing in on the pins, the flaps and the nose standing clear over the rails.
        k = min(1.0, max(0.0, (t - (T_SHIP_CATCH - 3.5)) / 4.5))
        k = k * k * (3.0 - 2.0 * k)
        return (-92.0 + 66.0 * k, -88.0 + 6.0 * k, ARM_Z + 24.0 - 4.0 * k), (0.0, 1.0, ARM_Z - 1.0 + 7.5 * k), 30.0 + 8.0 * k
    return _ship_catch(cams)


def shot_ship_rails():
    """Close by one arm's free end: the catch pin under the forward flap touches down on the landing rail, and the rail
    sinks on its cylinders and holds. As near as Ship 42's own flap camera had it: the tip of the wedge comes down on the
    rail's flat top."""
    def cams(t):
        k = film_s("ship_rails", t) / 5.5
        return (8.9 - 0.5 * k, -4.6 + 0.3 * k, ARM_Z + 8.3), (4.7, 0.2, ARM_Z + 5.9), 32.0
    return _ship_catch(cams)


def _ship_catch(cams):
    sky.pad_world(*sky.SHIP_SUN, clouds=sky.SHIP_CLOUDS)
    pad_ground()
    build_pad2()
    build_tower2()
    build_ship_qd(0.0)
    site.release(site.build_mount_top(TRENCH_ANG, MOUNT_H, RING_HOLE, HULL_R, REST_Z, HOODS), 1.0)
    stack = return_stack()
    arm_z = ARM_Z
    arms = build_chopsticks(arm_z, 0.0, SHIP_ARM_X)

    def pose(t):
        hide_booster(stack)
        pose_return(stack, t)
        stack.show(None, ship_key(t), 1.0)
        hide_booster(stack)
        closure = arm_closure(t, T_SHIP_CATCH + 1.0)
        site.set_arms(arms, closure)
        _noise_w(t)
        site.set_rails(arms, rail_sink(t - T_SHIP_CATCH))
        track(*cams(t))
    return pose


SHOT_BUILDERS = {"site_road": shot_site_road, "fuel_site": shot_fuel_site, "fuel_frost": shot_fuel_frost, "fuel_topping": shot_fuel_topping,
                 "liftoff_wide": shot_liftoff_wide,
                 "pad_drone": shot_pad_drone, "pad_wide": shot_pad_wide, "deluge_top": shot_deluge_top, "ascent": shot_ascent, "deluge": shot_deluge, "release": shot_release, "rise_below": shot_rise_below, "arm_away": shot_arm_away, "ship_qd": shot_ship_qd, "clear_tower": shot_clear_tower,
                 "hot_staging": shot_hot_staging, "ship_ascent": shot_ship_ascent, "boostback": shot_boostback, "booster_fall": shot_booster_fall, "fin_steer": shot_fin_steer, "fin_air": shot_fin_air, "booster_glide": shot_booster_glide,
                 "landing_burn": shot_landing_burn, "catch": shot_catch, "booster_rails": shot_booster_rails, "ship_orbit": shot_ship_orbit,
                 "stand_lower": shot_stand_lower, "stand_touch": shot_stand_touch, "stand_away": shot_stand_away,
                 "return_road": shot_return_road, "return_home": shot_return_home,
                 "orbit_burn": shot_orbit_burn, "pez_deploy": shot_pez_deploy, "sat_unfold": shot_sat_unfold, "deorbit_burn": shot_deorbit_burn, "reentry": shot_reentry,
                 "reentry_flapcam": shot_reentry_flapcam, "ship_flip": shot_ship_flip,
                 "ship_landing": shot_ship_landing, "ship_catch": shot_ship_catch,
                 "flap_steer": shot_flap_steer, "ship_rails": shot_ship_rails}
SHOTS_T0 = {name: t0 for name, t0, _ in SHOTS}


def stills(out: Path, res, samples, names, gpu=False, oidn=False):
    """One frame of each named shot at its most telling moment, e.g. for 4K stills. name@T asks for mission time T."""
    moments = {"site_road": -2404.0, "fuel_site": -2085.0, "fuel_frost": -1200.0, "fuel_topping": -200.0, "liftoff_wide": -0.3,
               "pad_drone": -13.0, "pad_wide": -7.0, "deluge_top": -3.6, "ascent": 80.0, "deluge": -3.2, "release": 0.4, "rise_below": 2.5, "clear_tower": 7.5, "hot_staging": 141.6, "ship_ascent": 145.5,
               "boostback": 173.5, "booster_fall": 337.0, "booster_glide": 364.0, "landing_burn": 381.0, "catch": 386.0, "stand_lower": 405.0, "stand_touch": 414.0, "stand_away": 422.0, "return_road": 433.5, "return_home": 443.0, "orbit_burn": 1559.0, "ship_orbit": 2029.0, "pez_deploy": 2103.0, "sat_unfold": 2137.0,
               "deorbit_burn": 77732.0, "reentry": 79785.0, "reentry_flapcam": 80000.0, "ship_flip": 81068.0,
               "ship_landing": 81076.5, "ship_catch": 81083.5, "ship_qd": -0.4, "arm_away": 5.0, "fin_steer": 344.0, "fin_air": 352.5,
               "booster_rails": 387.0, "flap_steer": 81013.0, "ship_rails": 81083.0}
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
        if name in CLOUDY:
            march_clouds(bpy.context.scene.cycles)
        if name == "fin_air":
            march_air(bpy.context.scene.cycles)
        if name in NIGHT_SITE:
            night_site(bpy.context.scene.cycles)
        if oidn:
            bpy.context.scene.cycles.use_denoising = True
        if gpu:
            use_gpu(bpy.context.scene.cycles)
        pose(t)
        bpy.context.scene.render.filepath = str((out / f"{item}.png").resolve())
        bpy.ops.render.render(write_still=True)
        (out / f"{item}.json").write_text(json.dumps(telemetry(t, name)))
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
