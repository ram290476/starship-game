#!/usr/bin/env python3
"""Render playable 1280x720 30 fps H.264 preview clip for Issue #25 driven by real FlightCore logs."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_telemetry_overlay as chk

OUT_MP4 = Path("/Volumes/backuphome/starship/refs/video/previews/issue25_telemetry_overlay_preview.mp4")
FPS = 30
W, H = 1280, 720


def sample_run(frames: list[dict], count: int) -> list[dict]:
    if not frames or count <= 0:
        return []
    n = len(frames)
    return [frames[min(n - 1, int(i * (n - 1) / max(1, count - 1)))] for i in range(count)]


def main() -> None:
    rows = chk.run_flightcore_dumper()
    by_run: dict[str, list[dict]] = {}
    for r in rows:
        by_run.setdefault(r["run"], []).append(r)

    booster_frames = by_run["booster_earth_catch"]
    ship_frames = by_run["ship_earth_pad"]

    timeline: list[tuple[dict, str, str, str]] = []

    # Segment 1 (4.0 s = 120 frames): Booster 33-engine ring ramp & throttle dimming demo
    base_b = dict(booster_frames[0])
    for i in range(120):
        t = i / 119.0
        if i < 40:
            eng = 33
            thr = 0.45 + 0.55 * (i / 39.0)
            phase = "33-ENG ASCENT"
        elif i < 80:
            eng = 13
            thr = 1.0 - 0.55 * ((i - 40) / 39.0)
            phase = "13-ENG BOOSTBACK"
        else:
            eng = 3 if i < 108 else 0
            thr = 0.72 if eng > 0 else 0.0
            phase = "3-ENG LANDING" if eng > 0 else "MECO"
        s = dict(base_b)
        s["time_s"] = i / FPS
        s["time_text"] = f"T+00:{int(s['time_s']):02d}.{int((s['time_s']*10)%10)}"
        s["alt_m"] = 20.0 + 480.0 * t
        s["alt_text"] = f"{s['alt_m']:.1f} m"
        s["vs_ms"] = 85.0 * (1.0 - 0.6 * t)
        s["vs_text"] = f"+{s['vs_ms']:.1f} m/s"
        s["hs_ms"] = 18.0 * t
        s["hs_text"] = f"{s['hs_ms']:.1f} m/s"
        s["speed_ms"] = (s["vs_ms"] ** 2 + s["hs_ms"] ** 2) ** 0.5
        s["speed_text"] = f"{s['speed_ms']:.1f} m/s"
        s["firing_engines"] = eng
        s["throttle"] = thr
        s["throttle_pct"] = thr * 100.0
        s["throttle_text"] = f"{thr*100.0:.0f}%"
        s["bitmask"] = chk.compute_engine_bitmask("booster", eng, thr)
        s["engine_count_text"] = f"{eng} / 33"
        s["phase_text"] = phase
        timeline.append((s, "SUPER HEAVY -> STARBASE, PAD A (33-ENG)", "", "UMG"))

    # Segment 2 (6.0 s = 180 frames): Real FlightCore Booster Earth Catch run
    for s in sample_run(booster_frames, 180):
        timeline.append((s, "SUPER HEAVY -> STARBASE, PAD A", "", "UMG"))

    # Segment 3 (5.0 s = 150 frames): Ship 6-engine showcase + real FlightCore Ship landing (LC-39B HYPOTHETICAL)
    base_s = dict(ship_frames[0])
    hyp_disc = "HYPOTHETICAL SCENARIO: NASA SLS pad; no public source says Starship uses LC-39B"
    for i in range(45):
        eng = 6 if i < 25 else 3
        thr = 1.0 - 0.5 * (i / 44.0)
        s = dict(base_s)
        s["firing_engines"] = eng
        s["throttle"] = thr
        s["throttle_pct"] = thr * 100.0
        s["throttle_text"] = f"{thr*100.0:.0f}%"
        s["bitmask"] = chk.compute_engine_bitmask("ship", eng, thr)
        s["engine_count_text"] = f"{eng} / 6"
        s["phase_text"] = "6-ENG BURN" if eng == 6 else "3-SL APPROACH"
        timeline.append((s, "STARSHIP -> KSC LC-39B (HYPOTHETICAL)", hyp_disc, "UMG"))
    for s in sample_run(ship_frames, 105):
        timeline.append((s, "STARSHIP -> KSC LC-39B (HYPOTHETICAL)", hyp_disc, "UMG"))

    # Segment 4 (4.0 s = 120 frames): Illinois FICTIONAL banner (UMG + Canvas HUD fallback toggle)
    fict_disc = "FICTIONAL SITE: Fictional — inspired by SpaceX's Louisiana concept"
    ill_samples = sample_run(booster_frames[len(booster_frames)//3:], 120)
    for i, s in enumerate(ill_samples):
        mode = "UMG" if i < 60 else "CANVAS"
        timeline.append((s, "SUPER HEAVY -> ILLINOIS, PAD P1A", fict_disc, mode))

    OUT_MP4.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg_cmd = [
        "/opt/homebrew/bin/ffmpeg", "-y",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(FPS),
        "-i", "-",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-preset", "medium",
        "-movflags", "+faststart",
        str(OUT_MP4),
    ]
    proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdin is not None
    try:
        for snap, label, disc, mode in timeline:
            img = chk.render_telemetry_frame(W, H, snap, label, disc, mode)
            proc.stdin.write(img.tobytes())
    finally:
        proc.stdin.close()
    _, err = proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {err.decode('utf-8', errors='replace')}")
    print(f"Rendered {len(timeline)} frames ({len(timeline)/FPS:.1f} s) to {OUT_MP4}")


if __name__ == "__main__":
    main()
