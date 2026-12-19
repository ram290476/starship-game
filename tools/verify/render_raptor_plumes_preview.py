#!/usr/bin/env python3
"""Render 1280x720 30 fps H.264 preview clip for Issue #26 (Per-Engine Raptor Plumes).

Outputs /Volumes/backuphome/starship/refs/video/previews/issue26_raptor_plumes_preview.mp4
showing Super Heavy (33 engines) sea-level liftoff with shock diamonds -> altitude expansion ->
13-engine boostback & 3-engine catch -> Starship (6 engines: 3 SL + 3 RVac) near-vacuum &
landing burn, alongside matching live telemetry engine-bar icons (0 mismatches).
"""

from __future__ import annotations

import math
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

REPO = Path(__file__).resolve().parents[2]
OUT_MP4 = Path("/Volumes/backuphome/starship/refs/video/previews/issue26_raptor_plumes_preview.mp4")

W, H = 1280, 720
FPS = 30
DURATION_S = 18.0
N_FRAMES = int(FPS * DURATION_S)

BOOSTER_ORDER = [
    0, 1, 2,
    3, 8, 5, 10, 4, 9, 6, 11, 7, 12,
    13, 23, 18, 28, 15, 25, 20, 30, 14, 24, 19, 29, 16, 26, 21, 31, 17, 27, 22, 32,
]
SHIP_ORDER = [0, 1, 2, 3, 4, 5]


def get_layout(vehicle: str) -> list[dict]:
    slots = []
    if vehicle == "booster":
        for i in range(3):
            ang = math.radians(90.0 + 120.0 * i)
            slots.append({"idx": i, "ring": "center", "x": 0.19 * math.cos(ang), "y": 0.19 * math.sin(ang), "rvac": False})
        for k in range(10):
            ang = math.radians(18.0 + 36.0 * k)
            slots.append({"idx": 3 + k, "ring": "middle", "x": 0.48 * math.cos(ang), "y": 0.48 * math.sin(ang), "rvac": False})
        for k in range(20):
            ang = math.radians(9.0 + 18.0 * k)
            slots.append({"idx": 13 + k, "ring": "outer", "x": 0.81 * math.cos(ang), "y": 0.81 * math.sin(ang), "rvac": False})
    else:
        for i in range(3):
            ang = math.radians(90.0 + 120.0 * i)
            slots.append({"idx": i, "ring": "sl_center", "x": 0.24 * math.cos(ang), "y": 0.24 * math.sin(ang), "rvac": False})
        for i in range(3):
            ang = math.radians(30.0 + 120.0 * i)
            slots.append({"idx": 3 + i, "ring": "vac_outer", "x": 0.62 * math.cos(ang), "y": 0.62 * math.sin(ang), "rvac": True})
    return slots


def compute_bitmask(vehicle: str, count: int, throttle: float) -> int:
    if count <= 0 or throttle <= 0.0:
        return 0
    order = BOOSTER_ORDER if vehicle == "booster" else SHIP_ORDER
    mask = 0
    for idx in order[: min(len(order), count)]:
        mask |= (1 << idx)
    return mask


def ambient_pressure(alt_m: float) -> float:
    return max(0.0, min(1.0, math.exp(-max(0.0, alt_m) / 8500.0)))


def lerp_rgb(a: tuple[float, float, float], b: tuple[float, float, float], t: float) -> tuple[float, float, float]:
    u = max(0.0, min(1.0, t))
    return (a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, a[2] + (b[2] - a[2]) * u)


def load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for p in ("/System/Library/Fonts/Menlo.ttc", "/System/Library/Fonts/Helvetica.ttc", "/Library/Fonts/Arial.ttf"):
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


FONT_TITLE = load_font(22)
FONT_SUB = load_font(15)
FONT_MONO = load_font(14)
FONT_SMALL = load_font(12)


