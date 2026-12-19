#!/usr/bin/env python3
"""Render a 1280x720 30 fps H.264 preview clip for Issue #27 driven by live FlightCore traces.

Shows:
  1. Ship Full Flight - Tower Catch (Starbase Pad B):
     Pad ascent (6 engines: 3 SL + 3 RVac) -> Coast/Apogee (0) -> 60 deg Belly-Flop (0)
     -> Flip (3 SL) -> Landing burn (3 -> 2 -> 1 SL) -> Chopsticks Catch (0)
  2. Ship Full Flight - Pad Landing (Starbase Pad A):
     Terminal burn_2 -> burn_1 -> flare -> Pad Touchdown (0)
"""
from __future__ import annotations

import json
import math
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import check_ship_full_flight as sf

W, H = 1280, 720
FPS = 30
OUT_PATH = Path("/Volumes/backuphome/starship/refs/video/previews/issue27_ship_launch_flip_landing_preview.mp4")
FFMPEG = "/opt/homebrew/bin/ffmpeg"


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    cands = (
        ["/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/System/Library/Fonts/Helvetica.ttc"]
        if bold
        else ["/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Helvetica.ttc"]
    )
    for p in cands:
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


FONT_TITLE = load_font(20, bold=True)
FONT_MED = load_font(16, bold=True)
FONT_SM = load_font(14, bold=False)
FONT_MONO = load_font(15, bold=True)
FONT_BANNER = load_font(22, bold=True)


def sample_segment(rows: list[dict], t0: float, t1: float, n_frames: int) -> list[dict]:
    if n_frames <= 0:
        return []
    ts = np.array([r["t"] for r in rows], dtype=np.float64)
    out = []
    for i in range(n_frames):
        frac = i / max(1, n_frames - 1)
        t = t0 + (t1 - t0) * frac
        idx = int(np.searchsorted(ts, t))
        idx = min(max(idx, 0), len(rows) - 1)
        out.append(rows[idx])
    return out


def build_timeline(catch_rows: list[dict], pad_rows: list[dict]) -> list[tuple[dict, str, bool, list[dict]]]:
    # Segment durations (total 18.0 s = 540 frames @ 30 fps)
    # Catch run key times: ascent 0..11.12, coast 11.12..36.79, belly 36.79..82.44,
    # flip+burn3+burn2 82.44..88.28, burn1+catch 88.28..124.55
    c_end = catch_rows[-1]["t"]
    p_end = pad_rows[-1]["t"]
    timeline: list[tuple[dict, str, bool, list[dict]]] = []

    def add_seg(rows: list[dict], t0: float, t1: float, secs: float, title: str, b_catch: bool) -> None:
        for r in sample_segment(rows, t0, t1, int(round(secs * FPS))):
            timeline.append((r, title, b_catch, rows))

    add_seg(catch_rows, 0.0, 11.10, 3.0, "STARBASE PAD B  |  FULL FLIGHT (TOWER CATCH)", True)
    add_seg(catch_rows, 11.15, 36.75, 2.0, "STARBASE PAD B  |  FULL FLIGHT (TOWER CATCH)", True)
    add_seg(catch_rows, 36.85, 82.30, 3.0, "STARBASE PAD B  |  FULL FLIGHT (TOWER CATCH)", True)
    add_seg(catch_rows, 82.40, 88.35, 3.0, "STARBASE PAD B  |  FULL FLIGHT (TOWER CATCH)", True)
    add_seg(catch_rows, 88.40, c_end, 3.0, "STARBASE PAD B  |  FULL FLIGHT (TOWER CATCH)", True)
    for _ in range(int(round(1.0 * FPS))):
        timeline.append((catch_rows[-1], "STARBASE PAD B  |  TOWER CATCH COMPLETE", True, catch_rows))

    # Pad landing showcase (3.0 s)
    add_seg(pad_rows, 84.0, p_end, 2.2, "STARBASE PAD A  |  FULL FLIGHT (PAD LANDING)", False)
    for _ in range(int(round(0.8 * FPS))):
        timeline.append((pad_rows[-1], "STARBASE PAD A  |  PAD TOUCHDOWN COMPLETE", False, pad_rows))

    return timeline


