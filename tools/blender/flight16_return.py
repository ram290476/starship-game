"""The caught booster goes home: Flight 16 film shots between the booster's catch and the ship's orbital burn.

Ram (Dec 29, 2026): "there should be a scene where the booster that is caught is put back on the transport stand, next to the
tower, and transported back to production site." SpaceX's night video of a booster coming off Pad 2 sets the order: the
arms swing it beside the tower and lower it onto the stand, let go, and the transporter takes it away with its escort,
down Highway 4 and back into Megabay 1. The pad rig, transporter, road and site are the rollout film's.

Speeds are quicker than the real thing, which takes hours. ASSUMED for the film.
"""
from __future__ import annotations

import math
from types import SimpleNamespace

import bpy
from mathutils import Vector

import rollout_film as rf
import starbase_site as sb

fm = rf.fm
FLIGHT_T = (400.0, 411.5, 418.0, 430.0, 440.0)            # places in the cut list, not mission times: the clock isn't shown
HOLD_Z = 27.5                                             # the booster's base while the arms carry it clear of the mount
DOWN_Z = rf.ROAD_Z + sb.BOOSTER_ON                        # and once it stands on the transporter


def flown_booster():
    """The booster after its flight: the clean steel dulled by soot and heat, as in the landing shots."""
    b = rf.booster()
    fm.scorched(SimpleNamespace(booster_root=b))
    return b


def back(path):
    return sb.Path2([(p.x, p.y) for p in reversed(path.p)], path.ease)


def lower():
    """Beside Pad 2 at night: the arms swing the booster off the mount's side and lower it to the waiting transporter."""
    rig = rf.PadRig(True, "booster")
    tr, b = sb.Transporter("booster"), flown_booster()
    rf.park(rig, tr)

    def pose(t):
        s = t - FLIGHT_T[0]
        k = s / 11.0
        z = HOLD_Z + (DOWN_Z + 1.2 - HOLD_Z) * rf.ease((s - 4.6) / 6.6)
        rig.hang(b, z, rf.SWING * rf.ease((s + 0.6) / 5.6))
        fm.track(rf.mixv((96, -140, 17), (112, -122, 15), k), rf.mixv((9, 12, 52), (16, 12, 36), k), 21.0)
    return pose


def touch():
    """Close on the stand: the booster settles on it, then the arms sink clear of the grid fins and open."""
    rig = rf.PadRig(True, "booster")
    tr, b = sb.Transporter("booster"), flown_booster()
    rf.park(rig, tr)
    at = rig.hold(DOWN_Z, rf.SWING)
    sb.lamp("AREA", (at.x + 16, at.y - 26, 15.0), 9000.0, (0.95, 0.97, 1.0), (at.x, at.y, 8.0), 5.0)

    def pose(t):
        s = t - FLIGHT_T[1]
        z = DOWN_Z + 1.5 * (1.0 - rf.ease(s / 3.2))
        rig.hang(b, z, rf.SWING)
        if s > 3.4:
            rig.hold(DOWN_Z - 1.0 * rf.ease((s - 3.4) / 1.4), rf.SWING, 1.0 - rf.ease((s - 4.2) / 2.2))
        k = s / 6.0
        fm.track((at.x + 15 - 2 * k, at.y - 27, 8.0), (at.x - 0.5, at.y, 7.6), 20.0)
    return pose


def away_path(at):
    """Off the pad from beside the tower, passing in front of the deluge farm."""
    return sb.Path2([(at.x - 60.0, at.y + 10.6), (at.x, at.y), (at.x + 34, at.y - 8), (at.x + 90, at.y - 42), (at.x + 260, at.y - 150)], 12.0)


def away():
    """The transporter takes the booster away from the tower, its escort's lights going, the arms open above."""
    rig = rf.PadRig(True, "booster")
    at = rig.hold(DOWN_Z - 1.0, rf.SWING, 0.0)
    tr, b = sb.Transporter("booster"), flown_booster()
    sb.load(tr, b, sb.BOOSTER_ON, rf.BOOSTER_YAW)
    cv = sb.Convoy(True, ahead=((32, -2.4, "truck"), (52, -2, "police"), (54, 3, "police")), behind=())
    path = away_path(at)
    s0 = path.near(at.x, at.y)

    def pose(t):
        s = t - FLIGHT_T[2]
        d = s0 + 1.4 * s + 0.24 * s * s                   # pulling away
        p, h = path.at(d)
        tr.place(Vector((p.x, p.y, rf.ROAD_Z)), h + math.pi, -d)   # it backs out the way it came in
        cv.move(path, d, t)
        for o in [c[0] for c in cv.cars] + [c[0] for c in cv.lights]:
            o.location.z += rf.ROAD_Z
        k = s / 8.0
        fm.track(rf.mixv((118, -92, 9.5), (128, -84, 8.5), k), rf.mixv((26, 12, 30), (42, 8, 30), k), 19.0)
    return pose


def road():
    """Highway 4 at night: the convoy leads the booster home, the launch towers lit behind it."""
    sb.build_site(True, plants=True, east=True)
    before = set(bpy.data.objects)
    rf.far_towers()
    for o in set(bpy.data.objects) - before:              # floodlit steel, seen from kilometres off
        if o.type == "EMPTY" and o.parent is None:
            sb.lamp("SPOT", o.location + Vector((-60, -150, 20)), 2.5e6, (0.93, 0.97, 1.0),
                    o.location + Vector((0, 30, 70)), 3.0, 60)
    path = back(sb.BOOSTER_PATH)
    tr, b = sb.Transporter("booster"), flown_booster()
    sb.load(tr, b, sb.BOOSTER_ON, rf.BOOSTER_YAW)
    cv = sb.Convoy(True)
    s0 = path.near(1400, 1200)
    sb.grow_verge(path, s0 + 60, s0 + 190, per_m=5.0)
    q = path.at(s0 + 165, 14)[0]
    sb.lamp("SPOT", q + Vector((0, 0, 8)), 9000.0, (1.0, 0.90, 0.74), path.at(s0 + 112, 4)[0], 0.4, 85)

    def pose(t):
        s = t - FLIGHT_T[3]
        d = s0 + 3.0 * s
        tr.drive(path, d)
        cv.move(path, d, t)
        c, a = path.at(s0 + 150, 10.5)[0], path.at(d, 0)[0]
        fm.track((c.x, c.y, 1.9), (a.x, a.y, 23.0), 19.0)
    return pose


def home():
    """Back at the production site: the booster rolls in through Megabay 1's door."""
    sb.build_site(True, village=False, garden=False)
    path = back(sb.BOOSTER_PATH)
    tr, b = sb.Transporter("booster"), flown_booster()
    sb.load(tr, b, sb.BOOSTER_ON, rf.BOOSTER_YAW)
    cv = sb.Convoy(True, ahead=(), behind=((-34, 9, "truck"),), floods=False)

    def pose(t):
        s = t - FLIGHT_T[4]
        d = path.length - 42.0 + 2.6 * s                  # the door is 20 m from the path's end
        tr.drive(path, d)
        cv.move(path, d, t)
        k = s / 8.0
        c = sb.DOOR1 + sb.N * 46 - sb.U * (24 - 4 * k)
        fm.track((c.x, c.y, 2.0), tuple(sb.DOOR1 + sb.N * (6 - 4 * k) + Vector((0, 0, 27.0))), 12.0)
    return pose
