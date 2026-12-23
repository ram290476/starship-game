"""Orbital Pez door and Starlink V3 deploy for the Flight 16 film.

Finished door and satellite models are produced separately and loaded from local files that are
never committed:

    FLIGHT16_PEZ_ASSETS   directory, default tools/blender/assets/pez/
        ship_payload_door.glb    hinged Pez door / slot; origin at the ship's payload-bay door
        pez_dispenser.glb        optional internal dispenser rack
        starlink_v3.glb          one Starlink V3; origin at the bus centre

    STARLINK_V3_GLB       optional override path for the satellite mesh
    Also accepted if already fetched locally (never committed):
        unreal/ExternalMedia/models/starlink_v3.glb

If those files are absent, this module builds labelled placeholder geometry so the orbit and
deploy shots can be timed. Placeholders are not the finished look: they are waiting on the
separate Pez door and Starlink V3 renders.

Integration point for the finished assets: `attach_payload_hardware()` and `attach_starlink()`.
The film's `shot_ship_orbit` and `shot_pez_deploy` call those two functions and then drive
`set_door_open()` and `pose_deployed_sats()`.
"""
from __future__ import annotations

import math
import os
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

import starship_scene as ss

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SHIP_H = ss.VEHICLE["ship_h"]
SHIP_R = ss.VEHICLE["diameter"] / 2
Z_OG = SHIP_H * 0.68
DOOR_Z = Z_OG - 4.5                       # payload door on the leeward barrel, as build_ship()
DOOR_A = math.radians(180.0)              # door faces -X
N_PLACEHOLDER_SATS = 4                    # film timing only; a flown stack is 20-26 sats
PLACEHOLDER_NOTE = "PLACEHOLDER waiting on finished Pez door and Starlink V3 renders"


def pez_asset_dir() -> Path:
    env = os.environ.get("FLIGHT16_PEZ_ASSETS")
    return Path(env) if env else HERE / "assets" / "pez"


def door_asset_path() -> Path:
    return pez_asset_dir() / "ship_payload_door.glb"


def dispenser_asset_path() -> Path:
    return pez_asset_dir() / "pez_dispenser.glb"


def starlink_asset_path() -> Path | None:
    env = os.environ.get("STARLINK_V3_GLB")
    candidates = []
    if env:
        candidates.append(Path(env))
    candidates.append(pez_asset_dir() / "starlink_v3.glb")
    candidates.append(REPO / "unreal" / "ExternalMedia" / "models" / "starlink_v3.glb")
    for p in candidates:
        if p.is_file():
            return p
    return None


def assets_ready() -> dict:
    sat = starlink_asset_path()
    return {
        "door": door_asset_path().is_file(),
        "dispenser": dispenser_asset_path().is_file(),
        "starlink": sat is not None,
        "starlink_path": str(sat) if sat else "",
        "placeholder": not (door_asset_path().is_file() and sat is not None),
        "note": PLACEHOLDER_NOTE,
    }


def _import_glb(path: Path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(path))
    return [o for o in bpy.data.objects if o not in before]


def _parent(objs, root):
    for o in objs:
        o.parent = root
    return objs


def _placeholder_door(ship_root):
    """Minimal hinged panel at the payload-door station. Not the finished Pez door."""
    hinge = bpy.data.objects.new("PlaceholderPezDoorHinge", None)
    bpy.context.collection.objects.link(hinge)
    hinge.parent = ship_root
    hinge.location = (math.cos(DOOR_A) * (SHIP_R + 0.04), math.sin(DOOR_A) * (SHIP_R + 0.04), DOOR_Z)
    hinge.rotation_euler = (0.0, 0.0, DOOR_A)
    bm = bmesh.new()
    ss.box(bm, (-0.06, 0.0, 0.0), (0.12, 4.2, 1.2))
    door = ss.new_obj("PlaceholderPezDoor", bm, ss.mat_metal("PlaceholderDoor", (0.55, 0.55, 0.57), 0.4, 0.6),
                      smooth=False)
    door.parent = hinge
    slot = bmesh.new()
    ss.box(slot, (-0.35, 0.0, 0.0), (0.7, 3.6, 0.55))
    bay = ss.new_obj("PlaceholderPezSlot", slot, ss.mat_metal("PlaceholderSlot", (0.12, 0.12, 0.13), 0.7, 0.2),
                     smooth=False)
    bay.parent = ship_root
    bay.location = (math.cos(DOOR_A) * (SHIP_R - 0.2), math.sin(DOOR_A) * (SHIP_R - 0.2), DOOR_Z)
    bay.rotation_euler.z = DOOR_A
    hinge["placeholder"] = True
    hinge["note"] = PLACEHOLDER_NOTE
    return {"hinge": hinge, "door": door, "slot": bay, "placeholder": True, "note": PLACEHOLDER_NOTE}


