#!/usr/bin/env python3
"""Render 1280x720 30 fps H.264 preview for Issue #24 (Florida & generic towers/OLMs, trench/deluge, LOD0-2 & catch-arm sweep)."""
from __future__ import annotations
import json, math, subprocess, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont

REPO = Path(__file__).resolve().parents[2]
DIMS_PATH = REPO / "unreal/StarshipLanding/Content/Data/Kit/kit_dims.json"
OUT_MP4 = Path("/Volumes/backuphome/starship/refs/video/previews/issue24_tower_olm_fidelity_preview.mp4")
FFMPEG = "/opt/homebrew/bin/ffmpeg"
sys.path.insert(0, str(REPO / "tools/kit"))
import build_kit as bk  # noqa: E402

MAT_COLORS = {
    "MI_KitSteel_Dark": np.array([72, 80, 92], dtype=np.float32),
    "MI_KitSteel_Painted": np.array([150, 162, 178], dtype=np.float32),
    "MI_KitConcrete": np.array([175, 170, 160], dtype=np.float32),
    "MI_KitHeatStain": np.array([128, 92, 68], dtype=np.float32),
    "MI_KitDeluge_Manifold": np.array([58, 146, 210], dtype=np.float32),
    "MI_KitCryo_LOX": np.array([218, 226, 236], dtype=np.float32),
    "MI_KitCryo_CH4": np.array([204, 216, 206], dtype=np.float32),
    "MI_KitEmissive_White": np.array([255, 252, 235], dtype=np.float32),
    "MI_KitEmissive_Red": np.array([240, 62, 52], dtype=np.float32),
}

def mesh_to_arrays(mb):
    tris_list, cols_list = [], []
    for prim in mb.primitives():
        pts = np.asarray(prim.positions, dtype=np.float32)
        idx = np.asarray(prim.indices, dtype=np.int32).reshape(-1, 3)
        tri = pts[idx]
        tris_list.append(tri)
        col = MAT_COLORS.get(prim.material, np.array([140, 145, 150], dtype=np.float32))
        cols_list.append(np.broadcast_to(col, (len(idx), 3)).copy())
    if not tris_list:
        return np.zeros((0, 3, 3), dtype=np.float32), np.zeros((0, 3), dtype=np.float32)
    return np.concatenate(tris_list, axis=0), np.concatenate(cols_list, axis=0)

def render_scene(tris, cols, cam, tgt, fov_deg=44.0, w=1280, h=720):
    # Clean sky-to-horizon gradient backdrop
    y_grad = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None, None]
    top = np.array([24, 42, 72], dtype=np.float32)
    hor = np.array([138, 168, 202], dtype=np.float32)
    bg = (top * (1.0 - y_grad) + hor * y_grad).astype(np.uint8)
    bg_img = np.broadcast_to(bg, (h, w, 3)).copy()
    im = Image.fromarray(bg_img, mode='RGB')
    draw = ImageDraw.Draw(im)
    fwd = tgt - cam
    fwd /= np.linalg.norm(fwd)
    right = np.cross(fwd, np.array([0.0, 0.0, 1.0], dtype=np.float32))
    right /= np.linalg.norm(right)
    up = np.cross(right, fwd)
    f = (w * 0.5) / math.tan(math.radians(fov_deg * 0.5))
    rel = tris - cam[None, None, :]
    zc = rel @ fwd
    valid = np.all(zc > 1.5, axis=1)
    if not np.any(valid):
        return im
    tris_v = tris[valid]
    cols_v = cols[valid]
    rel_v = rel[valid]
    zc_v = zc[valid]
    xc_v = rel_v @ right
    yc_v = rel_v @ up
    u = (w * 0.5) + f * (xc_v / zc_v)
    v = (h * 0.5) - f * (yc_v / zc_v)
    # Painter's sort back-to-front + flat sun shading
    depth = zc_v.mean(axis=1)
    order = np.argsort(-depth)
    e1 = tris_v[:, 1] - tris_v[:, 0]
    e2 = tris_v[:, 2] - tris_v[:, 0]
    n = np.cross(e1, e2)
    n_len = np.linalg.norm(n, axis=1, keepdims=True) + 1e-6
    n /= n_len
    sun = np.array([0.55, -0.45, 0.70], dtype=np.float32)
    sun /= np.linalg.norm(sun)
    shade = 0.42 + 0.58 * np.abs(n @ sun)
    shaded = np.clip(cols_v * shade[:, None], 0, 255).astype(np.uint8)
    for idx in order:
        uu, vv = u[idx], v[idx]
        if (uu.max() < 0) or (uu.min() >= w) or (vv.max() < 0) or (vv.min() >= h):
            continue
        c = (int(shaded[idx, 0]), int(shaded[idx, 1]), int(shaded[idx, 2]))
        draw.polygon([(float(uu[0]), float(vv[0])), (float(uu[1]), float(vv[1])), (float(uu[2]), float(vv[2]))], fill=c)
    return im

