#!/usr/bin/env python3
"""Previz films of the render scenarios, without Unreal (numpy + Pillow + ffmpeg).

Every frame is the real FlightCore flight (dump_scenario_trace.cpp, autopilot) seen through the same camera the
game uses for that shot (scenario_previz.camera_track mirrors AStarshipCinematicCamera). The look is schematic:
procedural sky and ground, a lattice tower with chopsticks, a stainless vehicle, additive plumes, deluge steam and
landing dust. Earth sites get the site look from SiteLook.json (site_look.py, the same layout ASpaceportLookActor
builds): dusk sky, wet ground, a lit tower and a full stack at every pad, the avenue with its lights, service
vehicles and the transporter. It is for checking shots, timing and framing before the Unreal renders, not a substitute for them.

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
import site_look as sl  # noqa: E402

DEFAULT_OUT = Path("/Volumes/backuphome/starship/refs/video/previews/render_scenarios")
# Where open water starts, in site-origin Unreal metres (x east, y south): (axis, threshold). Approximate.
SHORELINES = {"starbase": ("x", 500.0), "lc39a": ("x", 1500.0), "louisiana": ("y", 520.0)}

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



def _sun_from_look(look: dict) -> tuple[float, float, float]:
    """Direction toward the sun in FlightCore axes, from the look's Unreal rotator (pitch = -elevation, yaw = azimuth)."""
    el, az = math.radians(look["sun"]["elevationDeg"]), math.radians(look["sun"]["azimuthDeg"])
    fwd_ue = (math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), -math.sin(el))
    to_sun_ue = (-fwd_ue[0], -fwd_ue[1], -fwd_ue[2])
    return (to_sun_ue[0], to_sun_ue[2], to_sun_ue[1])


def palette_for(body: str, look: dict | None) -> dict:
    """Body palette; on Earth with a site look, the look's dusk sky, sun and wet ground."""
    pal = dict(BODY_LOOK[body])
    pal["dusk"] = False
    if body == "earth" and look:
        sky = look["sky"]
        pal.update(zenith=tuple(sky["zenith"]), horizon=tuple(sky["horizon"]), fog=tuple(sky["fogInscattering"]),
                   fog_density=1 / 4500.0, sun=_sun_from_look(look), sun_col=tuple(look["sun"]["color"]),
                   ground=(0.22, 0.24, 0.22), ground2=(0.16, 0.18, 0.15), dusk=True,
                   wet=tuple(look["ground"]["color"]), wet_rough=float(look["ground"]["roughness"]))
        # A blue zenith means daylight (launch_golden): white sunlit clouds instead of dark dusk banks.
        pal["golden"] = sky["zenith"][2] > 0.4
    return pal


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


