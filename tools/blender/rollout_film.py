"""The rollout film: Starbase's production site, the booster and then the ship leaving their Megabays on transporters,
down Highway 4 past Starfactory and Boca Chica Village to Pad 2, and the tower stacking them.

    Blender -b --python-exit-code 1 -P tools/blender/rollout_film.py -- --out DIR --res 1920x1080 --samples 48 --gpu
    ... --stills                  # one frame per shot (the middle; --at 0.0-1.0 to choose)
    ... --shots site_day,door     # only these; finished frames are kept, so running it again resumes

then cut it with rollout_finish.py. The models are in starbase_site.py (production site, transporters) and
flight16_site.py (Pad 2). Shots follow SpaceX's own: the Flight 16 booster rollout photos (X, Dec 18, 2026) at night and
the ship's rollout and stacking by day in "Critical Path". The convoy moves about twice as fast as the real one.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import flight16_film as fm  # noqa: E402
import flight16_site as site  # noqa: E402
import flight16_sky as sky  # noqa: E402
import starbase_site as sb  # noqa: E402
import starship_scene as ss  # noqa: E402

BOOSTER_YAW, SHIP_YAW = -math.pi / 2, math.pi            # on the transporter: the ship's tiles face backwards
PLACES = {"Gigabay": (0, 0, 122), "Megabay 1": (-88.8, 74.2, 106), "Megabay 2": (-117.8, 170.6, 106),
          "Starfactory": (150, 185, 26), "Boca Chica Village": (520, 860, 16), "Rocket garden": (-281, 10, 78)}


def ease(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def mixv(a, b, k):
    return tuple(Vector(a).lerp(Vector(b), k))


def booster(name="SuperHeavy"):
    return ss.build_booster(name, fin_angles_deg=fm.FIN_ANGLES_DEG)


def on_road(kind, night, **kw):
    """A loaded transporter with its escort: (transporter, convoy)."""
    t = sb.Transporter(kind)
    sb.load(t, booster() if kind == "booster" else ss.build_ship(), sb.BOOSTER_ON if kind == "booster" else sb.SHIP_ON,
            BOOSTER_YAW if kind == "booster" else SHIP_YAW)
    return t, sb.Convoy(night, **kw)


# --- Production site -----------------------------------------------------------------------------------------------------
def shot_site_day():
    """The drone view in "Critical Path" (1475 s): over the highway, Starfactory's offices in front, the bays behind."""
    sb.build_site(False)
    return lambda t, k: fm.track(mixv((655, 535, 88), (560, 452, 74), k), mixv((190, 175, 36), (170, 165, 40), k), 20.0)


def shot_site_west():
    """From over the flats to the west, as the Flight 16 rollout photo of the two Megabays, by day."""
    sb.build_site(False)
    return lambda t, k: fm.track(mixv((-420, 120, 185), (-395, 215, 170), k), mixv((-60, 45, 38), (-55, 70, 38), k), 20.0)


def shot_village():
    sb.build_site(False)
    return lambda t, k: fm.track(mixv((640, 905, 46), (585, 870, 38), k), mixv((330, 500, 18), (300, 460, 24), k), 21.0)


# --- Booster, at night ------------------------------------------------------------------------------------------------------
def shot_door():
    """Megabay 1's door from the yard, the booster coming out of the white hall."""
    sb.build_site(True, village=False, garden=False)
    tr, cv = on_road("booster", True, ahead=((34, -9, "truck"),), behind=(), floods=False)

    def pose(t, k):
        s = 14.0 + 2.4 * t
        tr.drive(sb.BOOSTER_PATH, s)
        cv.move(sb.BOOSTER_PATH, s, t)
        c = sb.DOOR1 + sb.N * 40 - sb.U * (21 - 5 * k)
        fm.track((c.x, c.y, 2.0), tuple(sb.DOOR1 + sb.N * 3 + Vector((0, 0, 33.0 + 3 * k))), 12.0)
    return pose


def shot_yard():
    """High over the flats: the booster crossing the yard between the bays, the rocket garden, everything lit."""
    sb.build_site(True)
    tr, cv = on_road("booster", True)
    s0 = sb.BOOSTER_PATH.near(-190, 72)

    def pose(t, k):
        s = s0 + 3.0 * t
        tr.drive(sb.BOOSTER_PATH, s)
        cv.move(sb.BOOSTER_PATH, s, t)
        fm.track(mixv((-440, 110, 175), (-425, 165, 165), k), (-105, 48, 30), 20.0)
    return pose


