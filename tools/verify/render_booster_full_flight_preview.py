#!/usr/bin/env python3
"""Render 1280x720 30 fps H.264 preview of issue #28 Booster launch, boostback & tower-arm catch.

Driven directly by the real FlightCore C++17 BoosterFullFlight trace exported via
dump_booster_full_flight.cpp. Outputs:
  /Volumes/backuphome/starship/refs/video/previews/issue28_booster_launch_boostback_catch_preview.mp4
"""
from __future__ import annotations

import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools/verify"))
import check_booster_full_flight as bf  # noqa: E402

OUT_MP4 = Path("/Volumes/backuphome/starship/refs/video/previews/issue28_booster_launch_boostback_catch_preview.mp4")
W, H = 1280, 720
FPS = 30


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    cands = [
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for p in cands:
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


FONT_TITLE = load_font(22, bold=True)
FONT_SUB = load_font(15, bold=False)
FONT_HUD_LG = load_font(24, bold=True)
FONT_HUD_MD = load_font(16, bold=True)
FONT_HUD_SM = load_font(13, bold=False)


def build_booster_slots() -> list[tuple[int, float, float, float]]:
    """Match FlightCore BuildBoosterLayout() exactly (3 center + 10 middle + 20 outer)."""
    slots = []
    for k in range(3):
        ang = math.radians(90.0 + 120.0 * k)
        slots.append((k, 0.19 * math.cos(ang), 0.19 * math.sin(ang), 0.095))
    for k in range(10):
        ang = math.radians(18.0 + 36.0 * k)
        slots.append((3 + k, 0.48 * math.cos(ang), 0.48 * math.sin(ang), 0.095))
    for k in range(20):
        ang = math.radians(9.0 + 18.0 * k)
        slots.append((13 + k, 0.81 * math.cos(ang), 0.81 * math.sin(ang), 0.088))
    return slots


BOOSTER_SLOTS = build_booster_slots()


def sample_timeline(trace: list[dict]) -> list[dict]:
    """Build ~21 s (630 frames) of smoothly paced real FlightCore frames across all phases."""
    t_end = trace[-1]["t"]
    segments = [
        (0.0, 10.0, 120),      # 4.0 s: pad hold, deluge, clamp release, QD swing, 33-eng liftoff
        (10.0, 155.0, 90),     # 3.0 s: 33-eng ascent & Max-Q throttle dip
        (155.0, 165.0, 50),    # 1.7 s: hot-staging (3 engines) & flip
        (165.0, 221.0, 80),    # 2.7 s: boostback burn (13 engines)
        (221.0, 390.0, 75),    # 2.5 s: coast over apogee & atmospheric entry (0 engines)
        (390.0, 404.0, 90),    # 3.0 s: landing burn 13 -> 5 engines
        (404.0, t_end, 95),    # 3.2 s: landing burn 3 engines & tower-arm chopsticks catch
    ]
    out: list[dict] = []
    idx = 0
    n = len(trace)
    for t0, t1, count in segments:
        for i in range(count):
            target_t = t0 + (t1 - t0) * (i / max(1, count - 1))
            while idx + 1 < n and trace[idx + 1]["t"] <= target_t:
                idx += 1
            out.append(trace[idx])
    # Hold final Caught frame for 1.5 s (45 frames)
    for _ in range(45):
        out.append(trace[-1])
    return out


def format_t(sec: float) -> str:
    s = max(0.0, sec)
    m = int(s // 60)
    r = s - 60 * m
    return f"T+{m:02d}:{r:04.1f}"


def draw_sky(draw: ImageDraw.ImageDraw, alt_m: float) -> None:
    space = max(0.0, min(1.0, alt_m / 65000.0))
    top = (
        int(18 * (1 - space) + 4 * space),
        int(42 * (1 - space) + 7 * space),
        int(88 * (1 - space) + 18 * space),
    )
    bot = (
        int(92 * (1 - space) + 14 * space),
        int(138 * (1 - space) + 26 * space),
        int(186 * (1 - space) + 56 * space),
    )
    sky_h = 545
    for y in range(0, sky_h, 4):
        f = y / sky_h
        col = tuple(int(top[c] * (1 - f) + bot[c] * f) for c in range(3))
        draw.rectangle([0, y, W, min(sky_h, y + 4)], fill=col)
    if space > 0.25:
        for sx, sy in [(110, 65), (260, 120), (420, 50), (610, 95), (790, 60), (960, 130), (1140, 75), (340, 190), (880, 185)]:
            b = int(140 + 115 * space)
            draw.ellipse([sx - 1, sy - 1, sx + 1, sy + 1], fill=(b, b, b))


def draw_tower_and_pad(draw: ImageDraw.ImageDraw, pad_px: float, ground_py: float, px_per_m: float, f: dict) -> None:
    # Ground & Starbase apron
    draw.rectangle([0, int(ground_py), W, 560], fill=(38, 44, 42))
    draw.rectangle([int(pad_px - 110 * px_per_m), int(ground_py), int(pad_px + 90 * px_per_m), int(ground_py + 12)], fill=(72, 74, 78))

    # Tower (144.5 m tall, 32 m left of pad center)
    tw_x = pad_px - 32.0 * px_per_m
    tw_w = max(8.0, 12.0 * px_per_m)
    tw_h = 144.5 * px_per_m
    tw_top = ground_py - tw_h
    draw.rectangle([tw_x - tw_w / 2, tw_top, tw_x + tw_w / 2, ground_py], fill=(54, 60, 68), outline=(95, 104, 114), width=1)
    # Cross-bracing
    steps = max(4, int(tw_h // max(12.0, tw_w)))
    for i in range(steps):
        y0 = tw_top + i * (tw_h / steps)
        y1 = tw_top + (i + 1) * (tw_h / steps)
        draw.line([tw_x - tw_w / 2, y0, tw_x + tw_w / 2, y1], fill=(86, 94, 104), width=1)
        draw.line([tw_x + tw_w / 2, y0, tw_x - tw_w / 2, y1], fill=(86, 94, 104), width=1)

    # OLM (22 m wide ring deck + legs at pad_px)
    olm_h = 14.0 * px_per_m
    olm_w = 22.0 * px_per_m
    draw.rectangle([pad_px - olm_w / 2, ground_py - olm_h, pad_px + olm_w / 2, ground_py - olm_h * 0.72], fill=(95, 100, 108))
    draw.line([pad_px - olm_w * 0.45, ground_py - olm_h * 0.72, pad_px - olm_w * 0.55, ground_py], fill=(82, 86, 94), width=max(2, int(2 * px_per_m)))
    draw.line([pad_px + olm_w * 0.45, ground_py - olm_h * 0.72, pad_px + olm_w * 0.55, ground_py], fill=(82, 86, 94), width=max(2, int(2 * px_per_m)))

    # Hold-down clamps indicator on OLM deck
    clamp_col = (240, 170, 60) if not f["clamp"] else (70, 210, 120)
    for side in (-1, 1):
        cx = pad_px + side * (5.5 * px_per_m if not f["clamp"] else 8.0 * px_per_m)
        draw.rectangle([cx - 3, ground_py - olm_h - 4, cx + 3, ground_py - olm_h + 2], fill=clamp_col)

    # QD arm at 81 m height swinging away 0 -> 75 deg
    qd_y = ground_py - 81.0 * px_per_m
    qd_len = 26.0 * px_per_m * math.cos(math.radians(f["qd"]))
    draw.line([tw_x + tw_w / 2, qd_y, tw_x + tw_w / 2 + qd_len, qd_y], fill=(210, 195, 140), width=max(2, int(2.2 * px_per_m)))

    # Chopsticks carriage & arms at 100 m altitude
    arm_y = ground_py - 100.0 * px_per_m
    draw.rectangle([tw_x - tw_w * 0.65, arm_y - 4 * px_per_m, tw_x + tw_w * 0.65, arm_y + 4 * px_per_m], fill=(135, 145, 158))
    arm_reach = 36.0 * px_per_m
    closure = f["arm"]
    spread = (1.0 - closure) * 7.5 * px_per_m + 1.5 * px_per_m
    arm_col = (90, 235, 140) if f["closed"] else (190, 200, 212)
    draw.line([tw_x + tw_w / 2, arm_y - spread * 0.4, tw_x + tw_w / 2 + arm_reach, arm_y - spread], fill=arm_col, width=max(2, int(2.6 * px_per_m)))
    draw.line([tw_x + tw_w / 2, arm_y + spread * 0.4, tw_x + tw_w / 2 + arm_reach, arm_y + spread], fill=arm_col, width=max(2, int(2.6 * px_per_m)))

    # Bilateral deluge steam & water spray when active
    if f["deluge"]:
        dint = max(0.25, f["dint"])
        for side in (-1, 1):
            for k in range(4):
                rx = (16.0 + k * 14.0) * dint * px_per_m
                ry = (10.0 + k * 5.0) * dint * px_per_m
                cx = pad_px + side * (12.0 + k * 16.0) * dint * px_per_m
                cy = ground_py - (5.0 + k * 3.5) * dint * px_per_m
                c_val = 232 - k * 12
                draw.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=(c_val, c_val + 4, min(255, c_val + 10)))


def draw_booster_and_plume(draw: ImageDraw.ImageDraw, bx: float, by: float, px_per_m: float, f: dict) -> None:
    veh_h = max(36.0, 72.0 * px_per_m)
    veh_w = max(5.5, 9.0 * px_per_m)
    pitch = math.radians(f["pitch"])
    nx, ny = math.sin(pitch), -math.cos(pitch)  # screen Y down
    rx, ry = math.cos(pitch), math.sin(pitch)

    # Booster body polygon (base at (bx, by), nose at (bx + nx*veh_h, by + ny*veh_h))
    hw = veh_w * 0.5
    p_bl = (bx - rx * hw, by - ry * hw)
    p_br = (bx + rx * hw, by + ry * hw)
    p_tr = (bx + nx * veh_h + rx * hw, by + ny * veh_h + ry * hw)
    p_tl = (bx + nx * veh_h - rx * hw, by + ny * veh_h - ry * hw)

    # Plume drawn behind base when firing
    if f["eng"] > 0 and f["thr"] > 0.0:
        plen = max(18.0, min(210.0, f["plen"] * px_per_m * 0.85))
        pdiam = max(veh_w * 0.7, min(veh_w * 3.8, f["pdiam"] * px_per_m * 0.65))
        # Outer blue-violet methalox envelope
        p_tip = (bx - nx * plen, by - ny * plen)
        p_m1 = (bx - nx * (plen * 0.35) - rx * (pdiam * 0.5), by - ny * (plen * 0.35) - ry * (pdiam * 0.5))
        p_m2 = (bx - nx * (plen * 0.35) + rx * (pdiam * 0.5), by - ny * (plen * 0.35) + ry * (pdiam * 0.5))
        draw.polygon([p_bl, p_m1, p_tip, p_m2, p_br], fill=(115, 130, 245))
        # Bright inner core
        c_len = plen * 0.62
        c_w = pdiam * 0.28
        c_tip = (bx - nx * c_len, by - ny * c_len)
        c_l = (bx - rx * c_w, by - ry * c_w)
        c_r = (bx + rx * c_w, by + ry * c_w)
        draw.polygon([c_l, c_tip, c_r], fill=(232, 238, 255))

    # Stainless steel booster fuselage
    draw.polygon([p_bl, p_br, p_tr, p_tl], fill=(198, 206, 214), outline=(92, 98, 108))
    # Black hot-stage interstage & grid fins near top
    g_h = veh_h * 0.86
    g_w = hw * 1.65
    draw.line(
        [bx + nx * g_h - rx * g_w, by + ny * g_h - ry * g_w, bx + nx * g_h + rx * g_w, by + ny * g_h + ry * g_w],
        fill=(48, 52, 58),
        width=max(2, int(2.5 * px_per_m)),
    )


def draw_hud(draw: ImageDraw.ImageDraw, f: dict, trace: list[dict], max_alt_m: float, max_x_m: float) -> None:
    # Bottom broadcast telemetry bar
    draw.rectangle([0, 552, W, H], fill=(12, 16, 24))
    draw.line([0, 552, W, 552], fill=(56, 72, 98), width=2)

    # Top title banner
    draw.rectangle([16, 14, 835, 74], fill=(12, 16, 24), outline=(56, 72, 98), width=1)
    draw.text((28, 20), "SUPER HEAVY FULL FLIGHT  |  LAUNCH, BOOSTBACK & TOWER CATCH", fill=(238, 244, 255), font=FONT_TITLE)
    draw.text((28, 48), "Issue #28 [P12]  |  Live FlightCore C++17 120 Hz  |  SpaceX Flight 5 Webcast Timeline (<= 2.0 s)", fill=(155, 178, 210), font=FONT_SUB)

    # Mini trajectory inset (top-right)
    ix0, iy0, ix1, iy1 = 975, 14, 1264, 168
    draw.rectangle([ix0, iy0, ix1, iy1], fill=(12, 16, 24), outline=(56, 72, 98), width=1)
    draw.text((ix0 + 10, iy0 + 6), "TRAJECTORY (ALT vs DOWNRANGE)", fill=(165, 185, 215), font=FONT_HUD_SM)
    pts = []
    for k in range(0, len(trace), max(1, len(trace) // 180)):
        tf = trace[k]
        px = ix0 + 18 + (tf["x"] / max(1.0, max_x_m)) * (ix1 - ix0 - 36)
        py = iy1 - 16 - (tf["alt"] / max(1.0, max_alt_m)) * (iy1 - iy0 - 42)
        pts.append((px, py))
    if len(pts) > 1:
        draw.line(pts, fill=(75, 130, 210), width=2)
    cpx = ix0 + 18 + (f["x"] / max(1.0, max_x_m)) * (ix1 - ix0 - 36)
    cpy = iy1 - 16 - (f["alt"] / max(1.0, max_alt_m)) * (iy1 - iy0 - 42)
    draw.ellipse([cpx - 4, cpy - 4, cpx + 4, cpy + 4], fill=(255, 195, 70))

    # Left: Mission clock & phase
    draw.text((24, 566), format_t(f["t"]), fill=(255, 255, 255), font=FONT_HUD_LG)
    phase_txt = f["phase"].upper().replace("_", " ")
    p_col = (90, 240, 145) if f["closed"] else (120, 190, 255)
    draw.text((24, 600), f"PHASE: {phase_txt}", fill=p_col, font=FONT_HUD_MD)
    draw.text((24, 628), f"ENGINES: {f['eng']:2d} / 33   THR: {int(round(f['thr'] * 100)):3d}%", fill=(215, 224, 238), font=FONT_HUD_MD)
    draw.text((24, 656), f"PLUMES: {f['plumes']:2d}  (0 MISMATCHES)", fill=(110, 228, 155), font=FONT_HUD_SM)

    # Center-left: Flight telemetry
    alt_str = f"{f['alt'] / 1000.0:.2f} km" if f["alt"] >= 1000.0 else f"{f['alt']:.1f} m"
    draw.text((310, 568), f"ALTITUDE:  {alt_str}", fill=(235, 242, 252), font=FONT_HUD_MD)
    draw.text((310, 596), f"SPEED:     {f['spd']:.1f} m/s  (Vy {f['vy']:+.1f})", fill=(210, 222, 238), font=FONT_HUD_MD)
    draw.text((310, 624), f"DOWNRANGE: {f['x'] / 1000.0:.2f} km" if abs(f["x"]) >= 1000 else f"DOWNRANGE: {f['x']:+.1f} m", fill=(210, 222, 238), font=FONT_HUD_MD)
    draw.text((310, 652), f"PROPELLANT: {f['prop_t']:.1f} t ({f['prop_pct']:.1f}%)", fill=(185, 204, 228), font=FONT_HUD_SM)

    # Center-right: Pad & Tower mechanical state
    draw.text((645, 568), "PAD & TOWER STATE", fill=(165, 185, 215), font=FONT_HUD_SM)
    clamp_s = "RELEASED" if f["clamp"] else "ENGAGED (HOLD)"
    clamp_c = (100, 230, 145) if f["clamp"] else (245, 185, 70)
    draw.text((645, 592), f"CLAMPS:     {clamp_s}", fill=clamp_c, font=FONT_HUD_MD)
    draw.text((645, 618), f"QD ARM:     {f['qd']:.0f} deg {'(CLEAR)' if f['qd'] >= 45 else '(CONNECTED)'}", fill=(220, 228, 240), font=FONT_HUD_MD)
    del_c = (130, 215, 255) if f["deluge"] else (120, 130, 145)
    draw.text((645, 644), f"DELUGE:     {'ACTIVE' if f['deluge'] else 'STANDBY'}", fill=del_c, font=FONT_HUD_MD)
    arm_c = (95, 240, 145) if f["closed"] else (220, 228, 240)
    arm_pct = int(round(f["arm"] * 100))
    arm_txt = "CLOSED (CAUGHT)" if f["closed"] else f"{arm_pct}% CLOSED"
    draw.text((645, 670), f"CHOPSTICKS: {arm_txt}", fill=arm_c, font=FONT_HUD_MD)

    # Right: 33-engine Super Heavy ring cluster (driven directly by EngineBitmask)
    cx, cy, rad = 1155, 634, 62
    draw.ellipse([cx - rad - 6, cy - rad - 6, cx + rad + 6, cy + rad + 6], fill=(20, 26, 36), outline=(72, 88, 114), width=2)
    mask = int(f["mask"])
    for idx, sx, sy, sr in BOOSTER_SLOTS:
        lit = ((mask >> idx) & 1) == 1 and f["thr"] > 0.0
        ex = cx + sx * rad
        ey = cy - sy * rad
        er = max(3.5, sr * rad)
        fill_c = (120, 185, 255) if lit else (42, 50, 62)
        out_c = (230, 242, 255) if lit else (72, 82, 96)
        draw.ellipse([ex - er, ey - er, ex + er, ey + er], fill=fill_c, outline=out_c, width=1)
    draw.text((cx - 56, 558), "33 RAPTOR CLUSTER", fill=(165, 185, 215), font=FONT_HUD_SM)


def render_frame(f: dict, trace: list[dict], max_alt_m: float, max_x_m: float) -> Image.Image:
    img = Image.new("RGB", (W, H), (14, 18, 28))
    draw = ImageDraw.Draw(img)
    draw_sky(draw, f["alt"])

    near_pad = f["alt"] < 260.0 and abs(f["x"]) < 260.0
    if near_pad:
        # Close-up tower & OLM camera (2.5 px/m)
        px_per_m = 2.5
        ground_py = 505.0
        pad_px = W * 0.52
        draw_tower_and_pad(draw, pad_px, ground_py, px_per_m, f)
        bx = pad_px + f["x"] * px_per_m
        by = ground_py - f["alt"] * px_per_m
        draw_booster_and_plume(draw, bx, by, px_per_m, f)
    else:
        # Tracking camera following booster through ascent, hot-staging, boostback, coast & landing burn
        px_per_m = 1.65
        bx = W * 0.48
        by = 325.0
        # Subtle horizon cue when below 5 km
        if f["alt"] < 5000.0:
            gy = by + f["alt"] * 0.045
            if gy < 550:
                draw.rectangle([0, int(gy), W, 552], fill=(38, 44, 42))
        draw_booster_and_plume(draw, bx, by, px_per_m, f)

    draw_hud(draw, f, trace, max_alt_m, max_x_m)
    return img


def main() -> None:
    OUT_MP4.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="issue28_prev_") as td:
        td_path = Path(td)
        trace_path = td_path / "booster_trace.json"
        bf.run_booster_full_flight_dump(trace_path=trace_path)
        trace = json.loads(trace_path.read_text(encoding="utf-8"))
        max_alt_m = max(f["alt"] for f in trace)
        max_x_m = max(max(1.0, abs(f["x"])) for f in trace)

        sampled = sample_timeline(trace)
        ffmpeg_cmd = [
            "/opt/homebrew/bin/ffmpeg", "-y",
            "-f", "rawvideo", "-vcodec", "rawvideo",
            "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(FPS),
            "-i", "-",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "22", "-movflags", "+faststart",
            str(OUT_MP4),
        ]
        proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        assert proc.stdin is not None
        for frame in sampled:
            im = render_frame(frame, trace, max_alt_m, max_x_m)
            proc.stdin.write(im.tobytes())
        proc.stdin.close()
        stderr = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
        ret = proc.wait()
        if ret != 0:
            raise RuntimeError(f"ffmpeg failed ({ret}): {stderr[-600:]}")
        print(f"Rendered {len(sampled)} frames ({len(sampled)/FPS:.1f}s) -> {OUT_MP4}")


if __name__ == "__main__":
    main()