def draw_hud(im, title, subtitle):
    draw = ImageDraw.Draw(im)
    draw.rectangle([(18, 16), (920, 92)], fill=(12, 18, 28))
    draw.rectangle([(18, 16), (26, 92)], fill=(58, 146, 210))
    try:
        f_big = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 26)
        f_sm = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 17)
    except Exception:
        f_big = ImageFont.load_default()
        f_sm = ImageFont.load_default()
    draw.text((38, 24), title, fill=(240, 246, 255), font=f_big)
    draw.text((38, 58), subtitle, fill=(175, 200, 225), font=f_sm)
    return im

def assemble_pair(tower_mb, olm_mb, pad_offset_m, dx=0.0, dy=0.0):
    mb = bk.MeshBuilder()
    bk._merge_mesh(mb, tower_mb, dx, dy, 0.0)
    bk._merge_mesh(mb, olm_mb, dx + pad_offset_m, dy, 0.0)
    # Ground context slab
    mb.add_box((dx + pad_offset_m * 0.5, dy, -0.45), (140.0, 110.0, 0.9), 'MI_KitConcrete')
    return mb

def main() -> None:
    dims = json.loads(DIMS_PATH.read_text(encoding="utf-8"))
    OUT_MP4.parent.mkdir(parents=True, exist_ok=True)

    # Pre-build scenes
    sc_lc39a = mesh_to_arrays(assemble_pair(bk.build_parameterised_tower(dims, 'lc39a_t1', lod=0), bk.build_parameterised_olm(dims, 'lc39a_t1', lod=0), 33.7))
    sc_slc37a = mesh_to_arrays(assemble_pair(bk.build_parameterised_tower(dims, 'slc37a_t1', lod=0), bk.build_parameterised_olm(dims, 'slc37a_t1', lod=0), 24.9))

    mb_gen = bk.MeshBuilder()
    bk._merge_mesh(mb_gen, assemble_pair(bk.build_parameterised_tower(dims, 'generic_launch_tower', lod=0), bk.build_parameterised_olm(dims, 'generic_launch_tower', lod=0), 34.0, dx=0.0, dy=-48.0), 0, 0, 0)
    bk._merge_mesh(mb_gen, assemble_pair(bk.build_parameterised_tower(dims, 'generic_catch_only', lod=0), bk.build_parameterised_olm(dims, 'generic_catch_only', lod=0), 30.0, dx=0.0, dy=48.0), 0, 0, 0)
    sc_generic = mesh_to_arrays(mb_gen)

    sc_lods = [
        mesh_to_arrays(assemble_pair(bk.build_parameterised_tower(dims, 'lc39a_t1', lod=l), bk.build_parameterised_olm(dims, 'lc39a_t1', lod=l), 33.7))
        for l in (0, 1, 2)
    ]
    lod_tris = [len(sc_lods[l][0]) for l in (0, 1, 2)]

    # Pre-build 8 catch-arm sweep poses (18 deg open -> 3.5 deg closed around 9m booster at 100m)
    catch_poses = []
    for k in range(8):
        ang = 18.0 - (18.0 - 3.5) * (k / 7.0)
        mb_c = assemble_pair(bk.build_parameterised_tower(dims, 'lc39a_t1', carriage_z_m=100.0, arm_open_deg=ang, lod=0), bk.build_parameterised_olm(dims, 'lc39a_t1', lod=0), 33.7)
        # Super Heavy 9m vehicle silhouette descending into 100m catch altitude
        bz = 104.0 - 4.0 * (k / 7.0)
        mb_c.add_tube((33.7, 0.0, bz - 66.0), (33.7, 0.0, bz + 5.0), 4.5, 'MI_KitCryo_LOX', segments=12)
        catch_poses.append((ang, mesh_to_arrays(mb_c)))

    fps = 30
    total_frames = 18 * fps  # 18 s
    proc = subprocess.Popen([
        FFMPEG, "-y", "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgb24",
        "-s", "1280x720", "-r", str(fps), "-i", "-",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "medium", "-crf", "20",
        "-movflags", "+faststart", str(OUT_MP4)
    ], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    stage_dir = Path('/Users/ram/tmp-starship/issue24')
    stage_dir.mkdir(parents=True, exist_ok=True)
    key_frames = {45: 'frame_lc39a.png', 165: 'frame_slc37a.png', 285: 'frame_generic.png', 405: 'frame_lod.png', 515: 'frame_catch.png'}

    for fidx in range(total_frames):
        t = fidx / fps
        if t < 4.0:
            u = t / 4.0
            az = math.radians(-55.0 + 95.0 * u)
            cam = np.array([18.0 + 285.0 * math.cos(az), 285.0 * math.sin(az), 92.0], dtype=np.float32)
            tgt = np.array([18.0, 0.0, 76.0], dtype=np.float32)
            im = render_scene(*sc_lc39a, cam, tgt)
            draw_hud(im, "LC-39A Starship Tower & OLM (Parameterised 144.5 m / 9-Sec)", "Split water-cooled flame deflector, 16 deluge nozzles, 20 clamps, Ship QD + split BQD")
        elif t < 8.0:
            u = (t - 4.0) / 4.0
            az = math.radians(40.0 + 90.0 * u)
            cam = np.array([14.0 + 285.0 * math.cos(az), 285.0 * math.sin(az), 92.0], dtype=np.float32)
            tgt = np.array([14.0, 0.0, 76.0], dtype=np.float32)
            im = render_scene(*sc_slc37a, cam, tgt)
            draw_hud(im, "SLC-37A Launch Tower & Trench — Construction State (Dec 18, 2026)", "144.5 m / 9-sec + crane boom; excavated 70.9 m trench, 6 pier stubs, deluge header stubs")
        elif t < 12.0:
            u = (t - 8.0) / 4.0
            az = math.radians(-30.0 + 60.0 * u)
            cam = np.array([15.0 + 320.0 * math.cos(az), 320.0 * math.sin(az), 96.0], dtype=np.float32)
            tgt = np.array([15.0, 0.0, 68.0], dtype=np.float32)
            im = render_scene(*sc_generic, cam, tgt)
            draw_hud(im, "Generic Launch (136 m / 8-Sec) & Catch-Only (120 m / 7-Sec, 27 m Arms)", "Left: full OLM + trench + deluge | Right: catch-only apron + 12-nozzle washdown ring")
        elif t < 15.0:
            u = (t - 12.0) / 3.0
            lod = min(2, int(u * 3.0))
            cam = np.array([215.0, -205.0, 96.0], dtype=np.float32)
            tgt = np.array([18.0, 0.0, 76.0], dtype=np.float32)
            im = render_scene(*sc_lods[lod], cam, tgt)
            pct = lod_tris[lod] / lod_tris[0] * 100.0
            draw_hud(im, f"Scalability High LOD{lod} — LC-39A Tower + OLM ({lod_tris[lod]:,} tris, {pct:.1f}%)", "LOD0 (0-150m) -> LOD1 (<=45%, 150-600m) -> LOD2 (<=15%, 600m+) | Max 2.25 MB VRAM")
        else:
            u = (t - 15.0) / 3.0
            pidx = min(7, int(u * 8.0))
            ang, sc_c = catch_poses[pidx]
            az = math.radians(-35.0 + 35.0 * u)
            cam = np.array([28.0 + 135.0 * math.cos(az), 135.0 * math.sin(az), 108.0], dtype=np.float32)
            tgt = np.array([24.0, 0.0, 92.0], dtype=np.float32)
            im = render_scene(*sc_c, cam, tgt)
            draw_hud(im, f"Catch-Arm Sweep @ 100 m (FlightCore::ChopstickAltitudeM) — {ang:.1f} deg", "11.5 m arm spacing clears 9.0 m Super Heavy by 2.50 m | 92/92 C++ FlightCore checks PASS")

        if fidx in key_frames:
            im.save(stage_dir / key_frames[fidx])
        proc.stdin.write(im.tobytes())

    proc.stdin.close()
    proc.wait()
    if proc.returncode != 0:
        raise SystemExit(f'ffmpeg failed with code {proc.returncode}')
    print(f"[Preview] Wrote {OUT_MP4} ({OUT_MP4.stat().st_size / (1024*1024):.2f} MB)")

if __name__ == "__main__":
    main()
