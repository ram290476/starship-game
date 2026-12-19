#!/usr/bin/env python3
"""Issue #20 preview: orbit around the Starbase Gigabay over the starbase_production NAIP Plus tile.

Shows the Gigabay exterior shell on its OSM way/1413320503 footprint, the four large doors on the SE and NW
end facades, the Starfactory join on the shared NE wall, and the dated construction-status label.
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
    ap.add_argument("--out", type=Path, default=Path("/Volumes/backuphome/starship/refs/video/previews/issue20_gigabay_preview.mp4"))
    ap.add_argument("--cache", type=Path, default=Path("/Volumes/backuphome/starship/terrain-cache"))
    ap.add_argument("--seconds", type=float, default=20.0)
    args = ap.parse_args()
    from pyproj import Transformer
    fwd = Transformer.from_crs(4326, 32614, always_xy=True)

    dims = json.loads((REPO / "unreal/StarshipLanding/Content/Data/Kit/kit_dims.json").read_text(encoding="utf-8"))
    x19 = dims["production_site_osm19"]
    layout = dims["production_site_layout"]
    anchor_game = np.array(layout["anchor_local_m"], dtype=np.float64)
    anchor_utm = np.array(x19["anchor_utm_local_m"], dtype=np.float64)
    ox, oy = fwd.transform(ORIGIN_LON, ORIGIN_LAT)

    def game_to_utm(xy: np.ndarray) -> np.ndarray:
        lat = ORIGIN_LAT + (-xy[..., 1]) / EARTH_R * 180 / math.pi
        lon = ORIGIN_LON + xy[..., 0] / (EARTH_R * math.cos(ORIGIN_LAT * math.pi / 180)) * 180 / math.pi
        ux, uy = fwd.transform(lon, lat)
        return np.stack([ux - ox, -(uy - oy)], axis=-1)

    kit = REPO / "unreal/ExternalMedia/kit"
    t, c = load_glb_triangles(kit / "SM_ProductionSite_Starbase.glb")
    t = t.copy()
    t[..., :2] += anchor_game
    t[..., :2] = game_to_utm(t[..., :2])
    tris, cols = t, c

    meta = json.loads((REPO / "unreal/StarshipLanding/Content/Data/Terrain/starbase_production.json").read_text(encoding="utf-8"))
    bx0, by0, bx1, by1 = meta["bbox_utm"]
    res = float(meta["pixel_m"])
    naip = np.asarray(Image.open(args.cache / "starbase_production_naip_4033.jpg").convert("RGB"), dtype=np.float64)

    step = 8.0
    gx0, gx1, gy0, gy1 = -3900.0, -2700.0, 600.0, 1800.0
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

    centre = np.array([anchor_utm[0], anchor_utm[1], 50.0])

    try:
        font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 22)
        font_s = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 16)
    except Exception:
        font = font_s = ImageFont.load_default()

    status = layout.get("gigabay_status_label", {}).get("label", "")
    # phases: caption per quarter of the orbit, starting from the SE end (doors) and passing the NE join
    captions = [
        "Gigabay exterior shell on the exact OSM way/1413320503 footprint (17 vertices), 116 m (OSM height tag)",
        "SE end facade (TX 4 side): two large doors, one per transfer aisle, at the OSM door-node spans (~19 m wide)",
        "NE facade: Gigabay joined to Starfactory (relation/20322867) along the full 134 m shared wall",
        "NW end facade (ring yard side): two large back doors; no exterior cranes or staging modelled",
    ]
    n = int(args.seconds * FPS)
    sun = np.array([0.4, -0.5, 0.75])
    sun /= np.linalg.norm(sun)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.Popen([FFMPEG, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                             "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", str(args.out)],
                            stdin=subprocess.PIPE)
    # UTM azimuth: SE direction of site axis ~ heading. Start camera on the SE side.
    az0 = math.radians(35.0)
    for f in range(n):
        tt = f / max(1, n - 1)
        az = az0 - 2.0 * math.pi * tt
        el = math.radians(20.0 + 14.0 * math.sin(math.pi * tt))
        dist = 520.0 - 80.0 * math.sin(math.pi * tt)
        cam_pos = centre + np.array([dist * math.cos(el) * math.cos(az), dist * math.cos(el) * math.sin(az), dist * math.sin(el)])
        cam = CameraBasis(cam_pos, centre, 50.0, W, H)
        sky = np.zeros((H, W, 3))
        for k in range(3):
            sky[..., k] = np.linspace([120, 170, 225][k], [200, 220, 240][k], H)[:, None]
        img = Image.fromarray(sky.astype(np.uint8))
        draw = ImageDraw.Draw(img)
        for _, poly, col in cam.project_tris(gtris, gcols, np.array([0.0, 0.0, 1.0])):
            draw.polygon(poly, fill=tuple(int(0.92 * cc) for cc in col))
        for _, poly, col in cam.project_tris(tris, cols, sun):
            draw.polygon(poly, fill=col)
        draw.rectangle([0, 0, W, 80], fill=(0, 0, 0))
        draw.text((12, 6), "Issue #20 - Starbase Gigabay over NAIP Plus (starbase_production tile, EPSG:32614)", fill=(255, 255, 255), font=font)
        draw.text((12, 32), captions[min(3, int(tt * 4))], fill=(220, 220, 220), font=font_s)
        draw.text((12, 56), "Status: " + status, fill=(255, 220, 120), font=font_s)
        draw.rectangle([0, H - 24, W, H], fill=(0, 0, 0))
        draw.text((12, H - 21), "Imagery: USGS NAIP Plus / USDA NAIP (public domain; predates Gigabay). Footprints: (c) OpenStreetMap contributors, ODbL.",
                  fill=(220, 220, 220), font=font_s)
        proc.stdin.write(img.tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise SystemExit("ffmpeg failed")
    print(f"wrote {args.out} ({n} frames)")


if __name__ == "__main__":
    main()