def sky_color(d: np.ndarray, pal: dict, body: str) -> np.ndarray:
    """Sky radiance for unit directions d[..., 3] (FlightCore axes)."""
    dy = d[..., 1]
    sun = np.array(sp.norm(pal["sun"]), dtype=np.float32)
    t = np.clip(dy, 0, 1) ** (0.3 if pal.get("dusk") else 0.45)
    zen, hor = np.array(pal["zenith"], np.float32), np.array(pal["horizon"], np.float32)
    sky = hor[None, None, :] * (1 - t[..., None]) + zen[None, None, :] * t[..., None]
    cos_sun = np.clip((d * sun[None, None, :]).sum(axis=2), -1, 1)
    sun_col = np.array(pal["sun_col"], np.float32)[None, None, :]
    if pal.get("dusk"):
        # Warm band around the sun's side of the horizon, and lit cloud banks with rays through them.
        side = np.clip(cos_sun, 0, 1)
        sky += (side ** 6 * np.exp(-np.clip(dy, 0, 1) * 6.0) * 0.55)[..., None] * sun_col
        # Cloud deck at 2.5 km: noise on the ray's hit point, so the clouds have perspective.
        with np.errstate(divide="ignore", invalid="ignore"):
            tc = np.where(dy > 0.015, 2500.0 / dy, 0.0)
        cx_, cz_ = d[..., 0] * tc, d[..., 2] * tc
        n = value_noise(cx_, cz_, 1800.0) * 0.55 + value_noise(cx_ + 7000, cz_ - 3000, 600.0) * 0.30 \
            + value_noise(cx_ - 2000, cz_ + 9000, 180.0) * 0.15
        cloud = np.clip((n - 0.42) * 3.2, 0, 1) * (dy > 0.015) * np.clip(dy * 12.0, 0, 1)
        lit = 0.15 + 0.85 * side ** 4
        shade_c, lit_c = ((0.55, 0.60, 0.70), (1.0, 0.86, 0.66)) if pal.get("golden") else ((0.13, 0.13, 0.17), (1.0, 0.55, 0.30))
        cloud_col = (np.array(shade_c, np.float32)[None, None, :] * (1 - lit[..., None])
                     + np.array(lit_c, np.float32)[None, None, :] * lit[..., None] * 0.85)
        sky = sky * (1 - cloud[..., None] * 0.8) + cloud_col * cloud[..., None] * 0.8
        az = np.arctan2(d[..., 2], d[..., 0])
        rays = (np.clip(np.sin(az * 38.0) * 0.5 + 0.5, 0, 1) ** 6) * side ** 10 * (dy > 0) * np.clip(0.6 - dy, 0, 1) * 0.25
        sky += rays[..., None] * sun_col * (0.0 if pal.get("golden") else 1.0)
    glow = (np.clip(cos_sun, 0, 1) ** 2000) * (0.6 if body != "moon" else 0.0) + (cos_sun > 0.99999) * 2.0
    sky += glow[..., None] * sun_col
    if body == "moon":
        az = np.arctan2(d[..., 2], d[..., 0])
        el = np.arcsin(np.clip(dy, -1, 1))
        n = value_noise(az * 900.0, el * 900.0, 1.0)
        sky += ((n > 0.985) * (dy > 0))[..., None] * 0.8
    return sky


