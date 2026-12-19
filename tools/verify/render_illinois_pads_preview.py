#!/usr/bin/env python3
"""Issue #22 preview: orbiting aerial view of the fictional Illinois 10-pad array (SM_Illinois_PadArray kit:
five pad pairs, per-pair tank farms, Starbase Tower 2 / Pad 2 kit towers, service causeways) over the real
4033x4033 central Illinois NAIP tile with 3DEP relief, with the banner
"Fictional - inspired by SpaceX's Louisiana concept".

Kit coordinates are schematic metres from the illinois site origin (x east, y south), which is the tile ref pixel.
Output: 1280x720 30 fps H.264 MP4 (local only, never committed).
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
sys.path.insert(0, str(REPO / "tools" / "verify"))
from render_aerial_preview import CameraBasis, load_glb_triangles  # noqa: E402

FFMPEG = "/opt/homebrew/bin/ffmpeg"
LABEL = "Fictional \u2014 inspired by SpaceX's Louisiana concept"
W, H, FPS = 1280, 720, 30


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path("/Volumes/backuphome/starship/refs/video/previews/issue22_illinois_pads_preview.mp4"))
    ap.add_argument("--terrain-out", type=Path, default=Path("/Volumes/backuphome/starship/terrain-out"))
    ap.add_argument("--seconds", type=float, default=18.0)
    args = ap.parse_args()

    tdir = args.terrain_out / "illinois"
    meta = json.loads((tdir / "landscape.json").read_text(encoding="utf-8"))
    size = int(meta["size_px"])
    mr, mc = meta["ref_pixel"]
    naip = np.asarray(Image.open(tdir / "color.jpg").convert("RGB"), dtype=np.float64)
    lo_m, hi_m = meta["mapped_range_m"]
    u16 = np.fromfile(tdir / "heightmap.r16", dtype="<u2").reshape((size, size))
    elev = lo_m + (u16.astype(np.float64) / 65535.0) * (hi_m - lo_m)
    ref_elev = float(meta["ref_elev_m"])

    def ground_z(x: float, y: float) -> float:
        c = int(min(max(round(x + mc), 0), size - 1))
        r = int(min(max(round(y + mr), 0), size - 1))
        return float(elev[r, c] - ref_elev)

    kit = REPO / "unreal/ExternalMedia/kit"
    tris, cols = load_glb_triangles(kit / "SM_Illinois_PadArray.glb")
    # Sit the array on the local ground: shift by the mean terrain height under the pads.
    dims = json.loads((REPO / "unreal/StarshipLanding/Content/Data/Kit/kit_dims.json").read_text(encoding="utf-8"))
    pads = dims["illinois_pads22"]["pads"]
    dz = float(np.mean([ground_z(p["position"]["x"], p["position"]["z"]) for p in pads]))
    tris = tris.copy()
    tris[..., 2] += dz

    step = 8.0
    xs = np.arange(-2000.0, 2000.0 + step, step)
    ys = np.arange(-2000.0, 2000.0 + step, step)
    gtris, gcols = [], []
    zg = {}

    def Z(x, y):
        key = (x, y)
        if key not in zg:
            zg[key] = ground_z(x, y)
        return zg[key]

    for i in range(len(xs) - 1):
        for j in range(len(ys) - 1):
            xa, xb, ya, yb = xs[i], xs[i + 1], ys[j], ys[j + 1]
            cx, cy = 0.5 * (xa + xb), 0.5 * (ya + yb)
            c = int(min(max(round(cx + mc), 0), size - 1))
            r = int(min(max(round(cy + mr), 0), size - 1))
            col = naip[r, c]
            gtris.append([[xa, ya, Z(xa, ya)], [xb, ya, Z(xb, ya)], [xb, yb, Z(xb, yb)]])
            gcols.append(col)
            gtris.append([[xa, ya, Z(xa, ya)], [xb, yb, Z(xb, yb)], [xa, yb, Z(xa, yb)]])
            gcols.append(col)
    gtris = np.array(gtris)
    gcols = np.array(gcols)

    px = [p["position"]["x"] for p in pads]
    pz = [p["position"]["z"] for p in pads]
    centre = np.array([0.5 * (min(px) + max(px)), 0.5 * (min(pz) + max(pz)) - 60.0, 25.0])

    try:
        font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 24)
        font_s = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 17)
        font_b = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 26)
    except Exception:  # noqa: BLE001
        font = font_s = font_b = ImageFont.load_default()

    n = int(args.seconds * FPS)
    sun = np.array([0.4, -0.5, 0.75])
    sun /= np.linalg.norm(sun)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.Popen([FFMPEG, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                             "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18",
                             "-movflags", "+faststart", str(args.out)], stdin=subprocess.PIPE)
    for f in range(n):
        t = f / max(1, n - 1)
        az = math.radians(-140.0 + 280.0 * t)
        el = math.radians(30.0 + 16.0 * math.sin(math.pi * t))
        dist = 1750.0 - 350.0 * math.sin(math.pi * t)
        cam_pos = centre + np.array([dist * math.cos(el) * math.cos(az), dist * math.cos(el) * math.sin(az), dist * math.sin(el)])
        cam = CameraBasis(cam_pos, centre, 50.0, W, H)
        sky = np.zeros((H, W, 3))
        for k in range(3):
            sky[..., k] = np.linspace([120, 170, 225][k], [200, 220, 240][k], H)[:, None]
        img = Image.fromarray(sky.astype(np.uint8))
        draw = ImageDraw.Draw(img)
        for _, poly, col in cam.project_tris(gtris, gcols, np.array([0.0, 0.0, 1.0])):
            draw.polygon(poly, fill=tuple(int(0.95 * c) for c in col))
        for _, poly, col in cam.project_tris(tris, cols, sun):
            draw.polygon(poly, fill=col)
        draw.rectangle([0, 0, W, 92], fill=(8, 10, 16))
        draw.text((14, 6), "Issue #22 - Illinois fictional 10-pad array (5 pairs, per-pair tank farms) over real central Illinois NAIP + 3DEP",
                  fill=(255, 255, 255), font=font)
        draw.rectangle([10, 40, 14 + int(draw.textlength(LABEL, font=font_b)) + 12, 82], fill=(150, 40, 30))
        draw.text((20, 46), LABEL, fill=(255, 255, 255), font=font_b)
        draw.text((700, 52), "Piatt/Champaign County, IL | 4033x4033 EPSG:32616 | Tower 2 / Pad 2 kit",
                  fill=(220, 225, 235), font=font_s)
        draw.rectangle([0, H - 26, W, H], fill=(8, 10, 16))
        draw.text((14, H - 22), "Terrain: USGS 3DEP & USDA/USGS NAIP (public domain). Layout is fictional and inspired by SpaceX's Louisiana concept; not affiliated with or endorsed by SpaceX.",
                  fill=(220, 220, 220), font=font_s)
        proc.stdin.write(img.tobytes())
        if f == n // 2:
            img.save(Path("/Users/ram/tmp-starship/issue22/preview_mid.png"))
    proc.stdin.close()
    if proc.wait() != 0:
        raise SystemExit("ffmpeg failed")
    print(f"wrote {args.out} ({n} frames, {args.out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
