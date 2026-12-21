"""Finish Blender stills: denoise, then a light film grade (contrast and saturation), as JPEGs.

The distro Blender build has no OpenImageDenoise, so Cycles renders come out noisy; OpenCV's non-local-means
denoiser cleans them up. Runs outside Blender:

    python3 tools/blender/finish_stills.py IN_DIR OUT_DIR [--strength 7] [--contrast 1.12] [--saturation 1.15]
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


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("src", type=Path)
    ap.add_argument("dst", type=Path)
    ap.add_argument("--strength", type=float, default=7.0)
    ap.add_argument("--contrast", type=float, default=1.12)
    ap.add_argument("--saturation", type=float, default=1.15)
    a = ap.parse_args()
    a.dst.mkdir(parents=True, exist_ok=True)
    for p in sorted(a.src.glob("*.png")):
        finish(p, a.dst / (p.stem + ".jpg"), a.strength, a.contrast, a.saturation)
        print("finished", p.name)


if __name__ == "__main__":
    main()
