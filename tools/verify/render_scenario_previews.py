#!/usr/bin/env python3
"""Previz films of the render scenarios, without Unreal (numpy + Pillow + ffmpeg).

Every frame is the real FlightCore flight (dump_scenario_trace.cpp, autopilot) seen through the same camera the
game uses for that shot (scenario_previz.camera_track mirrors AStarshipCinematicCamera). The look is schematic:
procedural sky and ground, a lattice tower with chopsticks, a stainless vehicle, additive plumes, deluge steam and
landing dust. It is for checking shots, timing and framing before the Unreal renders, not a substitute for them.

Usage:
  python3 tools/verify/render_scenario_previews.py [--out DIR] [--only id,id] [--width 960] [--fps 30]
            [--stills-dir docs/render-previews] [--jobs N]
Writes DIR/<scenario>.mp4 (all shots joined, H.264) and, with --stills-dir, one contact sheet JPEG per scenario.
"""
from __future__ import annotations

import argparse
import math
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scenario_previz as sp  # noqa: E402

DEFAULT_OUT = Path("/Volumes/backuphome/starship/refs/video/previews/render_scenarios")
SHORELINE_X = {"starbase": 864.0, "lc39a": 1500.0}  # metres east of the pad where the sea starts (approximate)

BODY_LOOK = {
    "earth": dict(zenith=(0.16, 0.36, 0.72), horizon=(0.80, 0.86, 0.92), ground=(0.62, 0.60, 0.48),
                  ground2=(0.40, 0.46, 0.30), fog=(0.82, 0.86, 0.90), fog_density=1 / 6000.0,
                  sun=(0.55, 0.42, -0.72), sun_col=(1.0, 0.95, 0.86)),
    "moon": dict(zenith=(0.0, 0.0, 0.0), horizon=(0.02, 0.02, 0.03), ground=(0.50, 0.50, 0.50),
                 ground2=(0.30, 0.30, 0.31), fog=(0.0, 0.0, 0.0), fog_density=0.0,
                 sun=(0.70, 0.30, -0.65), sun_col=(1.0, 1.0, 1.0)),
    "mars": dict(zenith=(0.48, 0.36, 0.28), horizon=(0.86, 0.66, 0.46), ground=(0.66, 0.40, 0.24),
                 ground2=(0.46, 0.28, 0.17), fog=(0.84, 0.64, 0.46), fog_density=1 / 3500.0,
                 sun=(0.60, 0.40, -0.70), sun_col=(1.0, 0.86, 0.72)),
}

_NOISE = np.random.default_rng(7).random((256, 256)).astype(np.float32)


