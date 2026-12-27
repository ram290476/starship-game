"""Stills of Pad 2 with the stack on it: the whole stack side on, the quick disconnects mated and let go.

blender -b --factory-startup -P tools/blender/pad_stills.py -- <out dir> [view,view]     (VEH_SAMPLES sets the samples)
"""
import os
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import flight16_film as film  # noqa: E402
import starship_scene as ss  # noqa: E402

args = sys.argv[sys.argv.index("--") + 1:]
QD_Z = film.REST_Z + film.BOOSTER_H + 2.2
VIEWS = {   # name: (camera, target, lens, seconds from liftoff, size)
    "stack_side": ((-330.0, 10.0, 12.0), (0.0, 13.0, 74.0), 70.0, -60.0, (800, 1200)),
    "ship_qd": ((-46.0, -12.0, QD_Z + 3.0), (0.0, 9.0, QD_Z), 40.0, -60.0, (1280, 720)),
    "ship_qd_close": ((-13.0, 1.0, QD_Z + 6.0), (0.0, 6.5, QD_Z + 1.5), 32.0, -60.0, (1280, 720)),
    "ship_qd_away": ((-46.0, -12.0, QD_Z + 3.0), (0.0, 9.0, QD_Z), 40.0, 0.0, (1280, 720)),
    "booster_qd": ((-0.8, -12.5, film.MOUNT_H + 5.2), (0.0, -4.5, film.MOUNT_H + 2.6), 20.0, -60.0, (1280, 720)),
    "booster_qd_away": ((-0.8, -12.5, film.MOUNT_H + 5.2), (0.0, -4.5, film.MOUNT_H + 2.6), 20.0, 0.75, (1280, 720)),
}
ss.clear()
pad = film.pad_set(closure=1.0)
stack = film.Stack()
film.stand(stack)
if "bare" in args:
    for slot_ob in stack.booster_root.children_recursive:           # no frost, as when the stack stands empty
        for slot in getattr(slot_ob, "material_slots", ()):
            if slot.material and slot.material.name.startswith("Frost"):
                slot.material = bpy.data.materials["Stainless"]
for name in (args[1].split(",") if len(args) > 1 else VIEWS):
    pos, aim, lens, t, size = VIEWS[name]
    film.let_go(pad, t)
    cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
    bpy.context.collection.objects.link(cam)
    cam.location, cam.data.lens, cam.data.clip_end = pos, lens, 1e5
    cam.rotation_euler = (Vector(aim) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.camera = cam
    ss.setup_render(size, int(os.environ.get("VEH_SAMPLES", "32")))
    bpy.context.scene.render.filepath = f"{args[0]}/{name}.png"
    bpy.ops.render.render(write_still=True)