def shot_wheels():
    """Beside the transporter: the wheels turning under the booster's stand ("Critical Path", 1066 s)."""
    sb.build_site(True, village=False, garden=False)
    tr, cv = on_road("booster", True)
    s0 = sb.BOOSTER_PATH.near(-150, -25)
    for a, e, p in ((14, -15, 4500.0), (-12, -15, 3500.0)):
        o = sb.lamp("AREA", (a, e, 6.5), p, (0.95, 0.97, 1.0), (0, 0, 2.5), 2.0)
        o.parent = tr.root

    def pose(t, k):
        s = s0 + 1.6 * t
        tr.drive(sb.BOOSTER_PATH, s)
        cv.move(sb.BOOSTER_PATH, s, t)
        at = sb.BOOSTER_PATH.at
        c, a = at(s0 + 23.0 - 2 * k, -15.0)[0], at(s0 + 4.0 + 1.6 * t * 0.8, 0.0)[0]
        fm.track((c.x, c.y, 1.5), (a.x, a.y, 4.6), 17.0)
    return pose


def shot_factory_night():
    """The photo from over the village side: the booster on the highway in front of the lit offices."""
    sb.build_site(True)
    tr, cv = on_road("booster", True)
    s0 = sb.BOOSTER_PATH.near(322, 200)

    def pose(t, k):
        s = s0 + 3.2 * t
        tr.drive(sb.BOOSTER_PATH, s)
        cv.move(sb.BOOSTER_PATH, s, t)
        fm.track(mixv((590, 440, 92), (572, 468, 86), k), mixv((225, 205, 38), (235, 215, 38), k), 20.0)
    return pose


def shot_village_night():
    """From a garden in the village: the booster passing behind the row of white-gabled town houses."""
    sb.build_site(True)
    tr, cv = on_road("booster", True)
    s0 = sb.BOOSTER_PATH.near(610, 566)

    def pose(t, k):
        s = s0 - 14 + 2.6 * t
        tr.drive(sb.BOOSTER_PATH, s)
        cv.move(sb.BOOSTER_PATH, s, t)
        fm.track((424, 747, 13.0 + 1.5 * k), (590, 590, 30.0), 22.0)
    return pose


def shot_highway_night():
    """Low on the highway ahead of the convoy, its escort's lights leading the booster in."""
    sb.build_site(True, plants=True)
    tr, cv = on_road("booster", True)
    s0 = sb.BOOSTER_PATH.near(640, 590)
    sb.grow_verge(sb.BOOSTER_PATH, s0 + 60, s0 + 190, per_m=5.0)
    q = sb.BOOSTER_PATH.at(s0 + 165, -14)[0]                # a light mast behind the camera, on the grass and the road
    sb.lamp("SPOT", q + Vector((0, 0, 8)), 9000.0, (1.0, 0.90, 0.74), sb.BOOSTER_PATH.at(s0 + 112, -4)[0], 0.4, 85)

    def pose(t, k):
        s = s0 + 3.0 * t
        tr.drive(sb.BOOSTER_PATH, s)
        cv.move(sb.BOOSTER_PATH, s, t)
        c, a = sb.BOOSTER_PATH.at(s0 + 150, -10.5)[0], sb.BOOSTER_PATH.at(s, 0)[0]
        fm.track((c.x, c.y, 1.9), (a.x, a.y, 31.0), 19.0)
    return pose


# --- The pad ---------------------------------------------------------------------------------------------------------------------
SWING = math.radians(80.0)                                # how far round the tower the arms reach to pick a vehicle up
ROAD_Z = fm.APRON_Z


