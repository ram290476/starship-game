"""Starship Flight 92: a launch from Starbase Louisiana, imagined for about 2028 (Ram's ask, Dec 29, 2026).

The site is louisiana_site.py and the sky louisiana_sky.py; the vehicle, its plumes and the steam are those of the
Flight 16 film. The times, heights and flight number are film assumptions: nothing has been built or flown there.

    python3 tools/blender/louisiana_film.py --stills /tmp/f92 --res 960x540 --samples 12           # one frame a shot
    blender -b -P tools/blender/louisiana_film.py -- --out DIR --res 1920x1080 --samples 64 --gpu    # every frame
    python3 tools/blender/flight16_finish.py DIR flight92.mp4 --no-denoise --even --lift 1.25 --contrast 1.15 --saturation 1.2
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import louisiana_site as la  # noqa: E402, first: it sets the vehicle's length
import flight16_cloud as cloud  # noqa: E402, I001
import flight16_exhaust as exhaust  # noqa: E402
import flight16_film as f  # noqa: E402
import flight16_site as site  # noqa: E402
import louisiana_stills as stills  # noqa: E402
import starship_scene as ss  # noqa: E402

FLIGHT = "STARSHIP FLIGHT 92"
OPEN = 0.55                      # how far apart the chopsticks stand for a launch
ARM_AWAY = (3.2, 7.0)            # the ship arm swings clear once the ship has climbed past it

# name, T+ start, T+ end, exposure, haze length (m), caption before the launch
SHOTS = [
    ("aerial", -5400.0, -5392.5, -0.20, 170000.0, "Starbase, Louisiana"),
    ("gigabay", -5000.0, -4993.0, -0.15, 50000.0, "Leaving the Gigabay"),
    ("road", -4000.0, -3993.0, 0.10, 50000.0, "On the way to the pad"),
    ("towers", -600.0, -593.0, -0.15, 50000.0, None),
    ("tower_top", -60.0, -55.0, -0.10, 50000.0, None),
    ("ignition", -4.2, -0.2, -0.55, 50000.0, None),
    ("liftoff", -0.8, 5.2, -0.55, 50000.0, None),
    ("rise", 2.2, 7.0, -0.70, 50000.0, None),
    ("clear_tower", 5.5, 11.5, -0.55, 50000.0, None),
    ("from_the_gulf", 8.0, 16.0, -0.20, 50000.0, None),
    ("climb", 16.0, 22.5, -0.35, 80000.0, None),
    ("catch", 379.5, 388.5, -0.35, 50000.0, None),
    # Several pads at work at once (Ram's ask, Dec 31, 2026). Their clock is their own; each pad's T+ comes from FLEET.
    ("fleet_pair", 0.0, 9.0, -0.45, 50000.0, "One lifts off as another lands"),
    ("fleet_row", 0.0, 8.0, -0.25, 50000.0, "Pad after pad"),
    ("fleet_gulf", 0.0, 9.0, -0.20, 50000.0, "Launches and landings together"),
    ("fleet_air", 0.0, 10.0, -0.20, 120000.0, "Starbase, Louisiana"),
]
# What each pad (by its number, west to east) is doing: T+ on its own mission when the shot starts. After T+300 it is a
# booster coming home; before that, a launch.
FLEET = {
    "fleet_pair": {1: -1.5, 0: 377.0, 3: 14.0},
    "fleet_row": {1: 379.0, 2: 0.5, 5: 9.0, 4: 374.0, 7: 3.0},
    "fleet_gulf": {0: 375.5, 1: 5.0, 2: 374.0, 3: 0.0, 4: 379.0, 5: 9.0},
    "fleet_air": {1: 3.0, 2: 374.0, 3: 11.0, 4: 371.5, 5: -1.0, 7: 7.0},
}
TIMES = {s[0]: s for s in SHOTS}


def ease(k):
    k = min(1.0, max(0.0, k))
    return k * k * (3 - 2 * k)


def mix(a, b, k):
    return tuple(x + (y - x) * k for x, y in zip(a, b))


def share(name, t):
    return (t - TIMES[name][1]) / (TIMES[name][2] - TIMES[name][1])


# --- Steam from the mount's open sides ---
class WideSteam:
    """Fire and steam from both open sides of the mount, as puffs for flight16_cloud. They race out low and very wide
    first, then the whole width climbs slowly (Ram's ask, Dec 30, 2026)."""

    def __init__(self, n=250, seed=23, t_start=-3.0, t_end=13.0):
        rnd = random.Random(seed)
        self.wash = exhaust.Billows(lambda v: v, la.APRON, trench_from=15.0, n=2)
        self.wash.puffs = []                                       # only its steam round the foot of the mount
        self.puffs = []
        for i in range(n):
            k = (i // 2) / (n // 2 - 1)
            out = ((i // 2) * 0.618034) % 1.0                      # evenly spread from the mouth to the far end
            heap = 1.0 + 0.40 * math.sin(9.5 * out + (0.6 if i % 2 else 2.9)) + 0.20 * math.sin(23.0 * out + i % 2)   # uneven tops
            self.puffs.append((1 if i % 2 else -1, t_start + (t_end - t_start) * k ** 2.0 + rnd.uniform(-0.1, 0.1),
                               12.0 + 235.0 * out ** 0.85, rnd.uniform(0.15, 1.0) * (1.0 - 0.35 * out) * heap * min(1.0, 0.35 + 4.0 * out), rnd.uniform(-1, 1),
                               rnd.uniform(12, 21), rnd.uniform(0.8, 1.05), i))

    def at(self, t):
        out = self.wash.at(t)
        for side, born, reach, high, across, size, squash, i in self.puffs:
            age = t - born
            if age <= 0.03:
                continue
            go = 1.0 - math.exp(-age / 1.0)
            r = 4.0 + size * (1.0 - math.exp(-age / 1.3)) + 0.7 * age
            up = max(0.0, age - 1.0)
            rise = high * 13.0 * up * up / (up + 2.5)              # slow to leave the ground, then a steady climb
            out.append((side * (15.0 + reach * go + 1.5 * age), across * (4.0 + (16.0 + 0.10 * reach) * go),
                        la.APRON + 0.5 * r + rise, r * 1.25, r * 1.1, r * squash, i))
        return out


# --- The launch pad in action -------------------------------------------------------------------------------------------
class Launch:
    """The stack on the hero pad, its fire and steam, and the arms, all as functions of T+ seconds."""

    def __init__(self, column=130.0, light=1.0, steam=True, near=False):
        self.pad = la.build_site()[la.HERO]
        self.stack = f.Stack(booster_len=column, light_scale=light, rough=0.9)
        f.frost(self.stack)
        self.ice = site.IceFall(f.HULL_R, f.REST_Z + 6.0, f.REST_Z + 72.0)
        self.fire = self._fire()
        self.steam = None
        if steam:
            fires = [(s * x, 0.0, la.APRON + 6.0) for s in (-1, 1) for x in (15.0, 55.0)] + [(0.0, 0.0, la.DECK + 2.0)]
            mat = cloud.mat_cloud("LaPadCloud", 0.55 if near else 0.30, fires=fires, fine=0.30 if near else 0.20, sky_light=(0.200, 0.170, 0.160))
            billows = WideSteam()
            blast = exhaust.GroundBlast(la.DECK + 0.4, f.liftoff_height, 8.5)
            self.steam = cloud.Cloud("LaPadCloud", (-370.0, -110.0, la.APRON - 1.0), (370.0, 110.0, 320.0), 1.6, mat, (billows.at, blast.at))

    @staticmethod
    def _fire():
        """The fire that leaves both openings of the mount."""
        mat, out = exhaust.mat_fire(0.10), []
        for s in (-1, 1):
            for x, z, sx, sy, sz in ((8.0, 6.0, 8.0, 7.0, 4.5), (20.0, 6.5, 13.0, 9.0, 5.5), (36.0, 8.5, 14.0, 12.0, 7.0), (58.0, 9.0, 17.0, 14.0, 7.5), (84.0, 9.0, 16.0, 13.0, 6.5)):
                ob = exhaust._puff("LaFire", mat)
                ob.location, ob.scale = (s * x, 0.0, la.APRON + z), (sx, sy, sz)
                out.append(ob)
            lamp = bpy.data.objects.new("FireLight", bpy.data.lights.new("FireLight", "POINT"))
            lamp.data.color, lamp.data.shadow_soft_size = (1.0, 0.36, 0.06), 6.0
            lamp["full"], lamp.location = 1.3e5, (s * 24.0, 0.0, la.APRON + 7.0)
            bpy.context.collection.objects.link(lamp)
            out.append(lamp)
        return out

    def pose(self, t):
        h = f.liftoff_height(t)
        self.stack.root.location = (0.0, 0.0, f.REST_Z + h)
        self.stack.show(f.booster_key(t), None, 1.0)
        self.pad.pose(OPEN, ease((t - ARM_AWAY[0]) / (ARM_AWAY[1] - ARM_AWAY[0])) if t > 0 else 0.0)
        self.ice.set(t, f.liftoff_height, la.DECK)
        if self.steam:
            self.steam.set(t)
        f._noise_w(t, heat=f._burn(self.fire, t, h))
        return h


def standing():
    """The site with a frosted stack waiting on the hero pad and others along the row."""
    pads = la.build_site()
    st = stills.vehicle((0.0, 0.0), f.REST_Z)
    for i in (5, 8):
        stills.twin(st, la.pads()[i], f.REST_Z)
    for p in pads:
        p.pose(OPEN, 0.0)
    return pads


def carried():
    """A ship riding upright on the transporter. Returns the transporter's root."""
    t = la.Transporter()
    ship = f.Stack()
    ship.show(None, None)
    for o in [ship.booster_root] + list(ship.booster_root.children_recursive):
        o.hide_render = True
    ship.root.parent = t.root
    ship.root.location = (0.0, 0.0, t.SEAT - f.BOOSTER_H)
    return t.root


# --- Shots: each builds its set and returns pose(t) -----------------------------------------------------------------------
def shot_aerial():
    """High over the first complex, gliding east along the shore."""
    standing()
    pos, aim, lens = stills.VIEWS["video_aerial"][0]

    def pose(t):
        k = share("aerial", t)
        go = Vector((900.0 * k, 160.0 * k, -110.0 * k))
        f.track(tuple(Vector(pos) + go), tuple(Vector(aim) + go), lens * (1.0 + 0.10 * k))
    return pose


def shot_gigabay():
    """In front of the three doors as a ship rolls out of the middle one."""
    la.build_site()
    root = carried()
    x, y = la.at(*la.ASSEMBLY)
    stand_in = bpy.data.objects["WaitingBooster"]                  # near the camera, a real booster takes its place
    stand_in.hide_render = True
    waiting = stills.vehicle((x - 30.0, y + la.HALL[0] * (0.5 - 0.39)), 0.5 + la.Transporter.SEAT)
    for o in waiting.ship_root.children_recursive:
        o.hide_render = True

    def pose(t):
        k = share("gigabay", t)
        root.location, root.rotation_euler.z = (x + 16.0 - 26.0 * k, y + 2.0, 0.85), math.pi
        f.track(mix((x - 330.0, y - 105.0, 7.0), (x - 305.0, y - 80.0, 9.0), ease(k)), (x, y - 4.0, 52.0), 23.0)
    return pose


def shot_road():
    """Low in the grass beside the coast road while the transporter passes, the pads behind it."""
    standing()
    root = carried()
    y = la.at(0.0, la.COAST_ROAD)[1]
    cam = (-168.0, y + 44.0, 2.6)
    la.grow_grass((cam[0] + 14.0, cam[1] - 16.0), 26.0, 6500, 0.05, tall=0.55, seed=5,
                  keep=lambda gx, gy: math.hypot(gx - cam[0], gy - cam[1]) > 2.2 and gy > y + 31.5)

    def pose(t):
        k = share("road", t)
        root.location, root.rotation_euler.z = (-143.0 + 17.0 * k, y, 1.85), 0.0
        f.track((cam[0] + 2.5 * k, cam[1], cam[2]), (-126.0 + 15.0 * k, y, 12.6), 21.0)
    return pose


def shot_towers():
    """Between the first two towers, looking down the row to the Gigabay, after SpaceX's own view."""
    standing()
    pos, aim, lens = stills.VIEWS["video_hero"][0]

    def pose(t):
        k = ease(share("towers", t))
        go = Vector((-20.0 + 210.0 * k, -10.0 * k, 6.0 * k))
        f.track(tuple(Vector(pos) + go), tuple(Vector(aim) + go * 0.9), lens * 0.88)
    return pose


def shot_tower_top():
    """Past the crown and the chopsticks, close to the ship."""
    standing()

    def pose(t):
        k = ease(share("tower_top", t))
        f.track(mix((-120.0, -58.0, 118.0), (-96.0, -84.0, 136.0), k), (0.0, 8.0, 126.0 + 4.0 * k), 30.0)
    return pose


def shot_ignition():
    """Beside the mount as the engines light: fire and steam burst out of its open sides."""
    go = Launch(column=60.0, light=0.7, near=True)

    def pose(t):
        go.pose(t)
        f.track_shaken((-96.0, -92.0, la.APRON + 5.0), (0.0, 2.0, 25.0), 27.0, t, 0.8)
    return pose


def shot_liftoff():
    """The whole pad, seen wide: the steam runs far out on both sides, then climbs as the stack rises out of it."""
    go = Launch()

    def pose(t):
        h = go.pose(t)
        f.track_shaken((-150.0, -560.0, la.APRON + 9.0), (0.0, 4.0, 102.0 + 0.35 * h), 24.0, t, 0.35)
    return pose


def shot_rise():
    """From the ground under the stack, tilting up with the 33 engines."""
    go = Launch(column=150.0, light=0.8, near=True)

    def pose(t):
        h = go.pose(t)
        f.track_shaken((-78.0, -118.0, la.APRON + 3.0), (0.0, 0.0, f.REST_Z + h + 4.0), 30.0, t, 1.0)
    return pose


def shot_clear_tower():
    """Low three-quarter view: the stack clears the tower against the broken cloud."""
    go = Launch(column=190.0)

    def pose(t):
        h = go.pose(t)
        f.track_shaken((-255.0, -215.0, la.APRON + 3.0), (0.0, 0.0, 96.0 + 0.80 * max(0.0, h - 45.0)), 21.0, t, 0.5)
    return pose


def shot_from_the_gulf():
    """From the water behind a shrimp boat, as in SpaceX's video: the stack climbs into the light over the marsh."""
    go = Launch(column=260.0)
    cam = Vector((-760.0, -2050.0, la.SEA + 7.5))
    look = (Vector((0.0, 0.0, 0.0)) - cam).normalized()
    side = Vector((look.y, -look.x, 0.0)).normalized()
    boat = cam + look * 105.0 - side * 24.0
    root = la.build_trawler((boat.x, boat.y), math.atan2(side.y, side.x) + 0.25)

    def pose(t):
        go.pose(t)
        s = t - TIMES["from_the_gulf"][1]
        root.location.z = la.SEA + 0.16 * math.sin(1.1 * s)
        root.rotation_euler.x, root.rotation_euler.y = 0.022 * math.sin(0.9 * s + 0.6), 0.012 * math.sin(1.3 * s)
        c = cam + side * 0.9 * s
        f.track((c.x, c.y, c.z + 0.12 * math.sin(1.0 * s)), (60.0, 0.0, 205.0), 26.0)
    return pose


def shot_climb():
    """From the air west of the pad: the stack climbs past the camera, the row of pads and the Gulf running away below."""
    go = Launch(column=300.0)

    def pose(t):
        h = go.pose(t)
        k = share("climb", t)
        f.track(mix((-1180.0, -300.0, 560.0), (-1110.0, -330.0, 640.0), k), (0.0, 0.0, 70.0 + 0.78 * h), 18.0)
    return pose


def catch_z(t):
    """Height of the falling booster's base. It ends with its grid fins on the arms' rails."""
    rest = la.ARM_TOP + 0.8 - f.FIN_LOW
    left = max(0.0, f.T_CATCH - t)
    return rest + 45.0 * (left / (f.T_CATCH - f.T_LANDING_5)) ** 1.5 + f.TOUCH_SPEED * left * max(0.0, 1.0 - left / 3.0)


def shot_catch():
    """The booster comes home to the same tower, and the chopsticks close round it."""
    pad = la.build_site()[la.HERO]
    stack = f.Stack(booster_len=60.0)
    f.scorched(stack)
    ship = [stack.ship_root] + list(stack.ship_root.children_recursive)

    def pose(t):
        z = catch_z(t)
        stack.root.location = (0.0, 0.0, z)
        stack.show(f.booster_key(t), None, 1.0)
        for o in ship:
            o.hide_render = True
        pad.pose(0.6 * (1.0 - ease(f.arm_closure(t, f.T_CATCH))), 1.0)
        f._noise_w(t)
        k = ease(share("catch", t))
        f.track(mix((-165.0, -120.0, 66.0), (-140.0, -112.0, 84.0), k), (0.0, 6.0, max(112.0, z + 52.0) - 6.0 * k), 25.0)
    return pose


# --- Several pads at once ---------------------------------------------------------------------------------------------------
def fall_z(t):
    """Height of a booster's base from high up on its landing burn down to the arms: catch_z with the fall before it."""
    if t >= f.T_LANDING_5:
        return catch_z(t)
    burn = max(0.0, f.T_LANDING_5 - max(t, f.T_LANDING_13)) / 8.0
    return catch_z(f.T_LANDING_5) + 380.0 * burn ** 1.6 + 118.0 * max(0.0, f.T_LANDING_13 - t)


class Flyer:
    """Another of the same vehicle, sharing its meshes, with its own plumes to switch."""

    def __init__(self, like, ship=True):
        self.root = la.empty("Flyer", (0.0, 0.0, 0.0))
        bpy.context.view_layer.update()
        base = like.root.matrix_world.inverted()
        plumes = {o.name: key for key, objs in like.booster_sets.items() for o in objs}
        other = {o.name for objs in like.ship_sets.values() for o in objs}
        aboard = {o.name for o in like.ship_root.children_recursive}
        self.plumes = {key: [] for key in like.booster_sets}
        for o in like.root.children_recursive:
            if o.type not in ("MESH", "LIGHT") or o.name in other or (o.name in aboard and not ship):
                continue
            c = o.copy()
            c.parent, c.matrix_parent_inverse = self.root, la.Matrix()
            c.matrix_local = base @ o.matrix_world
            bpy.context.collection.objects.link(c)
            if o.name in plumes:
                self.plumes[plumes[o.name]].append(c)

    def show(self, key):
        for k, objs in self.plumes.items():
            for o in objs:
                o.hide_render = k != key


class Fleet:
    """The whole site with several pads launching and catching, each on its own clock."""

    def __init__(self, name, voxel=2.5, column=200.0):
        self.pads, self.jobs = la.build_site(), []
        up = f.Stack(booster_len=column, rough=0.9)
        f.frost(up)
        down = f.Stack(booster_len=90.0)
        f.scorched(down)
        for i, t0 in FLEET[name].items():
            x, y = la.pads()[i]
            launch = t0 < 300.0
            fly = Flyer(up if launch else down, ship=launch)
            job = {"pad": self.pads[i], "t0": t0, "fly": fly, "xy": (x, y), "launch": launch}
            if launch:
                spot = la.empty("Spot", (x, y, 0.0))
                job["fire"] = Launch._fire()
                for o in job["fire"]:
                    o.parent = spot
                fires = [(x + s * d, y, la.APRON + 6.0) for s in (-1, 1) for d in (15.0, 55.0)]
                mat = cloud.mat_cloud(f"FleetCloud{i}", 0.30, fires=fires, fine=0.20, sky_light=(0.200, 0.170, 0.160))
                blast = exhaust.GroundBlast(la.DECK + 0.4, f.liftoff_height, 8.5)
                job["steam"] = cloud.Cloud(f"FleetCloud{i}", (-380.0, -115.0, la.APRON - 1.0), (380.0, 115.0, 330.0), voxel, mat,
                                           (WideSteam(seed=23 + i).at, blast.at), parent=spot)
                job["hot"] = [mat] + [m for m in {o.active_material for o in job["fire"] if o.type == "MESH"} if m]
            self.jobs.append(job)
        for st in (up, down):                                      # the originals only lend their meshes
            for o in list(st.root.children_recursive) + [st.root]:
                bpy.data.objects.remove(o, do_unlink=True)

    def pose(self, s):
        f._noise_w(s)
        for j in self.jobs:
            t = j["t0"] + s
            j["fly"].show(f.booster_key(t))
            if j["launch"]:
                h = f.liftoff_height(t)
                j["fly"].root.location = (*j["xy"], f.REST_Z + h)
                j["pad"].pose(OPEN, ease((t - ARM_AWAY[0]) / (ARM_AWAY[1] - ARM_AWAY[0])) if t > 0 else 0.0)
                j["steam"].set(t)
                heat = f._burn(j["fire"], t, h)
                for m in j["hot"]:
                    m.node_tree.nodes["Heat"].outputs[0].default_value = heat
            else:
                j["fly"].root.location = (*j["xy"], fall_z(t))
                j["pad"].pose(0.6 * (1.0 - ease(f.arm_closure(t, f.T_CATCH))), 1.0)


def shot_fleet_pair():
    """From the shore side: the first complex's east pad launches while its west pad catches a booster."""
    go = Fleet("fleet_pair", voxel=1.8)

    def pose(t):
        go.pose(t)
        k = ease(share("fleet_pair", t))
        f.track_shaken((-250.0, -900.0, la.APRON + 14.0), (-250.0, 0.0, 150.0 + 40.0 * k), 21.0, t, 0.12)
    return pose


def shot_fleet_row():
    """Down the row of towers from the west with a long lens."""
    go = Fleet("fleet_row")

    def pose(t):
        go.pose(t)
        k = share("fleet_row", t)
        f.track((-2300.0 + 60.0 * k, -900.0, 120.0 + 10.0 * k), (2420.0, 110.0, 230.0), 60.0)
    return pose


def shot_fleet_gulf():
    """From the Gulf, looking up the coast: three complexes at work, mirrored in the water."""
    go = Fleet("fleet_gulf")

    def pose(t):
        go.pose(t)
        k = share("fleet_gulf", t)
        f.track((-2200.0 + 70.0 * k, -2300.0, la.SEA + 14.0), (1750.0 + 70.0 * k, 750.0, 540.0), 29.0)
    return pose


def shot_fleet_air():
    """High over the shore: launches and landings all the way down the coast."""
    go = Fleet("fleet_air", voxel=3.0)

    def pose(t):
        go.pose(t)
        k = share("fleet_air", t)
        f.track((-2300.0 + 160.0 * k, -1900.0, 780.0), (1700.0 + 160.0 * k, 0.0, 330.0), 30.0)
    return pose


BUILD = {name[5:]: fn for name, fn in list(globals().items()) if name.startswith("shot_")}


def prepare(name, res, samples, gpu):
    ss.clear()
    pose = BUILD[name]()
    la.haze_all(TIMES[name][4])
    stills.settings(res, samples, gpu)
    sc = bpy.context.scene
    sc.view_settings.exposure = TIMES[name][3]
    if TIMES[name][1] > -10.0:                                    # shots with a plume or a voxel cloud
        f.march_clouds(sc.cycles)
        sc.cycles.volume_step_rate = 6.0
    return pose


def shoot(pose, t, path):
    pose(t)
    cam = bpy.context.scene.camera.data
    cam.clip_start, cam.clip_end = 0.5, 200000.0
    for m in bpy.data.materials:
        if m.get("swell_node"):
            m.node_tree.nodes[m["swell_node"]].inputs["W"].default_value = 0.10 * (t % 1000.0)
    bpy.context.scene.render.filepath = str(path.resolve())
    bpy.ops.render.render(write_still=True)
    print(f"= {path}", flush=True)


def telemetry(name, t):
    cap = TIMES[name][5]
    return f.telemetry(t) | {"flight": FLIGHT} | ({"caption": cap, "header": "STARBASE LOUISIANA" if name in FLEET else "BEFORE LAUNCH"} if cap else {})


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path)
    ap.add_argument("--stills", type=Path, help="render one frame of each shot here, instead of the film")
    ap.add_argument("--at", type=float, default=0.55, help="with --stills, how far into the shot, 0 to 1")
    ap.add_argument("--shots", default="all")
    ap.add_argument("--res", default="1920x1080")
    ap.add_argument("--samples", type=int, default=64)
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--step", type=int, default=1, help="render every n-th frame, for a quick draft")
    ap.add_argument("--gpu", action="store_true")
    a = ap.parse_args(argv)
    res = tuple(int(v) for v in a.res.split("x"))
    names = [s[0] for s in SHOTS] if a.shots == "all" else a.shots.split(",")
    for name in names:
        t0, t1 = TIMES[name][1:3]
        pose = prepare(name, res, a.samples, a.gpu)
        if a.stills:
            a.stills.mkdir(parents=True, exist_ok=True)
            shoot(pose, t0 + (t1 - t0) * a.at, a.stills / f"{name}.png")
            continue
        d = a.out / name
        d.mkdir(parents=True, exist_ok=True)
        rows = []
        for i in range(0, round((t1 - t0) * a.fps), a.step):
            t, path = t0 + i / a.fps, d / f"{i + 1:04d}.png"
            rows.append(telemetry(name, t) | {"file": path.name})
            if not path.exists():
                shoot(pose, t, path)
        (d / "telemetry.json").write_text(json.dumps(rows, indent=1))
    if a.out and not a.stills:
        order = [s[0] for s in SHOTS if (a.out / s[0] / "telemetry.json").exists()]
        (a.out / "shots.json").write_text(json.dumps({"order": order, "fps": a.fps / a.step}, indent=1))


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:])