def attach_payload_hardware(ship_root):
    """Load the finished Pez door (and optional dispenser) or a labelled placeholder.

    Returns a dict with hinge/door objects and `placeholder` True when the finished GLB is absent.
    """
    path = door_asset_path()
    if path.is_file():
        objs = _parent(_import_glb(path), ship_root)
        hinge = next((o for o in objs if "hinge" in o.name.lower() or "door" in o.name.lower()), objs[0])
        extra = []
        dpath = dispenser_asset_path()
        if dpath.is_file():
            extra = _parent(_import_glb(dpath), ship_root)
        return {"hinge": hinge, "door": hinge, "slot": None, "imported": objs + extra,
                "placeholder": False, "note": f"loaded {path}"}
    return _placeholder_door(ship_root)


def set_door_open(hardware, frac):
    """0 closed .. 1 open. Placeholder door swings out about its hinge; imported doors use the same hinge."""
    frac = min(1.0, max(0.0, frac))
    hinge = hardware["hinge"]
    hinge.rotation_euler.y = math.radians(-95.0 * frac)


def _placeholder_starlink(name):
    """Flat slab standing in for a Starlink V3 bus. Not the finished satellite."""
    bm = bmesh.new()
    ss.box(bm, (0, 0, 0), (0.25, 3.2, 1.4))
    ob = ss.new_obj(name, bm, ss.mat_metal("PlaceholderStarlink", (0.72, 0.74, 0.78), 0.35, 0.4), smooth=False)
    ob["placeholder"] = True
    ob["note"] = PLACEHOLDER_NOTE
    return ob


def attach_starlink(index, ship_root):
    """Load one Starlink V3 or a labelled placeholder slab. Parent is the ship until deploy."""
    path = starlink_asset_path()
    if path is not None:
        objs = _import_glb(path)
        root = bpy.data.objects.new(f"StarlinkV3_{index:02d}", None)
        bpy.context.collection.objects.link(root)
        for o in objs:
            o.parent = root
        root.parent = ship_root
        root["placeholder"] = False
        return root
    ob = _placeholder_starlink(f"PlaceholderStarlinkV3_{index:02d}")
    ob.parent = ship_root
    return ob


def stack_in_bay(sats):
    """Park satellites in the Pez stack behind the door, still inside the ship."""
    for i, ob in enumerate(sats):
        ob.parent = sats[0].parent
        ob.location = (math.cos(DOOR_A) * (SHIP_R - 1.1), math.sin(DOOR_A) * (SHIP_R - 1.1),
                       DOOR_Z + 0.35 * i)
        ob.rotation_euler = (0.0, 0.0, DOOR_A)
        ob.hide_render = True


def pose_deployed_sats(sats, t, t0, interval=1.4):
    """Slide satellites out of the slot one by one. `interval` is film seconds, not the 68 s flight cadence."""
    n = len(sats)
    for i, ob in enumerate(sats):
        start = t0 + i * interval
        u = (t - start) / max(0.2, interval * 0.85)
        if u <= 0.0:
            ob.hide_render = True
            continue
        ob.hide_render = False
        u = min(1.0, u)
        # Out along -X (the door), then a short drift away from the ship.
        dist = 1.2 + 18.0 * (u * u * (3 - 2 * u))
        ob.location = (-SHIP_R - dist, 0.15 * i, DOOR_Z + 0.2 * i + 0.4 * u)
        ob.rotation_euler = (math.radians(8.0 * u), math.radians(12.0 * i), math.radians(-6.0 * u))
    return min(n, max(0, int((t - t0) / interval) + 1))