class PadRig:
    """Pad 2 with chopsticks that travel and swing: the arms lift a vehicle off its transporter beside the mount, turn
    with it about the tower's corner and set it down."""

    def __init__(self, night, kind, sun=None):
        self.kind = kind
        self.arm0 = 60.0
        if sun is None:
            sun = sky.PAD_SUN
        sky.pad_world(*sun, clouds=0.5)
        bpy.context.scene["night"] = 1 if night else 0
        fm.pad_ground()
        fm.build_pad2()
        fm.build_tower2()
        self.qd = fm.build_ship_qd(0.0)
        self.top = site.build_mount_top(fm.TRENCH_ANG, fm.MOUNT_H, fm.RING_HOLE, fm.HULL_R, fm.REST_Z, fm.HOODS)
        site.release(self.top, 0.0 if kind == "ship" else 1.0)
        ax = fm.ARM_X if kind == "booster" else fm.SHIP_ARM_X
        # Cables no longer than the sheave here: they are drawn separately, so they can stretch as the carriage moves.
        self.arms, objs = site.build_arms(fm.TOWER, self.arm0, ax, fm.ARM_HALF, fm.CHORD_UP, fm.RAIL_TOP, fm.SLED_H,
                                          fm.ARM_TIP_Y, self.arm0 + 8.5)
        self.lift = site.empty("Lift", (0, 0, 0))
        inside = {id(p) for r in self.arms for p in r.children}
        for o in list(objs) + self.arms:
            if id(o) not in inside and o.parent is None:
                o.parent = self.lift
        self.hy = self.arms[0].location.y
        self.hx = abs(self.arms[0].location.x)
        bm = bmesh.new()
        for i in range(8):
            for dy in (-1.0, 0.7):
                ss.box(bm, (-0.8 + 1.6 * i / 7, dy, 0.5), (0.06, 0.06, 1.0))
        self.cables = ss.new_obj("HoistCables", bm, site.paint("Cable", (0.05, 0.05, 0.05), 0.5, 0.6), False)
        if night:
            self._night()

    def _night(self):
        """The pad's floodlights, from the last of the Flight 16 rollout photos."""
        for o in list(bpy.data.objects):
            if o.type == "LIGHT" and o.data.type == "SUN":
                bpy.data.objects.remove(o)
        sb.night_world()
        for m in bpy.data.materials:                       # the coast's haze takes the night sky's colour
            if m.use_nodes:
                for n in m.node_tree.nodes:
                    if n.type == "EMISSION" and tuple(round(v, 3) for v in n.inputs["Color"].default_value[:3]) == tuple(round(v, 3) for v in sky.SKY_HAZE):
                        n.inputs["Color"].default_value = (*sb.NIGHT_LOW, 1.0)
        sb.build_far_lights()
        for p, q, w in (((-42, -46, 9), (0, 0, 14), 9.0e4), ((48, -48, 9), (8, 4, 16), 1.2e5), ((62, 30, 14), (18, 14, 12), 1.0e5),
                        ((-40, 40, 12), (0, 20, 30), 7.0e4), ((70, -8, 8), (17, 14, 45), 2.2e5), ((30, -58, 8), (12, 8, 55), 2.4e5),
                        ((-46, -20, 9), (0, 28, 80), 1.6e5), ((60, 70, 10), (40, 50, 4), 8.0e4)):
            sb.lamp("SPOT", p, w, (0.93, 0.97, 1.0), q, 0.6, 75)
        # Broad soft light from the camera's side: bare steel only looks lit where it mirrors something bright.
        sb.lamp("AREA", (95, -70, 45), 6.0e4, (0.86, 0.93, 1.0), (10, 8, 50), 34.0)
        sb.lamp("AREA", (-60, -80, 30), 3.0e4, (0.90, 0.95, 1.0), (0, 0, 45), 24.0)
        for z in range(18, 135, 13):                       # lamps up the inside of the tower
            sb.lamp("POINT", (0, fm.TOWER["pos"][1], z), 5000.0, (0.95, 0.98, 1.0), size=0.8)

    def hold(self, base, swing, closure=1.0):
        """Arms at the height that carries a vehicle whose base is at `base`, turned `swing` radians from the mount.
        Returns where the vehicle hangs."""
        grip = fm.FIN_LOW if self.kind == "booster" else fm.SHIP_PIN_Z
        z = base + grip - fm.RAIL_TOP
        self.lift.location.z = z - self.arm0
        # Each arm turns on its own hinge, so the pair spreads a little as it swings to keep its width at the vehicle.
        spread = math.atan(self.hx * (1 - math.cos(swing)) / self.hy) if self.hy else 0.0
        for r in self.arms:
            r.rotation_euler.z = swing + r["side"] * (math.radians(site.ARMS_OPEN_DEG) * (1 - closure) + spread)
        self.cables.location = (0.0, self.hy, z + 8.4)
        self.cables.scale = (1, 1, max(1.0, fm.TOWER["h"] - fm.CROWN_H - (z + 8.4)))
        a = swing
        return Vector((self.hy * math.sin(a), self.hy - self.hy * math.cos(a), base))

    def hang(self, vehicle, base, swing, closure=1.0):
        p = self.hold(base, swing, closure)
        vehicle.location = p
        vehicle.rotation_euler = (0, 0, swing + (0.0 if self.kind == "booster" else fm.SHIP_CATCH_YAW))
        return p


