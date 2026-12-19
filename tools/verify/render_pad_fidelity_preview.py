#!/usr/bin/env python3
"""Issue #23 preview: 1280x720 30 fps H.264 MP4 showcasing all 6 launch pad styles,
fixed-camera 4-material separation (concrete, painted steel, weathered steel, scorch),
and locked-camera per-pad wear progression (0.00 -> 1.00).
Local preview only (never committed).
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools" / "kit"))
sys.path.insert(0, str(REPO / "tools" / "verify"))
import build_kit as bk  # noqa: E402
import glb as glb_mod  # noqa: E402
from check_pad_fidelity import load_glb_with_materials, material_area_m2, render_fixed_camera_with_ids  # noqa: E402

FFMPEG = "/opt/homebrew/bin/ffmpeg"
W, H, FPS = 1280, 720, 30
DIMS_PATH = REPO / "unreal/StarshipLanding/Content/Data/Kit/kit_dims.json"
KIT_DIR = REPO / "unreal/ExternalMedia/kit"
LOCAL_DIR = REPO / "docs/env-checks/local"


def _font(size: int, bold: bool = False):
    fname = "Arial Bold.ttf" if bold else "Arial.ttf"
    try:
        return ImageFont.truetype(f"/System/Library/Fonts/Supplemental/{fname}", size)
    except Exception:  # noqa: BLE001
        return ImageFont.load_default()


def draw_hud(img: Image.Image, title: str, subtitle: str, banner: str | None = None, wear_val: float | None = None) -> Image.Image:
    draw = ImageDraw.Draw(img, "RGBA")
    f_title = _font(26, bold=True)
    f_sub = _font(17)
    f_sm = _font(15)
    f_ban = _font(20, bold=True)

    # Top bar
    draw.rectangle([(0, 0), (W, 74)], fill=(12, 18, 28, 205))
    draw.text((22, 10), title, fill=(245, 248, 252, 255), font=f_title)
    draw.text((22, 44), subtitle, fill=(185, 208, 230, 255), font=f_sub)

    if banner:
        bw = min(W - 44, 680)
        draw.rectangle([(W - bw - 20, 14), (W - 20, 58)], fill=(185, 42, 32, 230), outline=(255, 210, 190, 255), width=2)
        draw.text((W - bw - 8, 23), banner, fill=(255, 255, 255, 255), font=f_ban)

    # Bottom material swatch legend
    draw.rectangle([(0, H - 54), (W, H)], fill=(12, 18, 28, 200))
    swatches = [
        ("Concrete", (176, 174, 168)),
        ("Painted Steel", (126, 145, 162)),
        ("Weathered Steel", (141, 111, 90)),
        ("Scorch", (73, 70, 70)),
        ("Deluge Steel", (165, 172, 178)),
        ("Runoff Pond", (72, 126, 154)),
        ("Earthen Berm", (144, 136, 116)),
    ]
    x = 20
    for label, col in swatches:
        draw.rectangle([(x, H - 38), (x + 20, H - 18)], fill=col + (255,), outline=(230, 235, 240, 255))
        draw.text((x + 26, H - 37), label, fill=(230, 236, 242, 255), font=f_sm)
        x += 176

    if wear_val is not None:
        bx0, by0, bx1, by1 = W - 340, 92, W - 24, 146
        draw.rectangle([(bx0, by0), (bx1, by1)], fill=(12, 18, 28, 210), outline=(220, 160, 80, 255), width=2)
        draw.text((bx0 + 12, by0 + 6), f"Per-pad wear = {wear_val:.2f}", fill=(255, 220, 150, 255), font=f_ban)
        bar_w = int((bx1 - bx0 - 24) * max(0.0, min(1.0, wear_val)))
        draw.rectangle([(bx0 + 12, by0 + 34), (bx1 - 12, by0 + 44)], fill=(50, 56, 66, 255))
        if bar_w > 0:
            draw.rectangle([(bx0 + 12, by0 + 34), (bx0 + 12 + bar_w, by0 + 44)], fill=(235, 120, 45, 255))

    return img


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=Path("/Volumes/backuphome/starship/refs/video/previews/issue23_pad_fidelity_preview.mp4"))
    args = ap.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)

    dims = json.loads(DIMS_PATH.read_text(encoding="utf-8"))
    styles = dims["pad_styles23"]["styles"]

    cmd = [
        FFMPEG, "-y", "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(FPS), "-i", "-",
        "-c:v", "libx264", "-preset", "medium", "-crf", "20",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(args.out),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdin is not None

    style_order = [
        ("starbase_pad_b", "OSM way/1352374225 (max err 0.005 m) | 8/8 features | wear=0.55", None, 118.0, 56.0),
        ("starbase_pad_a_upgrade", "OSM way/1549519359 (max err 0.004 m) | V3 upgrade | wear=0.35", None, 118.0, 56.0),
        ("florida_starship", "OSM way/1445875982 (max err 0.005 m) | LC-39A Starship | wear=0.20", None, 118.0, 56.0),
        ("slc37_construction", "OSM way/1533416750 (max err 0.006 m) | Construction state | wear=0.12", None, 118.0, 56.0),
        ("lc39b_sls", "OSM way/1074042259 (max err 0.005 m) | NASA SLS ML-1 | wear=0.65", "HYPOTHETICAL for Starship — NASA SLS Pad", 165.0, 78.0),
        ("fictional", "Schematic 64x72 m deck (no OSM polygon) | 8/8 features | wear=0.50", "Fictional — inspired by SpaceX's Louisiana concept", 118.0, 56.0),
    ]

    # Part 1: Showcase all 6 pad styles (2.0 s each = 60 frames each)
    for skey, sub, banner, dist, elev in style_order:
        spec = styles[skey]
        tris, mats, cols, rough, metal = load_glb_with_materials(KIT_DIR / f"{spec['kit_part']}.glb")
        n_frames = int(2.0 * FPS)
        for fi in range(n_frames):
            az = math.radians(-38.0 + 36.0 * (fi / max(n_frames - 1, 1)))
            cam_pos = np.array([dist * math.cos(az), dist * math.sin(az), elev])
            cam_target = np.array([0.0, 0.0, 5.0])
            rgb, _, _ = render_fixed_camera_with_ids(tris, mats, cols, rough, metal, cam_pos, cam_target, width=W, height=H, fov_deg=48.0)
            frame = draw_hud(Image.fromarray(rgb), f"Issue #23 Pad Style: {spec['display_name']}", sub, banner=banner)
            proc.stdin.write(frame.tobytes())

    # Part 2: Fixed-camera 4-material separation view (2.5 s = 75 frames)
    tris_sb, mats_sb, cols_sb, rough_sb, metal_sb = load_glb_with_materials(KIT_DIR / "SM_PadStyle_Starbase_PadB.glb")
    cam_fixed = np.array([46.0, -52.0, 34.0])
    tgt_fixed = np.array([0.0, 0.0, 4.0])
    rgb_mat, _, _ = render_fixed_camera_with_ids(tris_sb, mats_sb, cols_sb, rough_sb, metal_sb, cam_fixed, tgt_fixed, width=W, height=H, fov_deg=48.0)
    mat_frame = draw_hud(
        Image.fromarray(rgb_mat),
        "Fixed-Camera Material Separation (Starbase Pad B)",
        "Concrete (Y=174) | Painted Steel (Y=142) | Weathered Steel (Y=116) | Scorch (Y=71) — min dRGB = 57.7 / 255",
    )
    mat_bytes = mat_frame.tobytes()
    for _ in range(int(2.5 * FPS)):
        proc.stdin.write(mat_bytes)

    # Part 3: Locked fixed-camera wear progression (0.00 -> 0.25 -> 0.50 -> 0.75 -> 1.00, 0.9 s each)
    LOCAL_DIR.mkdir(parents=True, exist_ok=True)
    for w in (0.0, 0.25, 0.50, 0.75, 1.0):
        mb_w = bk.build_pad_style(dims, "starbase_pad_b", wear=w)
        _, s_area = material_area_m2(mb_w, "MI_KitHeatStain")
        _, w_area = material_area_m2(mb_w, "MI_KitSteel_Weathered")
        tmp_p = LOCAL_DIR / f"_tmp_prev_wear_{int(w * 100)}.glb"
        tmp_p.write_bytes(glb_mod.build_glb_bytes(mb_w.primitives(), node_name=f"wear_{w}"))
        wt, wm, wc, wr, wmet = load_glb_with_materials(tmp_p)
        tmp_p.unlink(missing_ok=True)
        wrgb, _, _ = render_fixed_camera_with_ids(wt, wm, wc, wr, wmet, cam_fixed, tgt_fixed, width=W, height=H, fov_deg=48.0)
        wframe = draw_hud(
            Image.fromarray(wrgb),
            f"Locked-Camera Wear Progression: wear = {w:.2f}",
            f"Scorch area: {s_area:.0f} m2 | Weathered steel area: {w_area:.0f} m2 (strictly monotonic 0.0 -> 1.0)",
            wear_val=w,
        )
        wbytes = wframe.tobytes()
        for _ in range(int(0.9 * FPS)):
            proc.stdin.write(wbytes)

    proc.stdin.close()
    _, stderr = proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed ({proc.returncode}): {stderr.decode('utf-8', errors='replace')}")
    print(f"Wrote {args.out} ({args.out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()