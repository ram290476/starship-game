"""Finish the rollout film: a soft glow round the lamps, the grade, captions and building names, and the cut to MP4.

    python3 tools/blender/rollout_finish.py FILM_DIR OUT.mp4
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import finish_stills  # noqa: E402
from flight16_finish import font  # noqa: E402

NIGHT = {"door", "yard", "wheels", "factory_night", "village_night", "highway_night", "booster_lift", "booster_mount"}


def fade(sec, total, start=0.3, take=0.5):
    """0-1: in after `start` seconds, out before the shot ends."""
    return max(0.0, min(1.0, (sec - start) / take, (total - 0.2 - sec) / take))


def glow(rgb, amount):
    x = rgb.astype(np.float32) / 255.0
    hot = np.clip(x - 0.78, 0, 1)
    k = rgb.shape[0] / 1080
    out = sum(cv2.GaussianBlur(hot, (0, 0), s * k) * w for s, w in ((5, 0.9), (18, 0.9), (55, 0.8)))
    return (np.clip(x + out * amount, 0, 1) * 255 + 0.5).astype(np.uint8)


def titles(img, tm, a):
    W, H = img.size
    k = H / 1080
    ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    v = int(255 * a)
    x, y = int(70 * k), H - int(84 * k)
    f = font(int(34 * k), True)
    d.text((x + 2 * k, y + 2 * k), tm["caption"], font=f, fill=(0, 0, 0, int(v * 0.6)), anchor="lm")
    d.text((x, y), tm["caption"], font=f, fill=(255, 255, 255, v), anchor="lm")
    f = font(int(24 * k), True)
    for name, u, w in tm["labels"]:
        px, py = u * W, w * H
        top = py - 46 * k
        d.line([(px, py), (px, top)], fill=(255, 255, 255, int(v * 0.8)), width=max(1, int(2 * k)))
        half = d.textlength(name, font=f) / 2 + 10 * k
        d.rectangle([px - half, top - 36 * k, px + half, top], fill=(0, 0, 0, int(v * 0.55)))
        d.text((px, top - 18 * k), name, font=f, fill=(255, 255, 255, v), anchor="mm")
    return Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB")


def frame(path, shot, tm, sec, total):
    im = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if im is None:
        raise SystemExit(f"unreadable frame {path}")
    night = shot in NIGHT
    rgb = glow(cv2.cvtColor(im, cv2.COLOR_BGR2RGB), 0.55 if night else 0.12)
    rgb = finish_stills.grade(rgb, 1.04 if night else 1.08, 1.12)
    return titles(Image.fromarray(rgb), tm, fade(sec, total))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("film", type=Path)
    ap.add_argument("out", type=Path)
    a = ap.parse_args()
    meta = json.loads((a.film / "shots.json").read_text())
    enc = None
    for shot in meta["order"]:
        tel = json.loads((a.film / shot / "telemetry.json").read_text())
        for i, tm in enumerate(tel):
            im = frame(a.film / shot / tm["file"], shot, tm, i / meta["fps"], len(tel) / meta["fps"])
            if enc is None:
                enc = subprocess.Popen(["ffmpeg", "-n", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s",
                                        f"{im.width}x{im.height}", "-r", str(meta["fps"]), "-i", "-", "-c:v", "libx264",
                                        "-pix_fmt", "yuv420p", "-crf", "16", "-preset", "slow", "-movflags", "+faststart",
                                        str(a.out)], stdin=subprocess.PIPE)
            enc.stdin.write(im.tobytes())
        print("finished", shot, len(tel), "frames", flush=True)
    enc.stdin.close()
    if enc.wait():
        raise SystemExit("ffmpeg failed")


if __name__ == "__main__":
    main()