def park(rig, tr):
    """The empty or loaded transporter at its stop."""
    p = rig.hold(30.0, SWING)
    tr.place(Vector((p.x, p.y, ROAD_Z)), math.pi / 2 + SWING)


def shot_booster_lift():
    """The booster beside Pad 2 at night, as in the last Flight 16 rollout photo: lifted off its stand and swung over."""
    rig = PadRig(True, "booster")
    tr, b = sb.Transporter("booster"), booster()
    park(rig, tr)

    def pose(t, k):
        z0, top = ROAD_Z + sb.BOOSTER_ON, 27.5
        z = z0 + (top - z0) * ease((t - 0.6) / 4.6)
        rig.hang(b, z, SWING * (1 - ease((t - 4.6) / 5.0)))
        fm.track(mixv((112, -128, 19), (96, -140, 17), k), (9, 12, 60), 21.0)
    return pose


def shot_booster_mount():
    """Close on the mount as the booster comes down into the ring and the clamps close."""
    rig = PadRig(True, "booster")
    b = booster()
    tr = sb.Transporter("booster")
    park(rig, tr)

    def pose(t, k):
        z = fm.REST_Z + 6.0 * (1 - ease(t / 5.2))
        rig.hang(b, z, 0.0)
        site.release(rig.top, 1.0 - ease((t - 5.2) / 1.2))
        fm.track(mixv((-24, -33, 33), (-19, -36, 31), k), (0, 0, 25.5), 20.0)
    return pose


# --- Ship, by day ----------------------------------------------------------------------------------------------------------------------
def shot_ship_door():
    """From inside Megabay 2 behind the ship as it rolls out, Starfactory's roof beyond ("Critical Path", 1207 s)."""
    sb.build_site(False, garden=False, east=True)
    far_towers()
    tr, cv = on_road("ship", False)

    def pose(t, k):
        s = 24.0 + 2.4 * t
        tr.drive(sb.SHIP_PATH, s)
        cv.move(sb.SHIP_PATH, s, t)
        c = sb.DOOR2 - sb.U * 17.0 + sb.N * 1.5
        a = sb.DOOR2 + sb.U * 60
        fm.track((c.x, c.y, 60.0), (a.x, a.y, 44.0), 15.0)
    return pose


def shot_ship_yard():
    """From the yard: the ship out in front of Megabay 2, the bay's bracing behind it."""
    sb.build_site(False, village=False)
    tr, cv = on_road("ship", False, ahead=((30, -9, "truck"),))

    def pose(t, k):
        s = 33.0 + 2.0 * t
        tr.drive(sb.SHIP_PATH, s)
        cv.move(sb.SHIP_PATH, s, t)
        c = sb.DOOR2 + sb.U * 66 - sb.N * (20 - 6 * k)
        a = sb.DOOR2 + sb.U * 12
        fm.track((c.x, c.y, 2.4), (a.x, a.y, 33.0 + 2 * k), 16.0)
    return pose


def shot_ship_wheels():
    """The ship's stand going by at eye height ("Critical Path", 1251 s)."""
    sb.build_site(False)
    tr, cv = on_road("ship", False)
    s0 = sb.SHIP_PATH.near(200, 60)

    def pose(t, k):
        s = s0 + 1.7 * t
        tr.drive(sb.SHIP_PATH, s)
        cv.move(sb.SHIP_PATH, s, t)
        c, a = sb.SHIP_PATH.at(s0 + 27, 14.0)[0], sb.SHIP_PATH.at(s0 + 3.0 + 1.3 * t, 0.0)[0]
        fm.track((c.x, c.y, 1.7), (a.x, a.y, 5.0), 18.0)
    return pose


