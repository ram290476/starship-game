"""Finish Blender stills: denoise, then a light film grade (contrast and saturation), as JPEGs.

The distro Blender build has no OpenImageDenoise, so Cycles renders come out noisy; OpenCV's non-local-means
denoiser cleans them up. Runs outside Blender:

    python3 tools/blender/finish_stills.py IN_DIR OUT_DIR [--strength 7] [--contrast 1.12] [--saturation 1.15]
    python3 tools/blender/finish_stills.py FILM_DIR OUT.mp4 --film [--fps 24]

With --film, FILM_DIR holds one folder of numbered PNG frames per shot (starship_scene.py --film), in the order
FILM_ORDER. Each frame is denoised with its neighbours (temporal, so the grain doesn't flicker), graded, and the
shots are cut together into one H.264 MP4 with ffmpeg.
"""
from __future__ import annotations

import argparse
from pathlib import Path


def grade(rgb, contrast: float, saturation: float):
    import numpy as np
    x = rgb.astype(np.float32) / 255.0
    # Gentle S-curve around mid-grey, then saturation about luminance.
    x = 0.5 + (x - 0.5) * contrast
    lum = (0.2126 * x[..., 0] + 0.7152 * x[..., 1] + 0.0722 * x[..., 2])[..., None]
    x = lum + (x - lum) * saturation
    return (np.clip(x, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)


def finish(src: Path, dst: Path, strength: float, contrast: float, saturation: float) -> None:
    import cv2
    img = cv2.imread(str(src), cv2.IMREAD_COLOR)
    if img is None:
        raise SystemExit(f"can't read {src}")
    img = cv2.fastNlMeansDenoisingColored(img, None, strength, strength, 7, 21)
    rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    out = cv2.cvtColor(grade(rgb, contrast, saturation), cv2.COLOR_RGB2BGR)
    cv2.imwrite(str(dst), out, [cv2.IMWRITE_JPEG_QUALITY, 90])


FILM_ORDER = ("ignition", "rise", "clear_tower")


def finish_film(src: Path, dst: Path, fps: int, strength: float, contrast: float, saturation: float) -> None:
    import shutil
    import subprocess
    import tempfile

    import cv2
    tmp = Path(tempfile.mkdtemp(prefix="film_"))
    n_out = 0
    for shot in FILM_ORDER:
        frames = sorted((src / shot).glob("*.png"))
        imgs = [cv2.imread(str(p), cv2.IMREAD_COLOR) for p in frames]
        for i in range(len(imgs)):
            if 2 <= i < len(imgs) - 2:
                den = cv2.fastNlMeansDenoisingColoredMulti(imgs, i, 5, None, strength, strength, 7, 21)
            else:
                den = cv2.fastNlMeansDenoisingColored(imgs[i], None, strength, strength, 7, 21)
            rgb = grade(cv2.cvtColor(den, cv2.COLOR_BGR2RGB), contrast, saturation)
            n_out += 1
            cv2.imwrite(str(tmp / f"{n_out:05d}.png"), cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
        print("finished", shot, len(imgs), "frames", flush=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i", str(tmp / "%05d.png"),
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-movflags", "+faststart", str(dst)],
                   check=True)
    shutil.rmtree(tmp)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("src", type=Path)
    ap.add_argument("dst", type=Path)
    ap.add_argument("--strength", type=float, default=7.0)
    ap.add_argument("--contrast", type=float, default=1.12)
    ap.add_argument("--saturation", type=float, default=1.15)
    ap.add_argument("--film", action="store_true", help="cut the film's frame folders into one MP4 (dst)")
    ap.add_argument("--fps", type=int, default=24)
    a = ap.parse_args()
    if a.film:
        a.dst.parent.mkdir(parents=True, exist_ok=True)
        finish_film(a.src, a.dst, a.fps, a.strength, a.contrast, a.saturation)
        return
    a.dst.mkdir(parents=True, exist_ok=True)
    for p in sorted(a.src.glob("*.png")):
        finish(p, a.dst / (p.stem + ".jpg"), a.strength, a.contrast, a.saturation)
        print("finished", p.name)


if __name__ == "__main__":
    main()
