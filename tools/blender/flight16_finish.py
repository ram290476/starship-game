"""Finish the Flight 16 film: denoise each frame with its neighbours, grade it, draw the webcast-style overlay from
the frame's telemetry, and cut the shots into one H.264 MP4.

    python3 tools/blender/flight16_finish.py FILM_DIR OUT.mp4 [--no-denoise] [--strength 7]
    python3 tools/blender/flight16_finish.py --still IMAGE.png TELEMETRY.json OUT.jpg     # one still

The overlay follows the layout of SpaceX's Starship webcasts (Flight 16 broadcast) in our own drawing: Super Heavy
on the left and Starship on the right, each with its engine map (lit engines white) and speed and altitude dials;
in the middle the mission clock over a timeline with the flight's milestones. No logos.
"""
from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import finish_stills  # noqa: E402

MILESTONES = [(0, "LIFTOFF"), (62, "MAX Q"), (140, "STAGE SEP"), (168, "BOOSTBACK"), (386, "SUPER HEAVY LANDING"),
              (510, "SECO"), (1760, "PAYLOAD DEPLOY"), (77727, "DEORBIT BURN"), (79200, "ENTRY"),
              (81065, "LANDING FLIP"), (81082, "SHIP LANDING")]
FLIGHT = "STARSHIP FLIGHT 16"
# The AgX view pales strong colours. These shots get theirs back, so the fire, the plume and the afternoon sky at the
# pad come out as deep as in SpaceX's footage.
SATURATION = {"pad_drone": 1.25, "pad_wide": 1.35, "deluge_top": 1.25, "deluge": 1.5, "release": 1.4, "rise_below": 1.5, "clear_tower": 1.4, "landing_burn": 1.35, "catch": 1.35}


def font(size, bold=False):
    for name in (("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"),
                 "/usr/share/fonts/truetype/dejavu/" + ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"),
                 "/System/Library/Fonts/Supplemental/Arial" + (" Bold" if bold else "") + ".ttf",
                 "/Library/Fonts/Arial" + (" Bold" if bold else "") + ".ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def booster_layout():
    out = []
    for count, rad, phase in ((3, 0.95, 0.0), (10, 2.35, 0.15), (20, 3.85, 0.0)):
        for i in range(count):
            a = phase + 2 * math.pi * i / count
            out.append((rad * math.cos(a), rad * math.sin(a)))
    return out


def ship_layout():
    sl = [(1.15 * math.cos(2 * math.pi * i / 3), 1.15 * math.sin(2 * math.pi * i / 3), 0.55) for i in range(3)]
    vac = [(2.75 * math.cos(2 * math.pi * i / 3 + math.pi / 3), 2.75 * math.sin(2 * math.pi * i / 3 + math.pi / 3), 1.0)
           for i in range(3)]
    return sl + vac


def clock(t):
    sign = "T+" if t >= 0 else "T-"
    s = int(abs(t))
    return f"{sign} {s // 3600:02d}:{(s // 60) % 60:02d}:{s % 60:02d}"


def dial(d, cx, cy, r, value, vmax, label, unit, k):
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(0, 0, 0, 120), outline=(255, 255, 255, 70), width=max(1, int(2 * k)))
    frac = max(0.0, min(1.0, value / vmax))
    d.arc([cx - r + 4 * k, cy - r + 4 * k, cx + r - 4 * k, cy + r - 4 * k], 135, 135 + 270 * frac,
          fill=(255, 255, 255, 235), width=max(2, int(4 * k)))
    d.text((cx, cy - r * 0.42), label, font=font(int(13 * k), True), fill=(200, 200, 200, 230), anchor="mm")
    txt = f"{value:,.0f}" if vmax > 500 else f"{value:.1f}" if value < 100 else f"{value:.0f}"
    d.text((cx, cy + r * 0.05), txt, font=font(int(30 * k), True), fill=(255, 255, 255, 255), anchor="mm")
    d.text((cx, cy + r * 0.48), unit, font=font(int(12 * k)), fill=(200, 200, 200, 230), anchor="mm")


def engine_map(d, cx, cy, r, layout, lit, k, sizes=None):
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(0, 0, 0, 120), outline=(255, 255, 255, 70), width=max(1, int(2 * k)))
    scale = r * 0.8 / 4.0
    for i, e in enumerate(layout):
        x, y = cx + e[0] * scale, cy - e[1] * scale
        rr = (e[2] if len(e) > 2 else 0.42) * scale * 1.1
        on = i in lit
        d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=(255, 255, 255, 250) if on else (90, 90, 90, 200))