def shot_ship_highway():
    """The ship on the highway between the grass and Starfactory's black wall, pickups in front ("Critical Path", 1213 s)."""
    sb.build_site(False)
    tr, cv = on_road("ship", False)
    s0 = sb.SHIP_PATH.near(130, -14)

    def pose(t, k):
        s = s0 + 3.0 * t
        tr.drive(sb.SHIP_PATH, s)
        cv.move(sb.SHIP_PATH, s, t)
        c, a = sb.SHIP_PATH.at(s0 + 128 + 10 * k, 1.0)[0], sb.SHIP_PATH.at(s, 0)[0]
        fm.track((c.x, c.y, 11.0), (a.x, a.y, 27.0), 22.0)
    return pose


def empties(night=False):
    """Both transporters with nothing on their stands, driving down the highway past Starfactory."""
    sb.build_site(night)
    b, s = sb.Transporter("booster"), sb.Transporter("ship")
    s0 = sb.SHIP_PATH.near(215, 76) + 60.0

    def move(t):
        b.drive(sb.SHIP_PATH, s0 + 1.8 * t)
        s.drive(sb.SHIP_PATH, s0 + 1.8 * t - 46.0)
    return b, s, move


def _view(which, eye, aim, lens):
    """A camera fixed to one of the empty transporters; eye and aim are ahead, left, up in its own frame."""
    def build():
        b, s, move = empties()
        tr = b if which == "booster" else s

        def pose(t, k):
            move(t)
            bpy.context.view_layer.update()
            m = tr.root.matrix_world
            fm.track(tuple(m @ Vector(eye)), tuple(m @ Vector(aim)), lens)
        return pose
    return build


# Reference pictures of the empty transporters (--shots empty_... --stills). Not part of the film's cut.
EXTRA = [(n, 4.0, c, ()) for n, c in (
    ("empty_booster_front", "Booster transporter and stand, empty"), ("empty_booster_top", "Booster stand from above, empty"),
    ("empty_booster_rear", "Booster transporter, rear: power packs and equipment rack"),
    ("empty_ship_front", "Ship transporter and stand, empty"), ("empty_ship_top", "Ship stand from above, empty"),
    ("empty_ship_side", "Ship transporter, side"), ("empty_both", "Ship and booster transporters driving empty"))]
shot_empty_booster_front = _view("booster", (25, -13, 3.6), (0.5, 0, 3.0), 26.0)
shot_empty_booster_top = _view("booster", (15, -13, 17), (-0.5, 0, 3.0), 24.0)
shot_empty_booster_rear = _view("booster", (-34, -15, 6.0), (-7.5, 0, 2.4), 26.0)
shot_empty_ship_front = _view("ship", (25, 6, 4.2), (0.5, 0, 2.5), 26.0)
shot_empty_ship_top = _view("ship", (14, 14, 17), (-0.5, 0, 2.6), 24.0)
shot_empty_ship_side = _view("ship", (-13, 33, 8.0), (-3.0, 0, 1.8), 24.0)
shot_empty_both = _view("booster", (34, 17, 13), (-15, 0, 2), 22.0)


def far_towers():
    """Pad 2's tower and Pad 1's at their surveyed places down the highway."""
    for x, y in (sb.TOWER2, sb.TOWER1):
        before = set(bpy.data.objects)
        fm.build_tower2(lights=False)
        root = site.empty("FarPad", (0, 0, 0))
        for o in set(bpy.data.objects) - before:
            if o.parent is None and o is not root:
                o.parent = root
        root.location = (x - fm.TOWER["pos"][0], y - fm.TOWER["pos"][1], -fm.APRON_Z)


def shot_ship_towers():
    """From above and behind: the ship heading for the two launch towers at the end of Highway 4."""
    sb.build_site(False, east=True)
    far_towers()
    tr, cv = on_road("ship", False)
    s0 = sb.SHIP_PATH.near(720, 651)

    def pose(t, k):
        s = s0 + 3.2 * t
        tr.drive(sb.SHIP_PATH, s)
        cv.move(sb.SHIP_PATH, s, t)
        p = tr.root.location
        d = Vector((sb.TOWER2[0] - 720, sb.TOWER2[1] - 651, 0)).normalized()
        n = Vector((-d.y, d.x, 0))
        c = Vector((720, 651, 0)) - d * (118 - 14 * k) + n * 26
        fm.track((c.x, c.y, 47.0 + 5 * k), tuple(Vector((p.x, p.y, 30.0)) + d * 90), 24.0)
    return pose


