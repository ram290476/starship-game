#!/usr/bin/env python3
"""Previz stills of the site look (Content/Data/SiteLook.json) at every Earth launch site, without Unreal.

Three views per site, modelled on the frames of Ram's Louisiana reference:
  avenue  from the avenue at one end of the row, looking along the lit towers and stacks;
  aerial  high above the avenue, looking down its length (the transporter on the road);
  water   low from the seaward side, the whole lit row on the shore ("far" at inland sites).
Same drawing code and layout as the scenario previz (render_scenario_previews.py, site_look.py), so what is shown
is what ASpaceportLookActor places in the game, drawn schematically.

Usage: python3 tools/verify/render_site_look_preview.py [--out DIR] [--only site,site] [--width 1920] [--t 40]
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_scenario_previews as rp  # noqa: E402
import scenario_previz as sp  # noqa: E402
import site_look as sl  # noqa: E402

DEFAULT_OUT = Path("/Volumes/backuphome/starship/refs/video/previews/site_look")


def look_at(pos, target, focal_mm: float) -> sp.CameraFrame:
    fwd = sp.norm(sp.sub(target, pos))
    right = sp.norm(sp.cross(fwd, (0.0, 1.0, 0.0)))
    up = sp.cross(right, fwd)
    return sp.CameraFrame(pos, fwd, right, up, focal_mm)


def over_water(ctx: dict, xy) -> bool:
    shore = ctx["shore"]
    if not shore:
        return False
    axis, thr = shore
    return (xy[0] if axis == "x" else xy[1]) > thr


def views(ctx: dict) -> dict[str, sp.CameraFrame]:
    lay = ctx["layout"]
    ax, nrm = lay.axis, lay.normal
    a, b = lay.avenue_a, lay.avenue_b
    length = math.hypot(b[0] - a[0], b[1] - a[1])
    side = lay.avenue_width / 2 + 25.0
    back = max(80.0, 0.6 * length) if len(lay.pads) == 1 else 80.0
    eye = (a[0] - ax[0] * back + nrm[0] * side, a[1] - ax[1] * back + nrm[1] * side)
    mx = sum(p.pos[0] for p in lay.pads) / len(lay.pads)
    my = sum(p.pos[1] for p in lay.pads) / len(lay.pads)
    if len(lay.pads) == 1:
        far = (mx, my)
    else:
        far = (a[0] + ax[0] * min(length, 1800.0) - nrm[0] * 140.0, a[1] + ax[1] * min(length, 1800.0) - nrm[1] * 140.0)
    span = max(400.0, length)
    up_eye = (a[0] - ax[0] * 120 + nrm[0] * 40, a[1] - ax[1] * 120 + nrm[1] * 40)
    mid = (a[0] + ax[0] * length * 0.45, a[1] + ax[1] * length * 0.45)
    water_eye = (mx + nrm[0] * span * 0.75, my + nrm[1] * span * 0.75)
    return {
        "avenue": look_at(rp.to_fc(ctx, eye, 22.0), rp.to_fc(ctx, far, 70.0), 32.0),
        "aerial": look_at(rp.to_fc(ctx, up_eye, 230.0), rp.to_fc(ctx, mid, 0.0), 24.0),
        ("water" if over_water(ctx, water_eye) else "far"): look_at(rp.to_fc(ctx, water_eye, 4.0), rp.to_fc(ctx, (mx, my), 70.0), 20.0),
    }


def caption(img: Image.Image, site: dict, view: str, w: int, h: int):
    dr = ImageDraw.Draw(img, "RGBA")
    s = w / 960
    f1, f2 = rp.font(int(16 * s), True), rp.font(int(12 * s))
    dr.rectangle([0, h - int(54 * s), w, h], fill=(0, 0, 0, 120))
    dr.text((int(14 * s), h - int(48 * s)), f"{site['name']}  |  site look: spaceport dusk  |  {view} view", font=f1, fill=(255, 255, 255))
    dr.text((int(14 * s), h - int(26 * s)), "Art direction from Ram's Louisiana reference; layout and stacks are game assumptions.",
            font=f2, fill=(220, 220, 220))
    tag = "PREVIZ (not an Unreal render)"
    tw = dr.textlength(tag, font=f2)
    dr.text((w - tw - int(12 * s), int(10 * s)), tag, font=f2, fill=(255, 255, 255, 170))
    status = ("PLANNED" if site.get("planned") else "FICTIONAL" if site.get("fictional")
              else "HYPOTHETICAL" if site.get("hypothetical") else "")
    if status:
        dr.text((int(12 * s), int(10 * s)), status, font=f1, fill=(255, 200, 90, 220))


def render_site(site: dict, out: Path, w: int, h: int, t: float) -> list[Path]:
    sc = {"id": f"site_{site['id']}", "options": {"Site": site["id"], "Look": "dusk"}, "status": "planned"}
    ctx = rp.scene_context(sc)
    paths = []
    for name, cam in views(ctx).items():
        bw, bh = w * 2, h * 2  # stills: 2x supersampled
        img = rp.background(cam, bw, bh, "earth", ctx["pal"], ctx["shore"], ctx["origin"], rp.dress_masks(ctx))
        img = rp.draw_scene(img, cam, bw, bh, ctx, None, t)
        img = rp.film_finish(img, w, h, seed=hash((site["id"], name)) & 0xFFFF)
        caption(img, site, name, w, h)
        path = out / f"look_{site['id']}_{name}.jpg"
        img.save(path, "JPEG", quality=88)
        paths.append(path)
    return paths


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--only", default=None)
    ap.add_argument("--width", type=int, default=1920)
    ap.add_argument("--t", type=float, default=40.0, help="seconds into the look's loop (transporter, beacons)")
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    w = a.width - a.width % 2
    h = (w * 9 // 16) - (w * 9 // 16) % 2
    want = set(a.only.split(",")) if a.only else None
    for site in sl.load_sites()["sites"]:
        if want and site["id"] not in want:
            continue
        for p in render_site(site, a.out, w, h, a.t):
            print(f"= {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