def phase_label(row: dict) -> tuple[str, tuple[int, int, int]]:
    ph = row["phase"]
    out = row["outcome"]
    if out == "Caught":
        return "TOWER CATCH COMPLETE  |  0 ENGINES  (CAUGHT)", (70, 230, 140)
    if out == "Landed":
        return "PAD TOUCHDOWN COMPLETE  |  0 ENGINES  (LANDED)", (70, 230, 140)
    if ph == "ascent":
        return "PAD ASCENT  |  6 ENGINES (3 SL + 3 RVac)", (115, 190, 255)
    if ph == "coast":
        return "COAST TO APOGEE  |  0 ENGINES  (PITCH-OVER)", (190, 210, 235)
    if ph == "belly_flop":
        return f"ENTRY BELLY-FLOP  |  {row['tilt_deg']:.1f} deg PITCH/AoA  |  0 ENGINES", (255, 195, 90)
    if ph == "flip":
        return "FLIP MANEUVER  |  3 SEA-LEVEL RAPTORS", (175, 145, 255)
    if ph == "burn_3":
        return "LANDING BURN  |  3 SEA-LEVEL RAPTORS", (150, 165, 255)
    if ph == "burn_2":
        return "LANDING BURN  |  2 SEA-LEVEL RAPTORS", (130, 195, 255)
    if ph == "burn_1":
        return "LANDING BURN  |  1 SEA-LEVEL RAPTOR", (110, 225, 255)
    if ph in ("catch", "flare"):
        return f"FINAL {ph.upper()}  |  1 SEA-LEVEL RAPTOR", (95, 240, 185)
    return ph.upper(), (220, 220, 220)