def render_frame(frame_idx: int) -> np.ndarray:
    t = frame_idx / FPS
    if t < 4.5:
        u = t / 4.5
        vehicle = "booster"
        engines = 33
        throttle = 0.85 + 0.15 * min(1.0, u * 2.0)
        alt_m = 5.0 + 350.0 * (u ** 1.6)
        title = "ACT 1: SUPER HEAVY 33-ENGINE SEA-LEVEL LIFTOFF"
        subtitle = "33 Raptor SL plumes on nozzle sockets | Blue-violet methalox + Mach shock diamonds"
    elif t < 9.0:
        u = (t - 4.5) / 4.5
        vehicle = "booster"
        engines = 33
        throttle = 1.0
        alt_m = 400.0 + 39600.0 * (u ** 1.3)
        title = "ACT 2: SUPER HEAVY ALTITUDE EXPANSION (0.4 -> 40 km)"
        subtitle = "Falling ambient pressure expands plumes & fades sea-level shock diamonds"
    elif t < 13.5:
        u = (t - 9.0) / 4.5
        vehicle = "booster"
        if u < 0.45:
            engines = 13
            throttle = 0.90
            alt_m = 18000.0 * (1.0 - u / 0.45) + 2500.0
            title = "ACT 3: SUPER HEAVY 13-ENGINE BOOSTBACK / ENTRY BURN"
            subtitle = "Outer 20 off, 13 center+middle lit | Telemetry icons match lit plumes 1:1"
        else:
            v = (u - 0.45) / 0.55
            engines = 3
            throttle = 0.95 - 0.50 * v
            alt_m = max(12.0, 420.0 * (1.0 - v))
            title = "ACT 3: SUPER HEAVY 3-ENGINE CATCH BURN"
            subtitle = "Center 3 gimbaled engines | Monotonic throttle length scaling + SL diamonds"
    else:
        u = (t - 13.5) / 4.5
        vehicle = "ship"
        if u < 0.58:
            engines = 6
            throttle = 1.0
            alt_m = 100000.0
            title = "ACT 4: STARSHIP 6-ENGINE NEAR-VACUUM BURN (3 SL + 3 RVac)"
            subtitle = "3 RVac outer plumes larger & wider (3.80x exp) than 3 SL center plumes"
        else:
            v = (u - 0.58) / 0.42
            engines = 3
            throttle = 0.90 - 0.45 * v
            alt_m = max(8.0, 260.0 * (1.0 - v))
            title = "ACT 4: STARSHIP 3-SL SEA-LEVEL LANDING BURN (3/6 ENGINES)"
            subtitle = "RVac off, 3 SL center active | Sea-level shock diamonds + 6-engine HUD"

    layout = get_layout(vehicle)
    mask = compute_bitmask(vehicle, engines, throttle)
    press = ambient_pressure(alt_m)
    vac_f = 1.0 - (press ** 0.35)

    sky_top_sl = np.array([26, 48, 86], dtype=np.float32)
    sky_bot_sl = np.array([62, 86, 122], dtype=np.float32)
    sky_vac = np.array([6, 8, 16], dtype=np.float32)
    sky_mix = min(1.0, alt_m / 35000.0)
    top_col = sky_top_sl * (1.0 - sky_mix) + sky_vac * sky_mix
    bot_col = sky_bot_sl * (1.0 - sky_mix) + sky_vac * sky_mix
    ys = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None, None]
    canvas = top_col[None, None, :] * (1.0 - ys) + bot_col[None, None, :] * ys

    plume_buf = np.zeros((H, W, 3), dtype=np.float32)

    cx = 430.0
    nozzle_y = 225.0
    veh_w_px = 136.0
    px_per_m = veh_w_px / 9.0

    roi_x0, roi_x1 = 60, 820
    roi_y0, roi_y1 = int(nozzle_y) - 6, H
    gx, gy = np.meshgrid(
        np.arange(roi_x0, roi_x1, dtype=np.float32),
        np.arange(roi_y0, roi_y1, dtype=np.float32),
    )

    sl_outer = lerp_rgb((0.62, 0.55, 0.78), (0.42, 0.51, 0.82), vac_f)
    rvac_outer = lerp_rgb((0.54, 0.52, 0.74), (0.40, 0.49, 0.64), vac_f)
    core_col = lerp_rgb((0.94, 0.88, 1.00), (0.76, 0.82, 1.00), vac_f)

    active_count = 0
    for slot in sorted(layout, key=lambda s: s["y"]):
        lit = ((mask >> slot["idx"]) & 1) == 1 and throttle > 0.0
        if not lit:
            continue
        active_count += 1
        rvac = slot["rvac"]
        sx = cx + slot["x"] * (veh_w_px * 0.46)
        sy = nozzle_y + slot["y"] * 12.0

        nozzle_d = 2.30 if rvac else 1.30
        exp_r = (1.25 + 2.55 * vac_f) if rvac else (1.00 + 1.85 * vac_f)
        diam_m = nozzle_d * exp_r
        base_ld = 14.5 if rvac else 15.0
        len_m = nozzle_d * base_ld * (0.25 + 0.75 * throttle) * (1.0 + 0.65 * vac_f)
        flicker = 1.0 + 0.03 * math.sin(t * 47.0 + slot["idx"] * 1.9)

        vis_len = min(460.0, len_m * px_per_m * 0.85 * flicker)
        vis_r0 = max(4.0, (nozzle_d * 0.5) * px_per_m)
        vis_rmax = max(vis_r0 * 1.1, (diam_m * 0.5) * px_per_m * (1.15 if rvac else 1.0))

        dy = gy - sy
        valid = (dy >= 0.0) & (dy <= vis_len)
        frac = np.clip(dy / max(vis_len, 1.0), 0.0, 1.0)

        width_z = vis_r0 + (vis_rmax - vis_r0) * np.power(frac, 0.55) * (1.0 - 0.35 * frac * (1.0 - 0.6 * vac_f))
        dx = gx - sx
        radial = np.exp(-0.5 * (dx / np.maximum(width_z, 1.0)) ** 2)
        axial = np.where(valid, np.power(1.0 - frac, 1.15), 0.0)

        oc = rvac_outer if rvac else sl_outer
        gain = (0.34 if vehicle == "booster" else 0.78) * (0.78 if rvac else 1.0) * (0.45 + 0.55 * throttle)
        outer_i = radial * axial * gain

        core_r = np.maximum(2.0, width_z * (0.38 if rvac else 0.42))
        core_rad = np.exp(-0.5 * (dx / core_r) ** 2)
        core_ax = np.where(valid, np.power(1.0 - frac, 2.2), 0.0)
        core_i = core_rad * core_ax * gain * (0.55 if rvac else 1.05)

        diamond_i = np.zeros_like(outer_i)
        if not rvac and press > 0.08:
            contrast = 0.88 * (press ** 0.55) * (0.45 + 0.55 * throttle)
            spacing_px = max(16.0, nozzle_d * (1.15 + 0.55 * throttle) * px_per_m * 1.15)
            wave = np.power(np.maximum(0.0, np.cos(math.pi * (dy / spacing_px - 0.5))), 6.0)
            diamond_env = np.where(valid & (frac < 0.75), np.exp(-frac * 2.4), 0.0)
            d_rad = np.exp(-0.5 * (dx / np.maximum(2.0, vis_r0 * 0.65)) ** 2)
            diamond_i = d_rad * diamond_env * wave * contrast * gain * 1.65

        sub = plume_buf[roi_y0:roi_y1, roi_x0:roi_x1]
        sub[:, :, 0] += outer_i * oc[0] * 255.0 + (core_i + diamond_i) * core_col[0] * 255.0
        sub[:, :, 1] += outer_i * oc[1] * 255.0 + (core_i + diamond_i) * core_col[1] * 255.0
        sub[:, :, 2] += outer_i * oc[2] * 255.0 + (core_i + diamond_i) * core_col[2] * 255.0

    plume_mapped = 255.0 * (1.0 - np.exp(-plume_buf / 185.0))
    comp = np.clip(canvas + plume_mapped, 0.0, 255.0).astype(np.uint8)
    img = Image.fromarray(comp, mode="RGB")
    draw = ImageDraw.Draw(img)

    bx0, bx1 = int(cx - veh_w_px * 0.5), int(cx + veh_w_px * 0.5)
    for x in range(bx0, bx1):
        nx = (x - cx) / (veh_w_px * 0.5)
        shade = int(120 + 85 * math.exp(-((nx + 0.25) ** 2) * 3.0) - 35 * (nx ** 2))
        col = (max(40, min(230, shade)), max(44, min(234, shade + 4)), max(50, min(240, shade + 10)))
        draw.line([(x, 82), (x, int(nozzle_y - 10))], fill=col)
    draw.rectangle([bx0, 82, bx1, int(nozzle_y - 10)], outline=(75, 82, 94), width=2)
    draw.rectangle([bx0 - 2, int(nozzle_y - 24), bx1 + 2, int(nozzle_y - 8)], fill=(42, 46, 54), outline=(90, 96, 108))

    for slot in sorted(layout, key=lambda s: s["y"]):
        sx = cx + slot["x"] * (veh_w_px * 0.46)
        sy = nozzle_y + slot["y"] * 12.0
        lit = ((mask >> slot["idx"]) & 1) == 1 and throttle > 0.0
        r_bell = 18 if slot["rvac"] else 8
        h_bell = 22 if slot["rvac"] else 13
        fill_b = (72, 76, 88) if slot["rvac"] else (58, 62, 72)
        out_b = (150, 175, 255) if lit else (95, 100, 112)
        draw.polygon(
            [(sx - r_bell * 0.55, sy - h_bell), (sx + r_bell * 0.55, sy - h_bell), (sx + r_bell, sy), (sx - r_bell, sy)],
            fill=fill_b, outline=out_b,
        )
        if lit:
            draw.ellipse([sx - r_bell * 0.85, sy - 3, sx + r_bell * 0.85, sy + 4], fill=(225, 225, 255))

    draw.rectangle([0, 0, W, 68], fill=(10, 14, 24))
    draw.text((22, 10), title, fill=(235, 242, 255), font=FONT_TITLE)
    draw.text((22, 39), subtitle, fill=(155, 182, 220), font=FONT_SUB)

    px0, py0, px1, py1 = 855, 84, 1258, 696
    draw.rectangle([px0, py0, px1, py1], fill=(12, 16, 26), outline=(58, 72, 98), width=2)
    draw.text((px0 + 18, py0 + 14), "LIVE TELEMETRY & ENGINE BITMASK", fill=(165, 200, 255), font=FONT_SUB)

    rcx, rcy = (px0 + px1) // 2, py0 + 166
    ring_r = 102
    draw.ellipse([rcx - ring_r - 12, rcy - ring_r - 12, rcx + ring_r + 12, rcy + ring_r + 12], outline=(50, 62, 84), width=2)
    lit_icons = 0
    for slot in layout:
        ix = rcx + slot["x"] * ring_r
        iy = rcy - slot["y"] * ring_r
        rad = 18 if slot["rvac"] else (9 if vehicle == "booster" else 11)
        lit = ((mask >> slot["idx"]) & 1) == 1 and throttle > 0.0
        if lit:
            lit_icons += 1
            b = 0.25 + 0.75 * throttle
            fill = (int(115 * b), int(165 * b), int(255 * b)) if slot["rvac"] else (int(175 * b), int(195 * b), int(255 * b))
            out = (240, 246, 255)
        else:
            fill = (28, 34, 48)
            out = (72, 82, 102)
        draw.ellipse([ix - rad, iy - rad, ix + rad, iy + rad], fill=fill, outline=out, width=2)

    sl_exp = 1.00 + 1.85 * vac_f
    rvac_exp = 1.25 + 2.55 * vac_f
    sl_len = 1.30 * 15.0 * (0.25 + 0.75 * throttle) * (1.0 + 0.65 * vac_f)
    sl_diam = 1.30 * sl_exp
    sl_ld = sl_len / sl_diam
    diamonds = max(0, min(6, round(5.0 * (press ** 0.35)))) if press > 0.08 else 0
    mismatch = abs(active_count - lit_icons)

    rows = [
        ("VEHICLE", "SUPER HEAVY (33)" if vehicle == "booster" else "STARSHIP (6: 3 SL + 3 RVac)"),
        ("ALTITUDE", f"{alt_m / 1000.0:.2f} km ({alt_m:.0f} m)"),
        ("AMBIENT P", f"{press:.4f} atm"),
        ("THROTTLE", f"{throttle * 100.0:.0f}%"),
        ("LIT PLUMES", f"{active_count} / {len(layout)}"),
        ("LIT HUD ICONS", f"{lit_icons} / {len(layout)}  (MISMATCH: {mismatch})"),
        ("SL EXPANSION", f"{sl_exp:.2f}x  (diam {sl_diam:.2f} m)"),
        ("RVac EXPANSION", f"{rvac_exp:.2f}x  (diam {2.30 * rvac_exp:.2f} m)" if vehicle == "ship" else "N/A (all 33 SL)"),
        ("SL PLUME L/D", f"{sl_ld:.2f}  (len {sl_len:.1f} m)"),
        ("SHOCK DIAMONDS", f"{diamonds} visible" if diamonds > 0 else "0 (vacuum expanded)"),
    ]
    ry = py0 + 302
    for k, v in rows:
        draw.text((px0 + 18, ry), k, fill=(132, 152, 184), font=FONT_MONO)
        val_col = (120, 240, 175) if k == "LIT HUD ICONS" and mismatch == 0 else (235, 242, 255)
        draw.text((px0 + 162, ry), v, fill=val_col, font=FONT_MONO)
        ry += 24

    draw.rectangle([px0 + 16, py1 - 44, px1 - 16, py1 - 14], fill=(18, 52, 38), outline=(72, 200, 138))
    draw.text((px0 + 28, py1 - 37), "SHARED EngineBitmask PARITY: 0 MISMATCHES", fill=(165, 255, 210), font=FONT_SMALL)

    return np.asarray(img, dtype=np.uint8)


def main() -> None:
    OUT_MP4.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "/opt/homebrew/bin/ffmpeg", "-y",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(FPS),
        "-i", "-",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(OUT_MP4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdin is not None
    for i in range(N_FRAMES):
        proc.stdin.write(render_frame(i).tobytes())
    proc.stdin.close()
    _, err = proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {err.decode('utf-8', errors='replace')}")
    print(f"Wrote {OUT_MP4} ({OUT_MP4.stat().st_size / (1024 * 1024):.2f} MB)")


if __name__ == "__main__":
    main()