def background(cam: sp.CameraFrame, w: int, h: int, body: str, pal: dict, shore=None, origin_off=(0.0, 0.0),
               dress: dict | None = None) -> Image.Image:
    """Sky and ground by ray casting at half resolution. origin_off: the pad's position in site-origin metres (x, y south)."""
    hw, hh = w // 2, h // 2
    f = cam.focal_px(hw)
    xs = (np.arange(hw, dtype=np.float32) + 0.5 - hw / 2) / f
    ys = (hh / 2 - np.arange(hh, dtype=np.float32) - 0.5) / f
    F, R, U = (np.array(v, dtype=np.float32) for v in (cam.forward, cam.right, cam.up))
    d = F[None, None, :] + R[None, None, :] * xs[None, :, None] + U[None, None, :] * ys[:, None, None]
    d /= np.linalg.norm(d, axis=2, keepdims=True)
    dy = d[..., 1]
    sun = np.array(sp.norm(pal["sun"]), dtype=np.float32)
    sky = sky_color(d, pal, body)
    cos_sun = np.clip((d * sun[None, None, :]).sum(axis=2), -1, 1)

    cy = cam.pos[1]
    with np.errstate(divide="ignore", invalid="ignore"):
        tg = np.where(dy < -1e-4, -cy / dy, np.inf)
    tgf = np.where(np.isfinite(tg), tg, 0)
    gx = cam.pos[0] + d[..., 0] * tgf
    gz = cam.pos[2] + d[..., 2] * tgf
    n1 = value_noise(gx, gz, 37.0)
    n2 = value_noise(gx + 1000, gz - 500, 9.0)
    n3 = value_noise(gx - 300, gz + 900, 260.0)
    mix = np.clip(0.55 * n1 + 0.25 * n2 + 0.5 * n3 - 0.15, 0, 1)
    g1, g2 = np.array(pal["ground"], np.float32), np.array(pal["ground2"], np.float32)
    ground = g1[None, None, :] * (1 - mix[..., None]) + g2[None, None, :] * mix[..., None]
    if body in ("moon", "mars"):
        crater = np.clip((value_noise(gx, gz, 90.0) - 0.78) * 6, 0, 1)
        ground *= (1 - 0.35 * crater)[..., None]
        ground *= (0.55 + 0.45 * np.clip(n2 - 0.3, 0, 1))[..., None]
    water = np.zeros_like(dy, dtype=bool)
    if body == "earth":
        apron = (gx ** 2 + gz ** 2) < 70.0 ** 2
        if dress:
            for (px, pz) in dress["pads"]:
                apron |= ((gx - px) ** 2 + (gz - pz) ** 2) < dress["apron_r"] ** 2
        ground[apron] = (0.70, 0.70, 0.68) if not pal.get("dusk") else pal["wet"]
        if dress and dress.get("avenue"):
            (ax0, az0), (ax1, az1), width = dress["avenue"]
            vx, vz = ax1 - ax0, az1 - az0
            L2 = vx * vx + vz * vz or 1.0
            u = np.clip(((gx - ax0) * vx + (gz - az0) * vz) / L2, 0, 1)
            dist = np.hypot(gx - ax0 - u * vx, gz - az0 - u * vz)
            road = dist < width / 2
            ground[road] = (0.13, 0.135, 0.15)
        if shore is not None:
            ax, thr = shore
            coord = (gx + origin_off[0]) if ax == "x" else (gz + origin_off[1])
            water = coord > thr + 40 * (n3 - 0.5)
        if pal.get("dusk"):
            # Darker, damp ground everywhere; water and wet concrete mirror the sky (Schlick Fresnel).
            ground *= 0.55
            refl_dir = d.copy()
            refl_dir[..., 1] = -refl_dir[..., 1]
            refl = sky_color(refl_dir, pal, body)
            fres = 0.04 + 0.96 * (1 - np.clip(-dy, 0, 1)) ** 5
            wetness = np.where(water, 0.9, 0.25 + 0.3 * n2)
            water_col = np.array((0.05, 0.07, 0.09), np.float32)[None, None, :]
            base = np.where(water[..., None], water_col, ground)
            ground = base * (1 - fres[..., None] * wetness[..., None]) + refl * (fres * wetness)[..., None]
        else:
            spec = np.clip(cos_sun, 0, 1)
            sea_col = np.stack([0.10 + 0.0 * spec, 0.28 + 0.1 * spec, 0.38 + 0.1 * spec], axis=-1)
            sea_col += ((np.clip(cos_sun, 0, 1) ** 40) * 0.6)[..., None]
            ground = np.where(water[..., None], sea_col, ground)
    fogd = pal["fog_density"]
    if fogd > 0:
        fa = 1 - np.exp(-np.where(np.isfinite(tg), tg, 1e9) * fogd)
        ground = ground * (1 - fa[..., None]) + np.array(pal["fog"], np.float32)[None, None, :] * fa[..., None]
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


