"""Stills of Starbase Pad 2 on its own: the tower with the ship quick disconnect arm and the chopsticks, and the
launch mount, with the stack standing on it or with the pad empty. Same Pad 2 as the Flight 16 film
(flight16_film.py), lit by a low morning sun as in SpaceX's Booster 23 photos (X, Dec 22, 2026).

    blender -b -P tools/blender/pad2_stills.py -- --out /tmp/pad2 --res 1280x720 --samples 48
    python3 tools/blender/finish_stills.py /tmp/pad2 /tmp/pad2_final      # denoise and grade (CPU renders)
    # Mac mini: add --gpu --oidn and a bigger --res, e.g. --res 3840x2160 --samples 256
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
import flight16_film as f  # noqa: E402
import starship_scene as ss  # noqa: E402

# name: (camera position, look-at point, lens mm, stack: True on the pad / "catch" booster held / False none,\n#        ship arm mated 0..1, arms closed 0..1)
VIEWS = {
    "tower_stack": ((-175.0, -95.0, f.APRON_Z + 5.0), (0.0, 13.0, 80.0), 20.0, True, 1.0, 0.0),
    "arms_and_ship_qd": ((-60.0, -18.0, 108.0), (0.0, 12.0, 112.0), 20.0, True, 1.0, 0.0),
    "launch_mount": ((-30.0, -36.0, 30.0), (0.0, 0.0, 21.0), 18.0, True, 1.0, 0.0),
    "booster_caught": ((-58.0, -22.0, f.ARM_Z + 9.0), (0.0, 4.0, f.ARM_Z + 3.0), 26.0, "catch", 0.0, 1.0),
    "empty_pad": ((-38.0, -46.0, 40.0), (0.0, 4.0, 16.0), 16.0, False, 0.0, 1.0),
    "pad_aerial": ((-160.0, -190.0, 120.0), (0.0, 8.0, 24.0), 24.0, False, 0.0, 0.0),
    # Straight down from a drone, as in SpaceX's "Critical Path".
    "pad_topdown": ((0.0, -2.0, 125.0), (0.0, 0.0, 5.0), 34.0, False, 0.0, 0.0),
    "mount_front": ((10.0, -95.0, 22.0), (0.0, 0.0, 14.0), 36.0, False, 0.0, 0.0),
    # The drone view at 69 s in "Critical Path": the tower, the stack, the deluge farm and the propellant farm.
    "site_drone": ((-95.0, -165.0, 235.0), (38.0, 28.0, 32.0), 25.0, True, 1.0, 0.0),
    "farms": ((40.0, -60.0, 95.0), (95.0, 45.0, 5.0), 24.0, False, 0.0, 0.0),
    # The close-ups in Ram's Pad 2 video.
    "arms_open": ((-6.0, -42.0, f.ARM_Z + 22.0), (0.0, 14.0, f.ARM_Z - 4.0), 24.0, False, 0.0, 0.0),
    "ship_qd": ((-42.0, 24.0, 104.0), (-8.0, 20.0, 96.0), 24.0, True, 1.0, 0.0),
    "clamps": ((-9.0, 14.0, 29.0), (0.5, -5.0, 20.5), 20.0, False, 0.0, 0.0),
    # From high above, as in the NOAA aerial of January 2026 that the trench and the ground were matched to.
    "pad_overhead": ((70.0, -150.0, 430.0), (0.0, 0.0, 8.0), 32.0, False, 0.0, 0.0),
    # On the apron at the south-east end of the flame trench, looking up it to the mount.
    "flame_trench": ((*f.trench_world((60.0, -4.0)), f.APRON_Z + 7.0), (*f.trench_world((0.0, 0.0)), 10.0), 20.0,
                     False, 0.0, 0.0),
}


SUN_AZ = 215.0          # low sun behind the cameras, lighting the tower's pad face


def build(name):
    pos, target, lens, stack_on, qd, closure = VIEWS[name]
    f.pad_set(arm_z=f.ARM_Z, closure=closure, qd=qd, sun=(16, SUN_AZ))
    if stack_on:
        stack = f.Stack()
        stack.root.location = (0, 0, f.REST_Z if stack_on is True else f.catch_base_z())
        if stack_on == "catch":                                  # the booster alone, held by its grid fins
            for o in [stack.ship_root] + list(stack.ship_root.children_recursive):
                o.hide_render = True
        stack.show(None, None)
        f.frost(stack)
        for objs in list(stack.booster_sets.values()) + list(stack.ship_sets.values()):
            for o in objs:
                o.hide_render = True
    ss.camera(pos, target, lens)


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--res", default="1280x720")
    ap.add_argument("--samples", type=int, default=48)
    ap.add_argument("--views", default="all")
    ap.add_argument("--gpu", action="store_true")
    ap.add_argument("--oidn", action="store_true")
    a = ap.parse_args(argv)
    res = tuple(int(v) for v in a.res.split("x"))
    names = list(VIEWS) if a.views == "all" else a.views.split(",")
    a.out.mkdir(parents=True, exist_ok=True)
    for name in names:
        ss.clear()
        build(name)
        ss.setup_render(res, a.samples)
        sc = bpy.context.scene.cycles
        bpy.context.scene.view_settings.exposure = -0.3
        if a.gpu:
            prefs = bpy.context.preferences.addons["cycles"].preferences
            for kind in ("METAL", "OPTIX", "CUDA", "HIP"):
                try:
                    prefs.compute_device_type = kind
                    break
                except TypeError:
                    continue
            prefs.get_devices()
            for d in prefs.devices:
                d.use = True
            sc.device = "GPU"
        if a.oidn:
            sc.use_denoising = True
            sc.denoiser = "OPENIMAGEDENOISE"
        bpy.context.scene.render.filepath = str((a.out / f"{name}.png").resolve())
        bpy.ops.render.render(write_still=True)
        print(f"= {a.out / name}.png", flush=True)


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