def font(size: int, bold: bool = False):
    for p in ("/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else "/System/Library/Fonts/Supplemental/Arial.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def value_noise(x: np.ndarray, z: np.ndarray, scale: float) -> np.ndarray:
    u, v = x / scale, z / scale
    i0, j0 = np.floor(u).astype(np.int64), np.floor(v).astype(np.int64)
    fu, fv = u - i0, v - j0
    fu, fv = fu * fu * (3 - 2 * fu), fv * fv * (3 - 2 * fv)
    a = _NOISE[i0 & 255, j0 & 255]
    b = _NOISE[(i0 + 1) & 255, j0 & 255]
    c = _NOISE[i0 & 255, (j0 + 1) & 255]
    d = _NOISE[(i0 + 1) & 255, (j0 + 1) & 255]
    return (a * (1 - fu) + b * fu) * (1 - fv) + (c * (1 - fu) + d * fu) * fv


def background(cam: sp.CameraFrame, w: int, h: int, body: str, site: str) -> Image.Image:
    """Sky and ground by ray casting at half resolution."""
    hw, hh = w // 2, h // 2
    look = BODY_LOOK[body]
    f = cam.focal_px(hw)
    xs = (np.arange(hw, dtype=np.float32) + 0.5 - hw / 2) / f
    ys = (hh / 2 - np.arange(hh, dtype=np.float32) - 0.5) / f
    F, R, U = (np.array(v, dtype=np.float32) for v in (cam.forward, cam.right, cam.up))
    d = F[None, None, :] + R[None, None, :] * xs[None, :, None] + U[None, None, :] * ys[:, None, None]
    d /= np.linalg.norm(d, axis=2, keepdims=True)
    dy = d[..., 1]
    sun = np.array(sp.norm(look["sun"]), dtype=np.float32)

    # Sky: zenith-to-horizon gradient, sun glow, stars on the Moon.
    t = np.clip(dy, 0, 1) ** 0.45
    zen, hor = np.array(look["zenith"], np.float32), np.array(look["horizon"], np.float32)
    sky = hor[None, None, :] * (1 - t[..., None]) + zen[None, None, :] * t[..., None]
    cos_sun = np.clip((d * sun[None, None, :]).sum(axis=2), -1, 1)
    # Sun: 0.27 deg disc plus a soft halo where there is air.
    glow = (np.clip(cos_sun, 0, 1) ** 2000) * (0.6 if body != "moon" else 0.0) + (cos_sun > 0.99999) * 2.0
    sky += glow[..., None] * np.array(look["sun_col"], np.float32)[None, None, :]
    if body == "moon":
        # Fixed star field on the sky sphere.
        az = np.arctan2(d[..., 2], d[..., 0])
        el = np.arcsin(np.clip(dy, -1, 1))
        n = value_noise(az * 900.0, el * 900.0, 1.0)
        sky += ((n > 0.985) * (dy > 0))[..., None] * 0.8

    # Ground: plane y = 0 below the camera.
    cy = cam.pos[1]
    with np.errstate(divide="ignore", invalid="ignore"):
        tg = np.where(dy < -1e-4, -cy / dy, np.inf)
    gx = cam.pos[0] + d[..., 0] * np.where(np.isfinite(tg), tg, 0)
    gz = cam.pos[2] + d[..., 2] * np.where(np.isfinite(tg), tg, 0)
    n1 = value_noise(gx, gz, 37.0)
    n2 = value_noise(gx + 1000, gz - 500, 9.0)
    n3 = value_noise(gx - 300, gz + 900, 260.0)
    mix = np.clip(0.55 * n1 + 0.25 * n2 + 0.5 * n3 - 0.15, 0, 1)
    g1, g2 = np.array(look["ground"], np.float32), np.array(look["ground2"], np.float32)
    ground = g1[None, None, :] * (1 - mix[..., None]) + g2[None, None, :] * mix[..., None]
    if body in ("moon", "mars"):
        # Crater-ish dark rims.
        crater = np.clip((value_noise(gx, gz, 90.0) - 0.78) * 6, 0, 1)
        ground *= (1 - 0.35 * crater)[..., None]
        light = 0.55 + 0.45 * np.clip(n2 - 0.3, 0, 1)
        ground *= light[..., None]
    if body == "earth":
        # Pad apron (concrete) and the sea to the east.
        apron = (gx ** 2 + gz ** 2) < 70.0 ** 2
        ground[apron] = (0.70, 0.70, 0.68)
        shore = SHORELINE_X.get(site)
        if shore is not None:
            sea = gx > shore + 40 * (n3 - 0.5)
            spec = np.clip(cos_sun, 0, 1)
            sea_col = np.stack([0.10 + 0.0 * spec, 0.28 + 0.1 * spec, 0.38 + 0.1 * spec], axis=-1)
            sea_col += ((np.clip(-(d[..., 1]) * 0 + cos_sun, 0, 1) ** 40) * 0.6)[..., None]
            ground = np.where(sea[..., None], sea_col, ground)
    # Aerial perspective.
    fogd = look["fog_density"]
    if fogd > 0:
        fa = 1 - np.exp(-np.where(np.isfinite(tg), tg, 1e9) * fogd)
        ground = ground * (1 - fa[..., None]) + np.array(look["fog"], np.float32)[None, None, :] * fa[..., None]
    img = np.where((dy < -1e-4)[..., None], ground, sky)
    img = np.clip(img, 0, 1) ** (1 / 1.1)
    return Image.fromarray((img * 255).astype(np.uint8), "RGB").resize((w, h), Image.BILINEAR)


# ------------------------------------------------------------------------------------------- 3D drawing
def proj(cam, p, w, h):
    return cam.project(p, w, h)


def draw_segment(dr, cam, a, b, w, h, color, width_m, min_px=1):
    pa, pb = proj(cam, a, w, h), proj(cam, b, w, h)
    if not pa or not pb:
        return
    z = (pa[2] + pb[2]) / 2
    px = max(min_px, int(round(cam.focal_px(w) * width_m / z)))
    dr.line([(pa[0], pa[1]), (pb[0], pb[1])], fill=color, width=px)


def draw_tower(dr, cam, w, h, info: sp.PadInfo, rec: dict, flight_t: float):
    tx, tz = info.tower_offset_fc
    ht = info.tower_height_m or 145.0
    half = 10.0
    legs = [(tx - half, tz - half), (tx + half, tz - half), (tx + half, tz + half), (tx - half, tz + half)]
    steel = (58, 60, 64)
    for (x, z) in legs:
        draw_segment(dr, cam, (x, 0, z), (x, ht, z), w, h, steel, 1.6)
    for y in np.arange(0, ht + 0.1, 9.0):
        for i in range(4):
            (x0, z0), (x1, z1) = legs[i], legs[(i + 1) % 4]
            draw_segment(dr, cam, (x0, y, z0), (x1, y, z1), w, h, steel, 0.6)
            draw_segment(dr, cam, (x0, y, z0), (x1, min(ht, y + 9.0), z1), w, h, (70, 72, 76), 0.35)
    # Chopsticks: two arms toward the pad, closing for the catch.
    arm_y = 100.0
    if rec.get("catch"):
        arm_y = rec["target_base_alt"] + rec["height_m"] - 4.0
    to_pad = sp.norm((-tx, 0.0, -tz))
    side = sp.norm(sp.cross(to_pad, (0.0, 1.0, 0.0)))
    closure = float(rec.get("chopsticks", 0.0))
    spread = math.radians(16.0 + (3.5 - 16.0) * closure)
    length = math.hypot(tx, tz) + 12.0
    root = (tx + to_pad[0] * half, arm_y, tz + to_pad[2] * half)
    for s in (-1, 1):
        dx = to_pad[0] * math.cos(spread) + side[0] * s * math.sin(spread)
        dz = to_pad[2] * math.cos(spread) + side[2] * s * math.sin(spread)
        root_s = (root[0] + side[0] * s * 4.0, arm_y, root[2] + side[2] * s * 4.0)
        tip = (root_s[0] + dx * length, arm_y, root_s[2] + dz * length)
        draw_segment(dr, cam, root_s, tip, w, h, (80, 82, 86), 2.2)
        draw_segment(dr, cam, (root_s[0], arm_y + 2.5, root_s[2]), (tip[0], arm_y + 2.5, tip[2]), w, h, (66, 68, 72), 1.0)
    # Launch mount ring at the pad.
    for y in (0.0, 6.0, 12.0):
        pts = []
        for k in range(17):
            a = 2 * math.pi * k / 16
            pts.append(proj(cam, (6.5 * math.cos(a), y, 6.5 * math.sin(a)), w, h))
        if all(pts):
            dr.line([(p[0], p[1]) for p in pts], fill=(90, 92, 96), width=max(1, int(cam.focal_px(w) * 0.8 / pts[0][2])))


def vehicle_axes(rec):
    b, n = rec["base"], rec["nose"]
    ax = sp.norm(sp.sub(n, b))
    return tuple(b), tuple(n), ax


def draw_vehicle(img: Image.Image, cam, w, h, rec: dict, body: str):
    """Stainless cylinder as shaded strips, nose cone (ship) or grid fins (booster), heat shield on the ship."""
    dr = ImageDraw.Draw(img, "RGBA")
    base, nose, ax = vehicle_axes(rec)
    radius = rec["diameter_m"] / 2
    to_cam = sp.norm(sp.sub(cam.pos, base))
    side = sp.cross(ax, to_cam)
    if math.sqrt(sp.dot(side, side)) < 1e-6:
        side = cam.right
    side = sp.norm(side)
    ship = rec["vehicle"] == "ship"
    sun = sp.norm(BODY_LOOK[body]["sun"])
    sun_side = sp.dot(sun, side)
    height = rec["height_m"]
    cone = 14.0 if ship else 0.0
    body_top = tuple(base[i] + ax[i] * (height - cone) for i in range(3))
    strips = 14
    for k in range(strips):
        s0 = -1 + 2 * k / strips
        s1 = -1 + 2 * (k + 1) / strips
        sm = (s0 + s1) / 2
        normal_sun = sm * sun_side + math.sqrt(max(0.0, 1 - sm * sm)) * 0.35
        lum = 0.38 + 0.55 * max(0.0, normal_sun) + 0.18 * (1 - abs(sm)) ** 2
        col = (int(min(255, 185 * lum + 20)), int(min(255, 188 * lum + 20)), int(min(255, 194 * lum + 24)))
        if ship and sm > 0.15:  # black heat-shield tiles on one side
            col = (int(30 * lum + 12),) * 3
        quad = []
        for (anchor, s) in ((base, s0), (base, s1), (body_top, s1), (body_top, s0)):
            p = tuple(anchor[i] + side[i] * radius * s for i in range(3))
            pp = proj(cam, p, w, h)
            if not pp:
                return
            quad.append((pp[0], pp[1]))
        dr.polygon(quad, fill=col)
        if ship:
            tip_p = proj(cam, nose, w, h)
            if tip_p:
                dr.polygon([quad[3], quad[2], (tip_p[0], tip_p[1])], fill=col)
    # Ring lines (stack welds), fins or flaps.
    for frac in (0.12, 0.35, 0.6, 0.85):
        y = (height - cone) * frac
        c = tuple(base[i] + ax[i] * y for i in range(3))
        draw_segment(dr, cam, tuple(c[i] - side[i] * radius for i in range(3)), tuple(c[i] + side[i] * radius for i in range(3)),
                     w, h, (120, 122, 126, 140), 0.25)
    if ship:
        for y, span in ((height - cone - 2.0, 3.0), (4.0, 4.0)):
            c = tuple(base[i] + ax[i] * y for i in range(3))
            for s in (-1, 1):
                a = tuple(c[i] + side[i] * radius * s for i in range(3))
                b2 = tuple(a[i] + side[i] * span * s - ax[i] * 6.0 for i in range(3))
                draw_segment(dr, cam, a, b2, w, h, (24, 24, 26), 1.3)
    else:
        c = tuple(base[i] + ax[i] * (height - 3.0) for i in range(3))
        for s in (-1, 1):
            a = tuple(c[i] + side[i] * radius * s for i in range(3))
            b2 = tuple(a[i] + side[i] * 3.0 * s for i in range(3))
            draw_segment(dr, cam, a, b2, w, h, (70, 70, 74), 2.5)
        top = tuple(base[i] + ax[i] * height for i in range(3))
        draw_segment(dr, cam, tuple(top[i] - side[i] * radius for i in range(3)), tuple(top[i] + side[i] * radius for i in range(3)),
                     w, h, (60, 60, 64), 1.8)


def draw_effects(img: Image.Image, cam, w, h, rec: dict, body: str) -> Image.Image:
    """Plumes, deluge steam and dust on a quarter-resolution glow layer, added on top."""
    q = 4
    lw, lh = w // q, h // q
    glow = Image.new("RGB", (lw, lh), (0, 0, 0))
    soft = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
    dg, ds = ImageDraw.Draw(glow), ImageDraw.Draw(soft)
    base, nose, ax = vehicle_axes(rec)
    radius = rec["diameter_m"] / 2
    engines = int(rec["engines"])
    thr = float(rec["throttle"])
    alt = base[1]
    vac = body == "moon" or (body == "earth" and alt > 40000)
    if engines > 0 and thr > 0:
        length = (18 + 2.2 * engines) * (0.6 + 0.6 * thr) * (2.2 if vac else 1.0)
        width = radius * (1.0 if not vac else 2.6) * (0.7 + 0.02 * engines)
        tip = tuple(base[i] - ax[i] * length for i in range(3))
        pb, pt = proj(cam, base, lw, lh), proj(cam, tip, lw, lh)
        if pb and pt:
            fpx = cam.focal_px(lw)
            rb = max(1.0, fpx * width / pb[2])
            core = (255, 248, 225) if body != "moon" else (170, 190, 255)
            outer = (255, 150, 60) if body == "earth" else ((255, 170, 90) if body == "mars" else (90, 120, 255))
            for k in range(10):
                u = k / 9
                cx, cy = pb[0] + (pt[0] - pb[0]) * u, pb[1] + (pt[1] - pb[1]) * u
                rr = rb * (1.0 + 1.6 * u)
                fade = (1 - u) ** 1.4 * (0.45 if vac else 1.0)
                col = tuple(int(outer[j] * fade * 0.9) for j in range(3))
                dg.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=col)
            for k in range(6):
                u = k / 10
                cx, cy = pb[0] + (pt[0] - pb[0]) * u, pb[1] + (pt[1] - pb[1]) * u
                rr = rb * 0.55 * (1 - u)
                dg.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=core)
    # Deluge steam at liftoff, dust kicked up near the ground.
    steam = float(rec.get("deluge", 0.0))
    near_ground = engines > 0 and alt < 60.0 and body != "earth"
    if steam > 0.02 or (body == "earth" and engines > 0 and alt < 60.0):
        amount = max(steam, 0.0 if alt > 60 else (1 - alt / 60.0) * 0.5)
        rng = np.random.default_rng(11)
        for k in range(60):
            a = rng.uniform(0, 2 * math.pi)
            r = rng.uniform(10, 30 + 90 * amount)
            y = rng.uniform(4, 10 + 40 * amount)
            p = proj(cam, (r * math.cos(a), y, r * math.sin(a)), lw, lh)
            if p:
                rr = cam.focal_px(lw) * rng.uniform(8, 14 + 16 * amount) / p[2]
                shade = int(rng.uniform(205, 245))
                ds.ellipse([p[0] - rr, p[1] - rr, p[0] + rr, p[1] + rr], fill=(shade, shade, shade - 2, int(90 * amount)))
    if near_ground:
        dust = (1 - alt / 60.0)
        tint = (150, 110, 80) if body == "mars" else (150, 150, 152)
        rng = np.random.default_rng(5)
        for k in range(50):
            a = rng.uniform(0, 2 * math.pi)
            r = rng.uniform(5, 15 + 70 * dust)
            p = proj(cam, (base[0] + r * math.cos(a), rng.uniform(0.5, 2 + 8 * dust), base[2] + r * math.sin(a)), lw, lh)
            if p:
                rr = cam.focal_px(lw) * rng.uniform(4, 8 + 10 * dust) / p[2]
                ds.ellipse([p[0] - rr, p[1] - rr, p[0] + rr, p[1] + rr], fill=tint + (int(80 * dust),))
    glow = glow.filter(ImageFilter.GaussianBlur(2.2)).resize((w, h), Image.BILINEAR)
    soft = soft.filter(ImageFilter.GaussianBlur(4.0)).resize((w, h), Image.BILINEAR)
    out = Image.alpha_composite(img.convert("RGBA"), soft).convert("RGB")
    a = np.asarray(out, dtype=np.int32) + np.asarray(glow, dtype=np.int32)
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGB")