def draw_tower(dr, cam, w, h, tower_xz, pad_xz, ht: float, closure: float, arm_y: float, dusk: bool = False):
    """Lattice tower at tower_xz with chopsticks toward the pad at pad_xz (FlightCore x, z), and the pad's mount ring."""
    tx, tz = tower_xz
    px, pz = pad_xz
    half = 6.0  # 12 m wide (kit_dims tower_width_m)
    legs = [(tx - half, tz - half), (tx + half, tz - half), (tx + half, tz + half), (tx - half, tz + half)]
    steel = (58, 60, 64) if not dusk else (34, 34, 38)
    brace = (70, 72, 76) if not dusk else (44, 43, 46)
    for (x, z) in legs:
        draw_segment(dr, cam, (x, 0, z), (x, ht, z), w, h, steel, 1.6)
    for y in np.arange(0, ht + 0.1, 9.0):
        for i in range(4):
            (x0, z0), (x1, z1) = legs[i], legs[(i + 1) % 4]
            draw_segment(dr, cam, (x0, y, z0), (x1, y, z1), w, h, steel, 0.6)
            draw_segment(dr, cam, (x0, y, z0), (x1, min(ht, y + 9.0), z1), w, h, brace, 0.35)
    to_pad = sp.norm((px - tx, 0.0, pz - tz))
    side = sp.norm(sp.cross(to_pad, (0.0, 1.0, 0.0)))
    spread = math.radians(16.0 + (3.5 - 16.0) * closure)
    length = min(40.0, math.hypot(px - tx, pz - tz) + 12.0)  # chopsticks reach about 30-40 m
    root = (tx + to_pad[0] * half, arm_y, tz + to_pad[2] * half)
    for s in (-1, 1):
        dx = to_pad[0] * math.cos(spread) + side[0] * s * math.sin(spread)
        dz = to_pad[2] * math.cos(spread) + side[2] * s * math.sin(spread)
        root_s = (root[0] + side[0] * s * 4.0, arm_y, root[2] + side[2] * s * 4.0)
        tip = (root_s[0] + dx * length, arm_y, root_s[2] + dz * length)
        draw_segment(dr, cam, root_s, tip, w, h, (80, 82, 86) if not dusk else (46, 46, 50), 2.2)
        draw_segment(dr, cam, (root_s[0], arm_y + 2.5, root_s[2]), (tip[0], arm_y + 2.5, tip[2]), w, h, brace, 1.0)
    for y in (0.0, 6.0, 12.0):
        pts = []
        for k in range(17):
            a = 2 * math.pi * k / 16
            pts.append(proj(cam, (px + 6.5 * math.cos(a), y, pz + 6.5 * math.sin(a)), w, h))
        if all(pts):
            dr.line([(p[0], p[1]) for p in pts], fill=(90, 92, 96) if not dusk else (60, 60, 64),
                    width=max(1, int(cam.focal_px(w) * 0.8 / pts[0][2])))


def draw_box(dr, cam, w, h, c, hx: float, hy: float, hz: float, dusk: bool = False):
    """A building (Gigabay) as a shaded box centred at c with half sizes hx, hy, hz (FlightCore axes)."""
    x, y, z = c
    faces = [((1, 0, 0), [(x + hx, y - hy, z - hz), (x + hx, y - hy, z + hz), (x + hx, y + hy, z + hz), (x + hx, y + hy, z - hz)]),
             ((-1, 0, 0), [(x - hx, y - hy, z - hz), (x - hx, y - hy, z + hz), (x - hx, y + hy, z + hz), (x - hx, y + hy, z - hz)]),
             ((0, 0, 1), [(x - hx, y - hy, z + hz), (x + hx, y - hy, z + hz), (x + hx, y + hy, z + hz), (x - hx, y + hy, z + hz)]),
             ((0, 0, -1), [(x - hx, y - hy, z - hz), (x + hx, y - hy, z - hz), (x + hx, y + hy, z - hz), (x - hx, y + hy, z - hz)]),
             ((0, 1, 0), [(x - hx, y + hy, z - hz), (x + hx, y + hy, z - hz), (x + hx, y + hy, z + hz), (x - hx, y + hy, z + hz)])]
    base = 44 if dusk else 120
    for n, quad in faces:
        if sp.dot(n, sp.sub(cam.pos, quad[0])) <= 0:
            continue
        pts = [cam.project(q, w, h) for q in quad]
        if not all(pts):
            continue
        shade = base + (10 if n[1] else 0) + int(6 * n[0])
        dr.polygon([(p[0], p[1]) for p in pts], fill=(shade, shade, shade + 4))


def vehicle_axes(rec):
    b, n = rec["base"], rec["nose"]
    ax = sp.norm(sp.sub(n, b))
    return tuple(b), tuple(n), ax


