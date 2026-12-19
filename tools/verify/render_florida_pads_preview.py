#!/usr/bin/env python3
"""Render a 1280x720 30 fps H.264 preview clip for Issue #21 (Florida Starship pads:
KSC LC-39A, CCSFS SLC-37, and KSC LC-39B with HYPOTHETICAL banner) over the 4033x4033
NAIP orthoimagery and NOAA NGS CUSP Atlantic shoreline.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from pyproj import Transformer

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools" / "verify"))
from check_terrain_alignment import ll_to_px  # noqa: E402


def _prepare_canvas(
    sid: str,
    terrain_out: Path,
    cache: Path,
    markers: list[tuple[str, float, float, tuple[int, int, int]]],
) -> tuple[Image.Image, dict]:
    tdir = terrain_out / sid
    meta = json.loads((tdir / "landscape.json").read_text(encoding="utf-8"))
    img = Image.open(tdir / "color.jpg").convert("RGB")
    draw = ImageDraw.Draw(img)
    fwd = Transformer.from_crs(4326, 32617, always_xy=True)
    size = int(meta["size_px"])

    # NOAA NGS CUSP Atlantic shoreline (bright cyan)
    cusp = cache / f"{sid}_noaa_cusp_shoreline.geojson"
    if cusp.exists():
        gj = json.loads(cusp.read_text(encoding="utf-8"))
        for feat in gj.get("features", []):
            pts = []
            for lon, lat in feat.get("geometry", {}).get("coordinates", []):
                r, c, _, _ = ll_to_px(lat, lon, meta, fwd)
                if -50 <= r <= size + 50 and -50 <= c <= size + 50:
                    pts.append((c, r))
            if len(pts) >= 2:
                draw.line(pts, fill=(0, 235, 255), width=6)

    # Pad / tower markers
    for label, lat, lon, col_rgb in markers:
        r, c, _, _ = ll_to_px(lat, lon, meta, fwd)
        rad = 22
        draw.ellipse((c - rad, r - rad, c + rad, r + rad), outline=col_rgb, width=5)
        draw.rectangle((c + rad + 6, r - 14, c + rad + 6 + 7 * len(label) + 12, r + 14), fill=(10, 14, 22))
        draw.text((c + rad + 12, r - 7), label, fill=col_rgb)
    return img, meta


def _render_segment(
    proc_stdin,
    img: Image.Image,
    start_box: tuple[float, float, float, float],
    end_box: tuple[float, float, float, float],
    header: str,
    sub: str,
    banner: str | None,
    n_frames: int,
) -> None:
    w_out, h_out = 1280, 720
    for i in range(n_frames):
        t = i / max(1, n_frames - 1)
        # Smoothstep easing
        u = t * t * (3.0 - 2.0 * t)
        box = tuple(start_box[k] * (1.0 - u) + end_box[k] * u for k in range(4))
        frame = img.crop(box).resize((w_out, h_out), Image.Resampling.BILINEAR)
        d = ImageDraw.Draw(frame)
        # Top HUD bar
        d.rectangle((0, 0, w_out, 54), fill=(10, 14, 22))
        d.text((18, 10), header, fill=(245, 248, 255))
        d.text((18, 32), sub, fill=(160, 215, 255))
        if banner:
            d.rectangle((0, 56, w_out, 94), fill=(195, 34, 28))
            d.text((18, 69), banner, fill=(255, 255, 255))
        # Bottom attribution bar
        d.rectangle((0, h_out - 28, w_out, h_out), fill=(10, 14, 22))
        d.text((18, h_out - 20), "Data: USGS 3DEP 1m lidar | USGS/USDA NAIP Plus | NOAA NGS CUSP (cyan) | OpenStreetMap (ODbL) | Re-checked 2026-12-18", fill=(200, 210, 220))
        proc_stdin.write(frame.tobytes())


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--terrain-out", type=Path, default=Path("/Volumes/backuphome/starship/terrain-out"))
    ap.add_argument("--cache", type=Path, default=Path("/Volumes/backuphome/starship/terrain-cache"))
    ap.add_argument("--out", type=Path, default=Path("/Volumes/backuphome/starship/refs/video/previews/issue21_florida_pads_preview.mp4"))
    ap.add_argument("--ffmpeg", default="/opt/homebrew/bin/ffmpeg")
    args = ap.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)

    lc39a_img, lc39a_meta = _prepare_canvas("lc39a", args.terrain_out, args.cache, [
        ("LC-39A Starship Tower 1 (144.5m)", 28.6082446, -80.6011484, (255, 85, 85)),
        ("Starship Flame Trench (OSM)", 28.6082721, -80.6008052, (80, 255, 130)),
        ("Tank Farm (OSM)", 28.6085452, -80.6022609, (255, 200, 70)),
        ("Falcon Pad & 100m FSS", 28.6083606, -80.6040955, (110, 200, 255)),
        ("Starship Landing Zone (OSM)", 28.6058784, -80.6017215, (255, 120, 255)),
    ])
    slc37_img, slc37_meta = _prepare_canvas("slc37", args.terrain_out, args.cache, [
        ("SLC-37A Tower (144.5m, construction)", 28.5351387, -80.5679417, (255, 150, 50)),
        ("SLC-37A Flame Trench (OSM)", 28.5351283, -80.5676873, (80, 255, 130)),
        ("SLC-37B (ASSUMPTION)", 28.53550, -80.57509, (255, 100, 230)),
    ])
    lc39b_img, lc39b_meta = _prepare_canvas("lc39b", args.terrain_out, args.cache, [
        ("LC-39B NASA SLS Pad (NO Starship Tower)", 28.62722, -80.62083, (90, 255, 170)),
        ("Lightning Tower SW (183m)", 28.6261478, -80.6219099, (255, 225, 80)),
        ("Lightning Tower E (183m)", 28.6275614, -80.6195788, (255, 225, 80)),
        ("Lightning Tower NW (183m)", 28.6278189, -80.6223304, (255, 225, 80)),
        ("SSWS Water Tower (88m)", 28.6282482, -80.6198180, (120, 200, 255)),
    ])

    cmd = [
        args.ffmpeg, "-y",
        "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgb24",
        "-s", "1280x720", "-r", "30", "-i", "-",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-preset", "fast",
        "-movflags", "+faststart",
        str(args.out),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdin is not None

    # 16:9 crop boxes on 4033x4033 images (6 s = 180 frames each -> 18 s total)
    _render_segment(
        proc.stdin, lc39a_img,
        (200, 900, 3800, 2925),
        (1100, 1450, 2600, 2294),
        "KSC LC-39A — Starship Integration Tower 1 (144.5 m, Tower 2 Kit) & Falcon Pad",
        "4033x4033 EPSG:32617 | NAIP GCPs 2.20 m RMS | NOAA CUSP Atlantic Coast 0.96 m mean | Pad Deck 0.053 m",
        None,
        180,
    )
    _render_segment(
        proc.stdin, slc37_img,
        (200, 900, 3800, 2925),
        (1050, 1480, 2850, 2492),
        "CCSFS SLC-37 — SLC-37A Tower (144.5 m) & Flame Trench (OSM) | SLC-37B (Assumption)",
        "4033x4033 EPSG:32617 | NAIP GCPs 1.57 m RMS | NOAA CUSP Atlantic Coast 0.51 m mean | Pad Deck 0.017 m",
        "CONSTRUCTION STATE (re-checked Dec 18, 2026) — SLC-37A from OSM; SLC-37B placement is an explicit ASSUMPTION",
        180,
    )
    _render_segment(
        proc.stdin, lc39b_img,
        (200, 900, 3800, 2925),
        (1200, 1500, 2800, 2400),
        "KSC LC-39B — NASA SLS Pad (Hardstand, Flame Diverter, 3x 183 m Lightning Towers, 88 m SSWS)",
        "4033x4033 EPSG:32617 | NAIP GCPs 1.44 m RMS | NOAA CUSP Atlantic Coast 1.17 m mean | Pad Deck 0.022 m",
        "HYPOTHETICAL — NASA SLS Pad (Artemis); NO Starship tower; Starship landing here is a what-if scenario",
        180,
    )

    proc.stdin.close()
    _, err = proc.communicate()
    if proc.returncode != 0:
        print(err.decode("utf-8", errors="replace"), file=sys.stderr)
        return proc.returncode
    print(f"Wrote preview clip: {args.out} ({args.out.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