def clock(t: float) -> str:
    return f"T+{int(t) // 60:02d}:{int(t) % 60:02d}"


def draw_caption(img: Image.Image, sc: dict, shot: dict, rec: dict, cam, w: int, h: int):
    dr = ImageDraw.Draw(img, "RGBA")
    s = w / 960
    f1, f2 = font(int(16 * s), True), font(int(12 * s))
    dr.rectangle([0, h - int(54 * s), w, h], fill=(0, 0, 0, 120))
    dr.text((int(14 * s), h - int(48 * s)), f"{sc['title']}  |  {shot['id'].replace('_', ' ')} ({shot['shot']} camera)", font=f1, fill=(255, 255, 255))
    alt = rec["base"][1]
    spd = math.sqrt(sp.dot(rec["vel"], rec["vel"]))
    dr.text((int(14 * s), h - int(26 * s)),
            f"{clock(rec['t'])}   {rec['phase'].replace('_', ' ')}   alt {alt:,.0f} m   {spd:,.0f} m/s   engines {rec['engines']}"
            f"   {cam.focal_mm:.0f} mm", font=f2, fill=(220, 220, 220))
    tag = "PREVIZ from FlightCore (not an Unreal render)"
    tw = dr.textlength(tag, font=f2)
    dr.text((w - tw - int(12 * s), int(10 * s)), tag, font=f2, fill=(255, 255, 255, 170))
    if sc["status"] != "flown":
        st = sc["status"].upper()
        dr.text((int(12 * s), int(10 * s)), st, font=f1, fill=(255, 200, 90, 220))