def draw_vehicle(img: Image.Image, cam, w, h, rec: dict, body: str, pal: dict | None = None):
    """Stainless cylinder as shaded strips, nose cone (ship) or grid fins (booster), heat shield on the ship."""
    pal = pal or palette_for(body, None)
    dr = ImageDraw.Draw(img, "RGBA")
    base, nose, ax = vehicle_axes(rec)
    radius = rec["diameter_m"] / 2
    to_cam = sp.norm(sp.sub(cam.pos, base))
    side = sp.cross(ax, to_cam)
    if math.sqrt(sp.dot(side, side)) < 1e-6:
        side = cam.right
    side = sp.norm(side)
    ship = rec["vehicle"] == "ship"
    sun = sp.norm(pal["sun"])
    sun_side = sp.dot(sun, side)
    # At dusk the steel catches the low warm sun on one edge and the amber pad lights; the rest is in shadow.
    tint = pal["sun_col"] if pal.get("dusk") else (1.0, 1.0, 1.0)
    dim = 0.62 if pal.get("dusk") else 1.0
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
        col = (int(min(255, (185 * lum + 20) * dim * (0.55 + 0.45 * tint[0]))),
               int(min(255, (188 * lum + 20) * dim * (0.55 + 0.45 * tint[1]))),
               int(min(255, (194 * lum + 24) * dim * (0.55 + 0.45 * tint[2]))))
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
            rb = min(lw * 0.08, max(1.0, fpx * width / max(pb[2], 1.0)))  # a plume right by the lens stays in frame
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
        # Steam rolls out across the pad and climbs (Ram's launch reference): many overlapping puffs, larger and
        # higher the further out they are, lit warmer on top.
        for k in range(150):
            a = rng.uniform(0, 2 * math.pi)
            r = rng.uniform(10, 30 + 140 * amount)
            y = rng.uniform(3, 8 + (25 + r * 0.35) * amount)
            p = proj(cam, (r * math.cos(a), y, r * math.sin(a)), lw, lh)
            if p and p[2] > 25.0:  # puffs right by the lens would fill the frame with one flat disc
                rr = min(lw * 0.12, cam.focal_px(lw) * rng.uniform(8, 16 + 26 * amount) / p[2])
                shade = int(rng.uniform(200, 248))
                warm = int(min(12, y / 6))
                ds.ellipse([p[0] - rr, p[1] - rr, p[0] + rr, p[1] + rr],
                           fill=(min(255, shade + warm), shade, max(0, shade - 4 - warm), int(110 * amount)))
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


_SCENES: dict[str, dict] = {}


def scene_context(sc: dict) -> dict:
    """Palette, site dressing (SiteLook layout) and coordinates for a scenario; cached per process."""
    if sc["id"] in _SCENES:
        return _SCENES[sc["id"]]
    body = sp.body_of(sc)
    look_name = sc["options"].get("Look", "dusk")
    look = sl.load_look(look_name) if body == "earth" and look_name != "day" else None
    ctx = {"body": body, "look": look, "pal": palette_for(body, look), "shore": None, "origin": (0.0, 0.0),
           "layout": None, "pads": [], "flown": None}
    if body == "earth":
        site = next(x for x in sl.load_sites()["sites"] if x["id"] == sc["options"]["Site"])
        pads = sl.site_pads(site)
        flown = next((p for p in pads if p.id == sc["options"].get("Pad")), None)
        ctx.update(shore=SHORELINES.get(site["id"]), origin=flown.pos if flown else (0.0, 0.0), pads=pads, flown=flown)
        bays = []
        for bay in site.get("gigabays", []) or []:
            bp = sl._local(site.get("origin"), bay.get("position")) if bay.get("onTile") else None
            if bp:
                bays.append((bp, float(bay.get("heightM", 100.0))))
        ctx["gigabays"] = bays
        if look:
            ctx["layout"] = sl.build_layout(site, look, flown.id if flown else None)
    _SCENES[sc["id"]] = ctx
    return ctx


def to_fc(ctx: dict, xy, hgt: float = 0.0):
    """Site-origin Unreal metres (x east, y south) to pad-relative FlightCore metres (x east, y up, z south)."""
    ox, oy = ctx["origin"]
    return (xy[0] - ox, hgt, xy[1] - oy)