STACK_SUN = (30.0, 235.0)


def shot_ship_lift():
    """The arms take the ship by its pins and lift it off the stand, the booster waiting on the mount."""
    rig = PadRig(False, "ship", STACK_SUN)
    tr, sh, b = sb.Transporter("ship"), ss.build_ship(), booster()
    park(rig, tr)
    b.location = (0, 0, fm.REST_Z)

    def pose(t, k):
        z0 = ROAD_Z + sb.SHIP_ON
        rig.hang(sh, z0 + 74.0 * ease((t - 0.5) / 11.0), SWING, ease(0.35 + t / 1.2))
        fm.track(mixv((104, -92, 14), (90, -108, 24), k), mixv((9, 10, 42), (8, 10, 66), ease(k)), 19.0)
    return pose


def shot_ship_swing():
    """Level with the ship high on the tower as the arms carry it round over the booster."""
    rig = PadRig(False, "ship", STACK_SUN)
    tr, sh, b = sb.Transporter("ship"), ss.build_ship(), booster()
    park(rig, tr)
    b.location = (0, 0, fm.REST_Z)

    def pose(t, k):
        rig.hang(sh, fm.REST_Z + fm.BOOSTER_H + 7.0, SWING * (1 - ease((t + 1.0) / 7.6)))
        fm.track(mixv((-62, -92, 142), (-46, -100, 138), k), (6, 6, 112), 21.0)
    return pose


def shot_ship_mate():
    """The last metres: the ship's skirt coming down onto the booster's hot-staging ring."""
    rig = PadRig(False, "ship", STACK_SUN)
    sh, b = ss.build_ship(), booster()
    b.location = (0, 0, fm.REST_Z)

    def pose(t, k):
        z = fm.REST_Z + fm.BOOSTER_H
        rig.hang(sh, z + 5.5 * (1 - ease(t / 5.6)), 0.0)
        fm.track(mixv((-21, -30, z + 5.5), (-17, -33, z + 3.0), k), (0, 0, z + 1.8), 21.0)
    return pose


def shot_stacked():
    """The full stack on Pad 2 in the evening, the arms open and the ship's service arm swung in."""
    rig = PadRig(False, "ship", (11.0, 252.0))
    sh, b = ss.build_ship(), booster()
    b.location = (0, 0, fm.REST_Z)
    z = fm.REST_Z + fm.BOOSTER_H
    rig.hang(sh, z, 0.0)
    site.swing_qd(rig.qd, 1.0)

    def pose(t, k):
        rig.hold(z, 0.0, 1.0 - ease((t - 0.3) / 5.0))
        a = math.radians(232.0 + 16.0 * k)
        fm.track((6 + 205 * math.cos(a), 10 + 205 * math.sin(a), 34.0 + 34 * k), (6, 8, 80), 19.0)
    return pose


# (name, seconds, caption, places labelled in the picture)
SHOTS = [
    ("site_day", 8.0, "Starbase production site, Texas", ("Gigabay", "Megabay 1", "Megabay 2", "Starfactory")),
    ("site_west", 6.0, "Megabays and Gigabay", ("Gigabay", "Megabay 1", "Megabay 2", "Rocket garden")),
    ("village", 6.0, "Boca Chica Village", ()),
    ("door", 7.0, "Booster rollout: leaving Megabay 1", ()),
    ("yard", 7.0, "Booster rollout: through the yard", ()),
    ("wheels", 6.0, "Booster on its transport stand", ()),
    ("factory_night", 7.0, "Booster rollout: past Starfactory", ()),
    ("village_night", 5.0, "Booster rollout: past Boca Chica Village", ()),
    ("highway_night", 6.0, "Booster rollout: Highway 4", ()),
    ("booster_lift", 10.5, "Pad 2: lifting the booster", ()),
    ("booster_mount", 7.0, "Booster on the launch mount", ()),
    ("ship_door", 6.5, "Ship rollout: leaving Megabay 2", ()),
    ("ship_yard", 5.5, "Ship rollout: leaving Megabay 2", ()),
    ("ship_wheels", 6.0, "Ship on its transport stand", ()),
    ("ship_highway", 7.0, "Ship rollout: past Starfactory", ()),
    ("ship_towers", 6.5, "Ship rollout: Highway 4 to the launch site", ()),
    ("ship_lift", 8.0, "Pad 2: lifting the ship", ()),
    ("ship_swing", 7.0, "Stacking: ship over the booster", ()),
    ("ship_mate", 7.0, "Stacking: ship onto the hot-staging ring", ()),
    ("stacked", 8.0, "Starship stacked on Pad 2", ()),
]
EXPOSURE = {"ship_door": 0.55, "ship_wheels": 0.15, "door": 0.3, "wheels": -1.0, "booster_lift": 0.5, "booster_mount": 0.0}
NIGHT = {"door", "yard", "wheels", "factory_night", "village_night", "highway_night", "booster_lift", "booster_mount"}