def render_frame(args) -> str:
    sc, shot, rec, cam, w, h, path = args
    body = sp.body_of(sc)
    site = sc["options"]["Site"]
    img = background(cam, w, h, body, site)
    dr = ImageDraw.Draw(img, "RGBA")
    if body == "earth":
        info = sp.pad_info(sc)
        if info.has_tower:
            draw_tower(dr, cam, w, h, info, rec, rec["t"])
    draw_vehicle(img, cam, w, h, rec, body)
    img = draw_effects(img, cam, w, h, rec, body)
    draw_caption(img, sc, shot, rec, cam, w, h)
    img.save(path, "PNG", compress_level=1)
    return path


def encode(frames_dir: Path, fps: int, out: Path):
    subprocess.check_call(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i", str(frames_dir / "f%05d.png"),
                           "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
                           "-movflags", "+faststart", str(out)])


def contact_sheet(frames: list[Path], titles: list[str], out: Path, cols: int = 3):
    ims = [Image.open(p) for p in frames]
    tw = 480
    th = int(ims[0].height * tw / ims[0].width)
    rows = (len(ims) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tw, rows * th), (0, 0, 0))
    for i, im in enumerate(ims):
        sheet.paste(im.resize((tw, th), Image.LANCZOS), ((i % cols) * tw, (i // cols) * th))
    sheet.save(out, "JPEG", quality=82)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--only", default=None)
    ap.add_argument("--width", type=int, default=1280)
    ap.add_argument("--fps", type=int, default=None, help="default: the fps in RenderScenarios.json")
    ap.add_argument("--stills-dir", type=Path, default=None)
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 2)
    a = ap.parse_args(argv)
    spec = sp.load_spec()
    fps = a.fps or int(spec["fps"])
    w = a.width - a.width % 2
    h = (w * 9 // 16) - (w * 9 // 16) % 2
    want = set(a.only.split(",")) if a.only else None
    traces = sp.fly_all(spec)
    a.out.mkdir(parents=True, exist_ok=True)
    if a.stills_dir:
        a.stills_dir.mkdir(parents=True, exist_ok=True)
    for sc in spec["scenarios"]:
        if want and sc["id"] not in want:
            continue
        with tempfile.TemporaryDirectory(prefix=f"previz_{sc['id']}_") as td:
            td = Path(td)
            jobs, keys = [], []
            n = 0
            for shot in sc["shots"]:
                track = sp.camera_track(shot, traces[sc["id"]], fps)
                first = n
                for rec, cam in track:
                    jobs.append((sc, shot, rec, cam, w, h, str(td / f"f{n:05d}.png")))
                    n += 1
                last = n - 1
                keys += [first, first + (last - first) // 2, last]
            with ProcessPoolExecutor(max_workers=a.jobs) as ex:
                list(ex.map(render_frame, jobs, chunksize=8))
            film = a.out / f"{sc['id']}.mp4"
            encode(td, fps, film)
            if a.stills_dir:
                contact_sheet([td / f"f{k:05d}.png" for k in keys], [], a.stills_dir / f"{sc['id']}.jpg")
            print(f"= {film} ({n} frames)", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