def overlay(img: Image.Image, tm: dict) -> Image.Image:
    W, H = img.size
    k = H / 1080.0
    ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    band = int(230 * k)
    for y in range(band):                                       # dark gradient band along the bottom
        a = int(200 * (y / band) ** 1.6)
        d.line([(0, H - band + y), (W, H - band + y)], fill=(0, 0, 0, a))
    t = tm["t"]
    cy = H - int(95 * k)
    r = int(62 * k)
    # Super Heavy (left) and Starship (right) clusters.
    x0 = int(110 * k)
    engine_map(d, x0, cy, r, booster_layout(), set(tm["booster_lit"]), k)
    dial(d, x0 + int(150 * k), cy, r, tm["booster_speed"], 30000, "SPEED", "KM/H", k)
    dial(d, x0 + int(300 * k), cy, r, tm["booster_alt"], 200, "ALTITUDE", "KM", k)
    d.text((x0 + int(150 * k), H - int(16 * k)), "SUPER HEAVY", font=font(int(14 * k), True),
           fill=(220, 220, 220, 230), anchor="mm")
    x1 = W - int(110 * k)
    engine_map(d, x1, cy, r, ship_layout(), set(tm["ship_lit"]), k)
    dial(d, x1 - int(300 * k), cy, r, tm["ship_speed"], 30000, "SPEED", "KM/H", k)
    dial(d, x1 - int(150 * k), cy, r, tm["ship_alt"], 300, "ALTITUDE", "KM", k)
    d.text((x1 - int(150 * k), H - int(16 * k)), "STARSHIP", font=font(int(14 * k), True),
           fill=(220, 220, 220, 230), anchor="mm")
    # Timeline: a gentle arc with milestones, the current time at the centre.
    cx, span, px = W // 2, 300.0, int(430 * k)
    pts = []
    for i in range(61):
        u = -1 + i / 30
        pts.append((cx + u * px, H - int(150 * k) + (u * u) * 26 * k))
    d.line(pts, fill=(255, 255, 255, 110), width=max(1, int(2 * k)))
    last_x = None
    for ms, name in MILESTONES:
        u = (ms - t) / span
        if abs(u) > 1:
            continue
        x, y = cx + u * px, H - int(150 * k) + (u * u) * 26 * k
        done = ms <= t
        d.ellipse([x - 6 * k, y - 6 * k, x + 6 * k, y + 6 * k], outline=(255, 255, 255, 230), width=max(1, int(2 * k)),
                  fill=(255, 255, 255, 230) if done else (0, 0, 0, 160))
        crowded = last_x is not None and x - last_x < 110 * k      # close milestones: put this label under the arc
        d.text((x, y + (18 if crowded else -18) * k), name, font=font(int(13 * k), True),
               fill=(255, 255, 255, 230 if done else 150), anchor="mm")
        last_x = None if crowded else x
    d.text((cx, H - int(92 * k)), clock(t), font=font(int(48 * k), True), fill=(255, 255, 255, 255), anchor="mm")
    d.text((cx, H - int(52 * k)), FLIGHT, font=font(int(15 * k), True), fill=(210, 210, 210, 230), anchor="mm")
    return Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB")


def finish(film: Path, out: Path, denoise: bool, strength: float, contrast: float, saturation: float):
    import cv2
    import numpy as np
    meta = json.loads((film / "shots.json").read_text())
    tmp = Path(tempfile.mkdtemp(prefix="f16_"))
    n = 0
    for shot in meta["order"]:
        tel = json.loads((film / shot / "telemetry.json").read_text())
        imgs = [cv2.imread(str(film / shot / f["file"]), cv2.IMREAD_COLOR) for f in tel]
        for i, f in enumerate(tel):
            im = imgs[i]
            if denoise:
                if 2 <= i < len(imgs) - 2:
                    im = cv2.fastNlMeansDenoisingColoredMulti(imgs, i, 5, None, strength, strength, 7, 21)
                else:
                    im = cv2.fastNlMeansDenoisingColored(im, None, strength, strength, 7, 21)
            rgb = finish_stills.grade(cv2.cvtColor(im, cv2.COLOR_BGR2RGB), contrast,
                                      SATURATION.get(shot, saturation))
            n += 1
            overlay(Image.fromarray(np.asarray(rgb)), f).save(tmp / f"{n:05d}.png")
        print("finished", shot, len(tel), "frames", flush=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(meta["fps"]), "-i", str(tmp / "%05d.png"),
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "16", "-preset", "slow",
                    "-movflags", "+faststart", str(out)], check=True)
    shutil.rmtree(tmp)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("paths", nargs="+", type=Path)
    ap.add_argument("--still", action="store_true")
    ap.add_argument("--no-denoise", action="store_true", help="for frames already denoised in Blender (--oidn)")
    ap.add_argument("--strength", type=float, default=7.0)
    ap.add_argument("--contrast", type=float, default=1.1)
    ap.add_argument("--saturation", type=float, default=1.15)
    a = ap.parse_args()
    if a.still:
        import cv2
        import numpy as np
        src, tel, dst = a.paths
        im = cv2.imread(str(src), cv2.IMREAD_COLOR)
        if not a.no_denoise:
            im = cv2.fastNlMeansDenoisingColored(im, None, a.strength, a.strength, 7, 21)
        rgb = finish_stills.grade(cv2.cvtColor(im, cv2.COLOR_BGR2RGB), a.contrast, a.saturation)
        overlay(Image.fromarray(np.asarray(rgb)), json.loads(tel.read_text())).save(dst, quality=92)
        return
    film, out = a.paths
    out.parent.mkdir(parents=True, exist_ok=True)
    finish(film, out, not a.no_denoise, a.strength, a.contrast, a.saturation)


if __name__ == "__main__":
    main()