def dress_masks(ctx: dict) -> dict | None:
    lay = ctx["layout"]
    if not lay:
        return None
    pads = [(to_fc(ctx, p.pos)[0], to_fc(ctx, p.pos)[2]) for p in ctx["pads"]]
    a, b = to_fc(ctx, lay.avenue_a), to_fc(ctx, lay.avenue_b)
    return {"pads": pads, "apron_r": float(ctx["look"]["ground"]["apronRadiusM"]),
            "avenue": ((a[0], a[2]), (b[0], b[2]), lay.avenue_width) if ctx["look"]["avenue"].get("enabled", True) else None}


def stack_recs(base_fc) -> list[dict]:
    """A full stack (booster with the ship on top), standing at base_fc, as two vehicle records."""
    x, y, z = base_fc
    common = {"engines": 0, "throttle": 0.0, "diameter_m": 9.0}
    return [dict(common, vehicle="booster", base=[x, y, z], nose=[x, y + 72.0, z], height_m=72.0),
            dict(common, vehicle="ship", base=[x, y + 72.0, z], nose=[x, y + 124.0, z], height_m=52.0)]


def collect_lights(ctx: dict, t: float) -> list[tuple]:
    """(position, rgb 0..1, size m, strength, reflects) for every light the site look places."""
    lay, look = ctx["layout"], ctx["look"]
    if not lay:
        return []
    out = []
    av, tl = look["avenue"], look["towerLights"]
    day = 0.3 if look["sky"]["zenith"][2] > 0.4 else 1.0  # lights read far weaker against a daylight sky
    for p in lay.edge_lights:
        out.append((to_fc(ctx, p, 0.3), tuple(av["edgeLightColor"]), 0.5, 1.0, True))
    for (p0, p1) in lay.centre_dashes[::2]:
        mid = ((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2)
        out.append((to_fc(ctx, mid, 0.05), tuple(av["centreLineColor"]), 0.35, 0.35, False))
    for (x, y, hgt) in lay.work_lights:
        out.append((to_fc(ctx, (x, y), hgt), tuple(tl["workColor"]), 1.1 * day, day, True))
    on = (t * float(tl["beaconBlinkHz"])) % 1.0 < 0.3
    for (x, y, hgt) in lay.beacons:
        out.append((to_fc(ctx, (x, y), hgt), tuple(tl["beaconColor"]), 1.6 * max(day, 0.5), (1.4 if on else 0.15) * day, True))
    hl = tuple(look["serviceVehicles"]["headlightColor"])
    for v in lay.vehicles:
        for s_ in (-1, 1):
            hp = (v[0] + lay.axis[0] * 2.8 + lay.normal[0] * 0.7 * s_, v[1] + lay.axis[1] * 2.8 + lay.normal[1] * 0.7 * s_)
            out.append((to_fc(ctx, hp, 1.0), hl, 0.35, 0.9, True))
    if look["transporter"]["enabled"]:
        tp = sl.transporter_position(lay, t, float(look["transporter"]["speedMs"]))
        for k in range(14):
            a = 2 * math.pi * k / 14
            out.append((to_fc(ctx, (tp[0] + 10 * math.cos(a), tp[1] + 10 * math.sin(a)), 3.2),
                        tuple(look["transporter"]["lightColor"]), 0.5, 1.0, True))
    return out


def draw_lights(img: Image.Image, cam, w: int, h: int, lights: list, wet: bool) -> Image.Image:
    """Lights as sharp cores plus blurred halos; on wet ground a dim streak below each light."""
    if not lights:
        return img
    q = 4
    lw, lh = w // q, h // q
    halo = Image.new("RGB", (lw, lh), (0, 0, 0))
    core = Image.new("RGB", (w, h), (0, 0, 0))
    dh, dc = ImageDraw.Draw(halo), ImageDraw.Draw(core)
    f_full, f_q = cam.focal_px(w), cam.focal_px(lw)
    for (pos, rgb, size, strength, reflects) in lights:
        p = cam.project(pos, w, h)
        if not p or p[2] > 9000 or not (-50 <= p[0] <= w + 50 and -50 <= p[1] <= h + 50):
            continue
        col = tuple(int(min(255, 255 * c * strength)) for c in rgb)
        r = min(w * 0.006, max(0.8, f_full * size / p[2]))  # a light close to the lens stays a point
        dc.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], fill=col)
        rq = min(lw * 0.025, max(1.2, f_q * size * 4.0 / p[2]))
        pq = (p[0] / q, p[1] / q)
        dh.ellipse([pq[0] - rq, pq[1] - rq, pq[0] + rq, pq[1] + rq], fill=tuple(int(c * 0.6) for c in col))
        if wet and reflects and pos[1] > 0.1:
            m = cam.project((pos[0], -pos[1], pos[2]), w, h)
            if m:
                mq = (m[0] / q, m[1] / q)
                rx, ry = rq * 0.6, rq * 2.2
                dh.ellipse([mq[0] - rx, mq[1] - ry, mq[0] + rx, mq[1] + ry], fill=tuple(int(c * 0.22) for c in col))
    halo = halo.filter(ImageFilter.GaussianBlur(2.0)).resize((w, h), Image.BILINEAR)
    a = np.asarray(img, dtype=np.int32) + np.asarray(halo, dtype=np.int32) + np.asarray(core, dtype=np.int32)
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGB")


