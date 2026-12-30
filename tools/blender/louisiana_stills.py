"""Stills of Starbase Louisiana (louisiana_site.py), some from the very cameras fitted to SpaceX's video, to compare.

    python3 tools/blender/louisiana_stills.py --out /tmp/la --views video_aerial,hero       # with bpy installed, or
    blender -b -P tools/blender/louisiana_stills.py -- --out /tmp/la --res 1920x1080 --samples 128 --gpu
"""
from __future__ import annotations

import argparse
import math
import sys
import time
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
import louisiana_site as la  # noqa: E402, first: it sets the vehicle's length
import flight16_film as f  # noqa: E402, I001
import starship_scene as ss  # noqa: E402


def fitted(focal, yaw, pitch, x, y, z):
    """A camera from the joint fit (thousands of pixels at 1280 wide, radians down, kilometres in the layout's axes)."""
    p = la.at(x * 1000.0 * la.SPACING / 3251.0, y * 1000.0)
    d = (math.cos(yaw) * math.cos(pitch), math.sin(yaw) * math.cos(pitch), -math.sin(pitch))
    pos = (*p, z * 1000.0)
    return pos, tuple(a + 1000.0 * b for a, b in zip(pos, d)), focal * 1000.0 / 1280.0 * 24.89


# name: camera, then the pads that carry a full stack
VIEWS = {
    "video_aerial": (fitted(3.088, 0.232, 0.139, -7.838, -3.153, 1.663), (1, 5)),
    "video_hero": (fitted(6.230, 0.086, 0.020, -1.126, -0.778, 0.108), (1, 5, 7, 9)),
    "video_sea": (fitted(3.764, 0.209, -0.030, -4.971, -2.335, 0.014), (3, 7)),
    "tower_top": (((-150.0, -12.0, 122.0), (0.0, 14.0, 124.0), 42.0), (1,)),
    "mount": (((-105.0, -26.0, 13.0), (0.0, 8.0, 17.0), 38.0), (1,)),
    "pad": (((-230.0, -170.0, 60.0), (0.0, 8.0, 62.0), 25.0), (1,)),
    "farm": (((-700.0, 380.0, 190.0), (-300.0, 660.0, 0.0), 26.0), ()),
    "assembly": (((15900.0, 1330.0, 62.0), (16560.0, 1452.0, 56.0), 34.0), ()),
    "assembly_far": (((-1400.0, 60.0, 108.0), (16560.0, 1440.0, 50.0), 700.0), ()),
    "assembly_door": (((16405.0, 1465.0, 9.0), (16580.0, 1535.0, 44.0), 20.0), ()),
    "assembly_above": (((13900.0, 700.0, 640.0), (16600.0, 1400.0, 20.0), 70.0), ()),
    "transporter": (((-352.0, 372.0, 3.3), (-339.5, 414.0, 11.0), 24.0), (1,)),
}


def vehicle(xy, z, both=False):
    """A stack without its plumes, at a base height."""
    st = f.Stack()
    f.frost(st) if both else None
    st.root.location = (*xy, z)
    for objs in [*st.booster_sets.values(), *st.ship_sets.values()]:
        for o in objs:
            bpy.data.objects.remove(o, do_unlink=True)
    return st


def twin(st, xy, z):
    """Another of the same vehicle, sharing its meshes."""
    root = la.empty("Twin", (*xy, z))
    bpy.context.view_layer.update()
    base = st.root.matrix_world.inverted()
    for o in st.root.children_recursive:
        if o.type == "MESH":
            c = la._copy(o)
            c.parent, c.matrix_local = root, base @ o.matrix_world
    return root


def build(name):
    (pos, target, lens), full = VIEWS[name]
    pads = la.build_site()
    st = None
    for i in full:
        xy = la.pads()[i]
        st = vehicle(xy, f.REST_Z) if st is None else (twin(st, xy, f.REST_Z), st)[1]
    if name == "transporter":
        t = la.Transporter((-339.5, 418.0), 0.0, 1.85)
        ship = f.Stack()
        for o in [ship.booster_root] + list(ship.booster_root.children_recursive):
            o.hide_render = True
        ship.show(None, None)
        ship.root.location = (-339.5, 418.0, 1.85 + t.SEAT - f.BOOSTER_H)
        la.grow_grass((-350, 382), 34, 5000, 0.0, keep=lambda x, y: math.hypot(x - pos[0], y - pos[1]) > 2.5 and y < 396)
    if name == "video_sea":
        d = (math.cos(0.209 + 0.085), math.sin(0.209 + 0.085))
        la.build_trawler((pos[0] + 330.0 * d[0], pos[1] + 330.0 * d[1]), 0.35 + math.pi / 2 - 0.9)
    for p in pads:
        p.pose(0.0, 0.0)
    la.haze_all(120000.0 if pos[2] > 1000.0 else 50000.0)
    cam = ss.camera(pos, target, lens)
    cam.data.clip_end = 200000.0
    cam.data.clip_start = 0.5


def settings(res, samples, gpu=False, oidn=True):
    ss.setup_render(res, samples)
    sc = bpy.context.scene
    sc.view_settings.exposure = -0.15
    sc.cycles.max_bounces, sc.cycles.diffuse_bounces, sc.cycles.glossy_bounces, sc.cycles.transparent_max_bounces = 4, 2, 3, 12
    sc.cycles.sample_clamp_indirect = 4.0
    if gpu:
        f.use_gpu(sc.cycles)
    if oidn:
        sc.cycles.use_denoising, sc.cycles.denoiser = True, "OPENIMAGEDENOISE"


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--res", default="1280x720")
    ap.add_argument("--samples", type=int, default=32)
    ap.add_argument("--views", default="all")
    ap.add_argument("--gpu", action="store_true")
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    for name in list(VIEWS) if a.views == "all" else a.views.split(","):
        t = time.time()
        ss.clear()
        build(name)
        t1 = time.time()
        settings(tuple(int(v) for v in a.res.split("x")), a.samples, a.gpu)
        bpy.context.scene.render.filepath = str((a.out / f"{name}.png").resolve())
        bpy.ops.render.render(write_still=True)
        print(f"= {name}: built in {t1 - t:.0f} s, rendered in {time.time() - t1:.0f} s", flush=True)


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:])