def draw_frame(row: dict, run_title: str, b_catch: bool, all_rows: list[dict]) -> np.ndarray:
    alt = max(0.0, row["y"])
    # Sky gradient darkens smoothly with altitude (0 m -> 5000 m)
    alt_frac = min(1.0, alt / 5000.0)
    top_rgb = np.array([18 - 12 * alt_frac, 44 - 30 * alt_frac, 92 - 58 * alt_frac])
    bot_rgb = np.array([62 - 42 * alt_frac, 118 - 82 * alt_frac, 168 - 108 * alt_frac])
    y_grad = np.linspace(0.0, 1.0, H)[:, None, None]
    bg = (top_rgb * (1.0 - y_grad) + bot_rgb * y_grad).astype(np.uint8)
    bg = np.broadcast_to(bg, (H, W, 3)).copy()

    img = Image.fromarray(bg, mode="RGB")
    draw = ImageDraw.Draw(img, "RGBA")

    # Camera framing in meters: Ship is centered horizontally around cx=680
    cx, cy = 680.0, 395.0
    # Pixels per meter: 2.8 px/m near ground/tower, 2.2 px/m at altitude
    ppm = 2.6 if alt < 350.0 else 2.2
    ship_base_y_m = alt
    cam_y_m = max(62.0, ship_base_y_m + 18.0)

    def world_to_px(wx: float, wy: float) -> tuple[float, float]:
        return cx + wx * ppm, cy - (wy - cam_y_m) * ppm

    # Draw ground & pad when visible
    gx0, gy = world_to_px(-400.0, 0.0)
    if gy < H + 40:
        if gy < H:
            draw.rectangle([0, max(0, int(gy)), W, H], fill=(42, 46, 40, 255))
        # Concrete pad apron
        px0, _ = world_to_px(-48.0, 0.0)
        px1, _ = world_to_px(48.0, 0.0)
        draw.rectangle([px0, gy - 4, px1, gy + 12], fill=(115, 118, 122, 255))
        # OLM / pad stand
        mx0, my0 = world_to_px(-11.0, 18.0)
        mx1, my1 = world_to_px(11.0, 0.0)
        draw.rectangle([mx0, my0, mx1, my1], fill=(75, 80, 88, 255), outline=(145, 152, 160, 255), width=2)

        # Launch tower + chopsticks (Starbase Pad B catch or Pad A tower)
        tx0, ty_top = world_to_px(22.0, 144.0)
        tx1, ty_bot = world_to_px(36.0, 0.0)
        draw.rectangle([tx0, ty_top, tx1, ty_bot], fill=(64, 70, 78, 255), outline=(140, 148, 158, 255), width=2)
        # Lattice cross-braces
        for h_m in range(12, 144, 16):
            _, y1 = world_to_px(22.0, float(h_m))
            _, y2 = world_to_px(22.0, float(h_m - 16))
            draw.line([(tx0, y1), (tx1, y2)], fill=(120, 128, 138, 200), width=1)
            draw.line([(tx1, y1), (tx0, y2)], fill=(120, 128, 138, 200), width=1)
        # Chopstick arms at 100 m (Ship pin line = 100 m, base = 52 m)
        arm_y_m = 100.0
        ax0, ay = world_to_px(-6.0 if b_catch else 6.0, arm_y_m)
        ax1, _ = world_to_px(24.0, arm_y_m)
        arm_col = (240, 185, 70, 255) if b_catch else (130, 140, 150, 220)
        draw.rectangle([ax0, ay - 5, ax1, ay + 5], fill=arm_col)

    # Draw Ship (52 m tall x 9 m wide) at (row["x"], row["y"]) rotated by (nose_x, nose_y)
    bx, by = row["x"], row["y"]
    nx, ny = row["nose_x"], row["nose_y"]
    n_len = math.hypot(nx, ny)
    if n_len < 1e-6:
        nx, ny = 0.0, 1.0
    else:
        nx, ny = nx / n_len, ny / n_len
    # Right vector perpendicular to nose in 2D (X right, Y up)
    rx, ry = ny, -nx

    def ship_pt(local_r: float, local_u: float) -> tuple[float, float]:
        wx = bx + rx * local_r + nx * local_u
        wy = by + ry * local_r + ny * local_u
        return world_to_px(wx, wy)

    # Per-engine Raptor plumes (blue-violet methalox + shock diamonds)
    bitmask = int(row["bitmask"])
    thr = float(row["throttle"])
    if bitmask > 0 and thr > 0.0:
        # 6 nozzles across base: 3 SL center (-1.5, 0, +1.5), 3 RVac outer (-3.5, +0.4, +3.5)
        nozzles = [
            (0, -1.4, False), (1, 0.0, False), (2, 1.4, False),
            (3, -3.3, True),  (4, 3.3, True),  (5, 0.0, True),
        ]
        plume_len = max(14.0, min(95.0, float(row["plume_len"]) * 0.55))
        plume_w = max(1.6, min(6.0, float(row["plume_diam"]) * 0.22))
        shock_cnt = int(row["shock_cnt"])
        shock_con = float(row["shock_con"])
        for eng_idx, off_r, is_vac in nozzles:
            if ((bitmask >> eng_idx) & 1) == 0:
                continue
            l_scale = 1.25 if is_vac else 1.0
            w_scale = 1.35 if is_vac else 0.9
            p_len = plume_len * l_scale * (0.55 + 0.45 * thr)
            p_w = plume_w * w_scale
            # Outer blue-violet glow
            outer_poly = [
                ship_pt(off_r - p_w * 0.45, -0.5),
                ship_pt(off_r + p_w * 0.45, -0.5),
                ship_pt(off_r + p_w * 1.15, -p_len * 0.55),
                ship_pt(off_r, -p_len),
                ship_pt(off_r - p_w * 1.15, -p_len * 0.55),
            ]
            outer_col = (120, 145, 255, 130) if is_vac else (145, 130, 255, 165)
            draw.polygon(outer_poly, fill=outer_col)
            # Inner hot white-cyan core
            core_poly = [
                ship_pt(off_r - p_w * 0.24, -0.5),
                ship_pt(off_r + p_w * 0.24, -0.5),
                ship_pt(off_r, -p_len * 0.65),
            ]
            draw.polygon(core_poly, fill=(225, 238, 255, 220))
            # Shock diamonds
            if shock_cnt > 0 and shock_con > 0.15 and not is_vac:
                for k in range(1, min(shock_cnt, 5) + 1):
                    d_u = -k * (p_len * 0.14)
                    sx, sy = ship_pt(off_r, d_u)
                    rad = max(2.0, p_w * 0.45)
                    alpha = int(min(240, 220 * shock_con))
                    draw.ellipse([sx - rad, sy - rad, sx + rad, sy + rad], fill=(245, 240, 255, alpha))

    # Ship stainless hull + nosecone + heatshield belly + flaps
    hull = [
        ship_pt(-4.5, 0.0), ship_pt(4.5, 0.0),
        ship_pt(4.5, 36.0), ship_pt(2.6, 45.0), ship_pt(0.0, 52.0),
        ship_pt(-2.6, 45.0), ship_pt(-4.5, 36.0),
    ]
    draw.polygon(hull, fill=(208, 214, 222, 255), outline=(90, 96, 105, 255))
    # Black thermal protection tiles on belly (+R side faces wind during belly-flop)
    belly = [
        ship_pt(1.5, 0.0), ship_pt(4.5, 0.0),
        ship_pt(4.5, 36.0), ship_pt(2.6, 45.0), ship_pt(0.0, 52.0),
        ship_pt(1.2, 43.0), ship_pt(1.5, 35.0),
    ]
    draw.polygon(belly, fill=(32, 34, 38, 255))
    # Aft & forward aero flaps
    aft_l = [ship_pt(-4.5, 2.0), ship_pt(-9.5, 1.0), ship_pt(-8.0, 14.0), ship_pt(-4.5, 16.0)]
    aft_r = [ship_pt(4.5, 2.0), ship_pt(9.5, 1.0), ship_pt(8.0, 14.0), ship_pt(4.5, 16.0)]
    fwd_l = [ship_pt(-4.0, 38.0), ship_pt(-8.2, 37.0), ship_pt(-6.2, 44.0), ship_pt(-2.6, 45.0)]
    fwd_r = [ship_pt(4.0, 38.0), ship_pt(8.2, 37.0), ship_pt(6.2, 44.0), ship_pt(2.6, 45.0)]
    for flap in (aft_l, aft_r, fwd_l, fwd_r):
        draw.polygon(flap, fill=(68, 72, 78, 255), outline=(140, 145, 152, 255))

    # --- Top-Left SpaceX-style Telemetry Panel ---
    draw.rounded_rectangle([18, 18, 386, 328], radius=10, fill=(10, 14, 22, 215), outline=(65, 82, 108, 220), width=1)
    draw.text((32, 28), "STARSHIP  |  TELEMETRY", fill=(235, 242, 250), font=FONT_TITLE)
    t_s = row["t"]
    mins = int(t_s // 60)
    secs = t_s - mins * 60
    speed = math.hypot(row["vx"], row["vy"])
    draw.text((32, 56), f"T+{mins:02d}:{secs:04.1f}", fill=(120, 210, 255), font=FONT_BANNER)

    rows_txt = [
        ("ALTITUDE", f"{row['y']:7.1f} m"),
        ("SPEED", f"{speed:7.1f} m/s"),
        ("VERT SPEED", f"{row['vy']:+7.2f} m/s"),
        ("PITCH / AoA", f"{row['tilt_deg']:5.1f} / {(180.0 - row['aoa_deg'] if row['vy'] > 0 else row['aoa_deg']):5.1f} deg"),
        ("PROPELLANT", f"{row['prop_t']:6.1f} t"),
        ("THROTTLE", f"{row['throttle'] * 100.0:5.1f} %"),
        ("ENGINES", f"{row['engines']}/6 ({row['sl']} SL + {row['vac']} RVac)"),
    ]
    yy = 90
    for k, v in rows_txt:
        draw.text((32, yy), k, fill=(145, 162, 184), font=FONT_SM)
        draw.text((146, yy), v, fill=(240, 245, 250), font=FONT_MONO)
        yy += 22

    # 6-Engine Ship cluster bar (3 SL center + 3 RVac outer) driven by exact bitmask
    ecx, ecy = 208, 282
    draw.text((32, 258), "6-ENGINE BAR", fill=(145, 162, 184), font=FONT_SM)
    draw.text((32, 278), "3 SL + 3 RVac", fill=(115, 132, 152), font=FONT_SM)
    for idx in range(6):
        is_vac = idx >= 3
        k = idx if not is_vac else (idx - 3)
        ang = math.radians((90.0 + 120.0 * k) if not is_vac else (30.0 + 120.0 * k))
        rad_ring = 13.0 if not is_vac else 28.0
        ex = ecx + rad_ring * math.cos(ang)
        ey = ecy - rad_ring * math.sin(ang)
        er = 7.5 if is_vac else 6.0
        lit = ((bitmask >> idx) & 1) == 1 and thr > 0.0
        if lit:
            bright = 0.35 + 0.65 * thr
            col = (int(120 * bright), int(195 * bright), int(255 * bright), 255) if not is_vac else (int(165 * bright), int(145 * bright), int(255 * bright), 255)
            draw.ellipse([ex - er, ey - er, ex + er, ey + er], fill=col, outline=(245, 248, 255, 255), width=2)
        else:
            draw.ellipse([ex - er, ey - er, ex + er, ey + er], fill=(28, 34, 44, 255), outline=(85, 96, 112, 220), width=1)

    # Plume == Telemetry parity badge
    mm = int(row["mismatches"])
    p_col = (70, 230, 140) if mm == 0 else (255, 90, 90)
    draw.text((254, 268), f"PARITY: {mm} ERR", fill=p_col, font=FONT_SM)
    draw.text((254, 288), f"MASK: 0x{bitmask:02X}", fill=(175, 195, 215), font=FONT_SM)

    # --- Top-Right Run Title + Altitude Profile Mini-Plot ---
    draw.rounded_rectangle([880, 18, 1262, 212], radius=10, fill=(10, 14, 22, 205), outline=(65, 82, 108, 220), width=1)
    draw.text((896, 28), run_title, fill=(220, 232, 245), font=FONT_SM)
    draw.text((896, 48), "ALTITUDE PROFILE (REAL FLIGHTCORE)", fill=(135, 155, 178), font=FONT_SM)
    gx0p, gy0p, gx1p, gy1p = 898, 72, 1244, 194
    draw.rectangle([gx0p, gy0p, gx1p, gy1p], fill=(18, 24, 34, 220), outline=(60, 74, 96, 220))
    t_max = max(1.0, all_rows[-1]["t"])
    alt_max = max(1000.0, max(r["y"] for r in all_rows) * 1.08)
    pts = []
    step = max(1, len(all_rows) // 160)
    for r in all_rows[::step]:
        px = gx0p + (r["t"] / t_max) * (gx1p - gx0p)
        py = gy1p - (max(0.0, r["y"]) / alt_max) * (gy1p - gy0p)
        pts.append((px, py))
    if len(pts) > 1:
        draw.line(pts, fill=(95, 165, 235, 220), width=2)
    cur_x = gx0p + (row["t"] / t_max) * (gx1p - gx0p)
    cur_y = gy1p - (max(0.0, row["y"]) / alt_max) * (gy1p - gy0p)
    draw.ellipse([cur_x - 5, cur_y - 5, cur_x + 5, cur_y + 5], fill=(255, 210, 80, 255), outline=(255, 255, 255, 255))

    # --- Bottom Phase Banner ---
    lbl, lbl_col = phase_label(row)
    draw.rounded_rectangle([240, H - 64, W - 240, H - 18], radius=10, fill=(10, 14, 22, 220), outline=lbl_col + (220,), width=2)
    bbox = draw.textbbox((0, 0), lbl, font=FONT_BANNER)
    tw = bbox[2] - bbox[0]
    draw.text(((W - tw) / 2, H - 53), lbl, fill=lbl_col, font=FONT_BANNER)

    return np.asarray(img)


def main() -> None:
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="issue27_vid_") as td:
        trace_path = Path(td) / "trace.jsonl"
        sf.run_ship_full_flight_dump(trace_path=trace_path)
        catch_rows: list[dict] = []
        pad_rows: list[dict] = []
        for line in trace_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r["run"] == "tower_catch":
                catch_rows.append(r)
            elif r["run"] == "pad_landing":
                pad_rows.append(r)

        timeline = build_timeline(catch_rows, pad_rows)
        cmd = [
            FFMPEG, "-y",
            "-f", "rawvideo", "-vcodec", "rawvideo",
            "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(FPS),
            "-i", "-",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "medium", "-crf", "20",
            "-movflags", "+faststart",
            str(OUT_PATH),
        ]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        assert proc.stdin is not None
        for row, title, b_catch, all_rows in timeline:
            frame = draw_frame(row, title, b_catch, all_rows)
            proc.stdin.write(frame.tobytes())
        proc.stdin.close()
        stderr = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
        rc = proc.wait()
        if rc != 0:
            raise RuntimeError(f"ffmpeg failed ({rc}): {stderr}")

    size_mb = OUT_PATH.stat().st_size / (1024 * 1024)
    print(f"Rendered {OUT_PATH} ({len(timeline)} frames, {len(timeline)/FPS:.2f} s, {size_mb:.2f} MB)")


if __name__ == "__main__":
    main()