def draw_scene(img: Image.Image, cam, w: int, h: int, ctx: dict, rec: dict | None, t: float) -> Image.Image:
    """Towers, display stacks, transporter and the flown vehicle, far to near, then effects and lights."""
    dr = ImageDraw.Draw(img, "RGBA")
    pal, body = ctx["pal"], ctx["body"]
    items = []  # (depth, kind, payload)
    if body == "earth":
        flown_id = ctx["flown"].id if ctx["flown"] else None
        for p in ctx["pads"]:
            if not p.tower:
                continue
            tf, pf = to_fc(ctx, p.tower), to_fc(ctx, p.pos)
            closure, arm_y = 0.0, 100.0
            if rec is not None and p.id == flown_id:
                closure = float(rec.get("chopsticks", 0.0))
                if rec.get("catch"):
                    arm_y = rec["target_base_alt"] + rec["height_m"] - 4.0
            d = math.dist(cam.pos, (tf[0], 60.0, tf[2]))
            items.append((d, "tower", ((tf[0], tf[2]), (pf[0], pf[2]), p.tower_h, closure, arm_y)))
        lay = ctx["layout"]
        if lay:
            for (_, pos) in lay.stacks:
                b = to_fc(ctx, pos)
                for r in stack_recs(b):
                    items.append((math.dist(cam.pos, (b[0], 60.0, b[2])) - 0.5, "vehicle", r))
            if ctx["look"]["transporter"]["enabled"]:
                tp = to_fc(ctx, sl.transporter_position(lay, t, float(ctx["look"]["transporter"]["speedMs"])), 3.3)
                items.append((math.dist(cam.pos, tp) + 1.0, "deck", tp))
                for r in stack_recs(tp):
                    items.append((math.dist(cam.pos, tp), "vehicle", r))
        for (bp, bh) in ctx.get("gigabays", []):
            c = to_fc(ctx, bp, bh / 2)
            items.append((math.dist(cam.pos, c), "box", (c, 45.0, bh / 2, 30.0)))
    if rec is not None:
        items.append((math.dist(cam.pos, sp.vehicle_center(rec)) - 1.0, "flown", rec))
    for _, kind, payload in sorted(items, key=lambda x: -x[0]):
        if kind == "tower":
            tower_xz, pad_xz, ht, closure, arm_y = payload
            draw_tower(dr, cam, w, h, tower_xz, pad_xz, ht, closure, arm_y, dusk=pal.get("dusk", False))
        elif kind == "box":
            draw_box(dr, cam, w, h, *payload, dusk=pal.get("dusk", False))
        elif kind == "deck":
            x, y, z = payload
            draw_segment(dr, cam, (x - 12, 1.6, z), (x + 12, 1.6, z), w, h, (26, 26, 30), 3.0)
        else:
            draw_vehicle(img, cam, w, h, payload, body, pal)
    if rec is not None:
        img = draw_effects(img, cam, w, h, rec, body)
    img = draw_lights(img, cam, w, h, collect_lights(ctx, t), wet=bool(pal.get("dusk")))
    return img


