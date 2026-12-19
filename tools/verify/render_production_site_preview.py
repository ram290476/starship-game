#!/usr/bin/env python3
"""Issue #19 preview: orbiting aerial view of the Starbase production site kit over the starbase_production NAIP tile.

The kit GLB is authored in the game frame (spherical Pad A local metres) relative to the Gigabay centroid; every
vertex is converted to EPSG:32614 local metres so the buildings sit on their NAIP positions on the extension tile.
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
ORIGIN_LAT, ORIGIN_LON = 25.9960802, -97.154419
EARTH_R = 6371000.0
W, H, FPS = 1280, 720, 30


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path("/Volumes/backuphome/starship/refs/video/previews/issue19_production_site_preview.mp4"))
    ap.add_argument("--cache", type=Path, default=Path("/Volumes/backuphome/starship/terrain-cache"))
    ap.add_argument("--seconds", type=float, default=16.0)
    args = ap.parse_args()
    from pyproj import Transformer
    fwd = Transformer.from_crs(4326, 32614, always_xy=True)

    dims = json.loads((REPO / "unreal/StarshipLanding/Content/Data/Kit/kit_dims.json").read_text(encoding="utf-8"))
    x19 = dims["production_site_osm19"]
    anchor_game = np.array(dims["production_site_layout"]["anchor_local_m"], dtype=np.float64)
    ox, oy = fwd.transform(ORIGIN_LON, ORIGIN_LAT)

    def game_to_utm(xy: np.ndarray) -> np.ndarray:
        lat = ORIGIN_LAT + (-xy[..., 1]) / EARTH_R * 180 / math.pi
        lon = ORIGIN_LON + xy[..., 0] / (EARTH_R * math.cos(ORIGIN_LAT * math.pi / 180)) * 180 / math.pi
        ux, uy = fwd.transform(lon, lat)
        return np.stack([ux - ox, -(uy - oy)], axis=-1)

    kit = REPO / "unreal/ExternalMedia/kit"
    parts = []
    for name in ("SM_ProductionSite_Starbase.glb",):
        t, c = load_glb_triangles(kit / name)
        t = t.copy()
        t[..., :2] += anchor_game
        t[..., :2] = game_to_utm(t[..., :2])
        parts.append((t, c))
    tris = np.concatenate([p[0] for p in parts])
    cols = np.concatenate([p[1] for p in parts])

    meta = json.loads((REPO / "unreal/StarshipLanding/Content/Data/Terrain/starbase_production.json").read_text(encoding="utf-8"))
    bx0, by0, bx1, by1 = meta["bbox_utm"]
    res = float(meta["pixel_m"])
    naip = np.asarray(Image.open(args.cache / "starbase_production_naip_4033.jpg").convert("RGB"), dtype=np.float64)

    # Ground: NAIP textured grid (8 m cells) in UTM local metres, z = 0
    step = 8.0
    gx0, gx1, gy0, gy1 = -4100.0, -2700.0, 500.0, 2100.0
    xs = np.arange(gx0, gx1 + step, step)
    ys = np.arange(gy0, gy1 + step, step)
    gtris, gcols = [], []
    for i in range(len(xs) - 1):
        for j in range(len(ys) - 1):
            xa, xb, ya, yb = xs[i], xs[i + 1], ys[j], ys[j + 1]
            cx, cy = 0.5 * (xa + xb), 0.5 * (ya + yb)
            col = int(round((cx + ox - bx0) / res - 0.5))
            row = int(round((by1 - (oy - cy)) / res - 0.5))
            col = min(max(col, 0), naip.shape[1] - 1)
            row = min(max(row, 0), naip.shape[0] - 1)
            gcols.append(naip[row, col])
            gtris.append([[xa, ya, 0.0], [xb, ya, 0.0], [xb, yb, 0.0]])
            gcols.append(naip[row, col])
            gtris.append([[xa, ya, 0.0], [xb, yb, 0.0], [xa, yb, 0.0]])
    gtris = np.array(gtris)
    gcols = np.array(gcols)

    # Scene centre: midpoint of production buildings + Sanchez site
    pts = []
    for grp in ("buildings", "support_buildings"):
        for v in x19[grp].values():
            pts += v["polygon_utm_local_m"]
    pts += x19["sanchez_site"]["polygon_utm_local_m"]
    P = np.array(pts) + np.array(x19["anchor_utm_local_m"])
    centre = np.array([P[:, 0].mean(), P[:, 1].mean(), 20.0])

    try:
        font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 22)
        font_s = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 16)
    except Exception:
        font = font_s = ImageFont.load_default()

    n = int(args.seconds * FPS)
    sun = np.array([0.4, -0.5, 0.75])
    sun /= np.linalg.norm(sun)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.Popen([FFMPEG, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                             "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", str(args.out)],
                            stdin=subprocess.PIPE)
    uu, vv = np.meshgrid(np.arange(W), np.arange(H))
    for f in range(n):
        t = f / max(1, n - 1)
        az = math.radians(-120.0 + 300.0 * t)
        el = math.radians(32.0 + 18.0 * math.sin(math.pi * t))
        dist = 1250.0 - 250.0 * math.sin(math.pi * t)
        cam_pos = centre + np.array([dist * math.cos(el) * math.cos(az), dist * math.cos(el) * math.sin(az), dist * math.sin(el)])
        cam = CameraBasis(cam_pos, centre, 50.0, W, H)
        # sky
        sky = np.zeros((H, W, 3))
        for k in range(3):
            sky[..., k] = np.linspace([120, 170, 225][k], [200, 220, 240][k], H)[:, None]
        img = Image.fromarray(sky.astype(np.uint8))
        draw = ImageDraw.Draw(img)
        ground = cam.project_tris(gtris, gcols, np.array([0.0, 0.0, 1.0]))
        for _, poly, col in ground:
            draw.polygon(poly, fill=tuple(int(0.92 * c) for c in col))
        for _, poly, col in cam.project_tris(tris, cols, sun):
            draw.polygon(poly, fill=col)
        draw.rectangle([0, 0, W, 58], fill=(0, 0, 0))
        draw.text((12, 6), "Issue #19 - Starbase production site over NAIP Plus (starbase_production tile, EPSG:32614)", fill=(255, 255, 255), font=font)
        draw.text((12, 34), "Starfactory | Gigabay | Mega Bay 1 | Mega Bay 2 | Raptor Nest | Sanchez site rocket garden (S20, B12) | support buildings",
                  fill=(220, 220, 220), font=font_s)
        draw.rectangle([0, H - 24, W, H], fill=(0, 0, 0))
        draw.text((12, H - 21), "Imagery: USGS NAIP Plus / USDA NAIP (public domain). Footprints: (c) OpenStreetMap contributors, ODbL.",
                  fill=(220, 220, 220), font=font_s)
        proc.stdin.write(img.tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise SystemExit("ffmpeg failed")
    print(f"wrote {args.out} ({n} frames)")


if __name__ == "__main__":
    main()