def labels(places):
    """Where each named place falls in the frame, 0-1 from the top left."""
    sc, out = bpy.context.scene, []
    bpy.context.view_layer.update()
    for p in places:
        v = world_to_camera_view(sc, sc.camera, Vector(PLACES[p]))
        if v.z > 0 and 0.03 < v.x < 0.97 and 0.05 < v.y < 0.98:
            out.append([p, round(v.x, 5), round(1 - v.y, 5)])
    return out


def render(out, res, samples, fps, only, gpu, stills=None, step=1):
    for name, secs, caption, places in SHOTS + (EXTRA if only else []):
        if only and name not in only:
            continue
        ss.clear()
        pose = globals()["shot_" + name]()
        skin = bpy.data.materials.get("BlackSkin")         # dulled: in low sun its sheen turned the ship's black flaps white
        if skin:
            bsdf = next(n for n in skin.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
            for link in list(bsdf.inputs["Roughness"].links):
                skin.node_tree.links.remove(link)
            bsdf.inputs["Roughness"].default_value, bsdf.inputs["Specular IOR Level"].default_value = 0.8, 0.15
        ss.setup_render(res, samples)
        sc = bpy.context.scene
        sc.view_settings.exposure = EXPOSURE.get(name, 1.4 if name in NIGHT else 0.5 if name.startswith("empty") else -0.05)
        cy = sc.cycles
        sc.render.use_persistent_data = True               # the site stays loaded between frames; only movers update
        cy.use_denoising, cy.denoiser = True, "OPENIMAGEDENOISE"
        cy.max_bounces, cy.diffuse_bounces, cy.glossy_bounces, cy.transparent_max_bounces = 5, 3, 3, 8
        ss.setp(cy, "use_light_tree", True)
        if gpu:
            fm.use_gpu(cy)
            ss.setp(cy, "denoising_use_gpu", True)
        d = out if stills is not None else out / name
        d.mkdir(parents=True, exist_ok=True)
        n = int(round(secs * fps))
        frames = []
        for f in ([int(n * stills)] if stills is not None else range(0, n, step)):
            pose(f / fps, f / max(1, n - 1))
            path = d / (f"{name}.png" if stills is not None else f"{f + 1:04d}.png")
            frames.append({"file": path.name, "caption": caption, "k": round(f / n, 4), "labels": labels(places)})
            if path.exists() and stills is None:
                continue
            sc.render.filepath = str(path.resolve())
            bpy.ops.render.render(write_still=True)
            print(f"= {path}", flush=True)
        (d / ("telemetry.json" if stills is None else f"{name}.json")).write_text(json.dumps(frames, indent=1))
    if stills is None:
        order = [s[0] for s in SHOTS if not only or s[0] in only] + [e[0] for e in EXTRA if only and e[0] in only]
        (out / "shots.json").write_text(json.dumps({"order": order, "fps": fps}, indent=1))


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--res", default="640x360")
    ap.add_argument("--samples", type=int, default=16)
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--shots", default="all")
    ap.add_argument("--stills", action="store_true")
    ap.add_argument("--at", type=float, default=0.5, help="where in the shot a still is taken, 0 to 1")
    ap.add_argument("--step", type=int, default=1, help="render every Nth frame, for a rough check of the motion")
    ap.add_argument("--gpu", action="store_true")
    a = ap.parse_args(argv)
    res = tuple(int(v) for v in a.res.split("x"))
    render(a.out, res, a.samples, a.fps, None if a.shots == "all" else a.shots.split(","), a.gpu,
           a.at if a.stills else None, a.step)


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