def film_finish(img: Image.Image, w: int, h: int, seed: int = 0, grain: float = 0.014) -> Image.Image:
    """A camera's look on top of the drawn frame, so it reads less like a drawing: bloom and halation around
    bright lights, supersampled anti-aliasing (img may be larger than w x h), a filmic highlight roll-off,
    slight lens fringing, vignette and film grain. It cannot add what the previz does not model (real
    materials, volumetric light, shadows); only an Unreal render shows those."""
    a = (np.asarray(img, dtype=np.float32) / 255.0) ** 2.2  # display -> linear
    big_w, big_h = img.size
    # Bloom: the brightest parts, blurred at two sizes, added back (a lens and sensor do this).
    lum = a @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    bright = a * np.clip((lum - 0.35) / 0.65, 0.0, 1.0)[..., None]
    small = Image.fromarray((np.clip(bright, 0, 1) ** (1 / 2.2) * 255).astype(np.uint8), "RGB").resize(
        (max(1, big_w // 4), max(1, big_h // 4)), Image.BILINEAR)
    b1 = small.filter(ImageFilter.GaussianBlur(3)).resize((big_w, big_h), Image.BILINEAR)
    b2 = small.filter(ImageFilter.GaussianBlur(14)).resize((big_w, big_h), Image.BILINEAR)
    bloom = ((np.asarray(b1, dtype=np.float32) / 255.0) ** 2.2) * 0.45 + ((np.asarray(b2, dtype=np.float32) / 255.0) ** 2.2) * 0.35
    a = a + bloom
    # Filmic roll-off: highlights compress instead of clipping flat.
    a = np.where(a > 0.6, 0.6 + (1.0 - 0.6) * (1.0 - np.exp(-(a - 0.6) / (1.0 - 0.6))), a)
    out = Image.fromarray((np.clip(a, 0, 1) ** (1 / 2.2) * 255).astype(np.uint8), "RGB")
    if (big_w, big_h) != (w, h):
        out = out.resize((w, h), Image.LANCZOS)
    f = np.asarray(out, dtype=np.float32) / 255.0
    # Lens fringing: red a touch larger than blue toward the frame edge.
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    cx, cy = (w - 1) / 2.0, (h - 1) / 2.0
    for ch, k in ((0, 1.0015), (2, 0.9985)):
        sx = np.clip(cx + (xx - cx) / k, 0, w - 1).astype(np.int32)
        sy = np.clip(cy + (yy - cy) / k, 0, h - 1).astype(np.int32)
        f[..., ch] = f[sy, sx, ch]
    # Vignette and grain.
    r2 = ((xx - cx) / cx) ** 2 + ((yy - cy) / cy) ** 2
    f *= (1.0 - 0.22 * np.clip(r2 / 2.0, 0, 1))[..., None]
    rng = np.random.default_rng(seed)
    f += rng.normal(0.0, grain, size=(h, w, 1)).astype(np.float32) * (0.6 + 0.4 * (1.0 - f.mean(axis=2, keepdims=True)))
    return Image.fromarray((np.clip(f, 0, 1) * 255).astype(np.uint8), "RGB")


SUPERSAMPLE = 1.5  # previz frames are drawn this much larger, then filtered down (anti-aliasing)


def render_frame(args) -> str:
    sc, shot, rec, cam, w, h, path = args
    ctx = scene_context(sc)
    bw, bh = int(round(w * SUPERSAMPLE / 2)) * 2, int(round(h * SUPERSAMPLE / 2)) * 2
    img = background(cam, bw, bh, ctx["body"], ctx["pal"], ctx["shore"], ctx["origin"], dress_masks(ctx))
    img = draw_scene(img, cam, bw, bh, ctx, rec, rec["t"])
    img = film_finish(img, w, h, seed=int(rec["t"] * 1000) & 0xFFFF)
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
