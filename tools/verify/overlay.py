#!/usr/bin/env python3
"""Outer-silhouette IoU comparison between a rendered tower mask and a local hand-traced reference mask.

Aligns both masks by tower height (vertical bounding span) and base horizontal centerline, fills
interior lattice holes to evaluate the outer silhouette, computes IoU, and writes a colour-coded
overlay PNG to git-ignored docs/env-checks/local/.
"""
from __future__ import annotations

import argparse
from collections import deque
from pathlib import Path
import numpy as np
from PIL import Image


def fill_holes(mask: np.ndarray) -> np.ndarray:
    """Fill enclosed interior holes in a 2D boolean mask via border flood-fill."""
    h, w = mask.shape
    bg = np.zeros((h + 2, w + 2), dtype=bool)
    padded = np.zeros((h + 2, w + 2), dtype=bool)
    padded[1:-1, 1:-1] = mask
    q = deque([(0, 0)])
    bg[0, 0] = True
    while q:
        r, c = q.popleft()
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            nr, nc = r + dr, c + dc
            if 0 <= nr < h + 2 and 0 <= nc < w + 2 and not bg[nr, nc] and not padded[nr, nc]:
                bg[nr, nc] = True
                q.append((nr, nc))
    return ~bg[1:-1, 1:-1]


def normalize_mask(mask: np.ndarray, out_h: int = 512, out_w: int = 512) -> np.ndarray:
    """Scale and align mask so tower vertical span occupies 80% of out_h, centred horizontally."""
    ys, xs = np.nonzero(mask)
    if len(ys) == 0:
        return np.zeros((out_h, out_w), dtype=bool)
    y0, y1 = int(ys.min()), int(ys.max())
    x0, x1 = int(xs.min()), int(xs.max())
    crop = mask[y0 : y1 + 1, x0 : x1 + 1]
    ch, cw = crop.shape
    target_h = max(1, int(round(out_h * 0.80)))
    scale = target_h / ch
    target_w = max(1, min(out_w, int(round(cw * scale))))
    resized = np.array(
        Image.fromarray((crop.astype(np.uint8) * 255)).resize((target_w, target_h), Image.Resampling.NEAREST)
    ) > 127
    filled = fill_holes(resized)
    # Align horizontally by vertical tower trunk centerline (median X in 20%..60% height)
    # so projecting chopstick arms do not shift the tower shaft off-center.
    mid = filled[int(target_h * 0.20) : int(target_h * 0.60), :]
    _, mxs = np.nonzero(mid)
    cx = int(round(float(np.median(mxs)))) if len(mxs) else target_w // 2
    canvas = np.zeros((out_h, out_w), dtype=bool)
    oy = (out_h - target_h) // 2
    ox = out_w // 2 - cx
    src_x0 = max(0, -ox)
    dst_x0 = max(0, ox)
    copy_w = min(target_w - src_x0, out_w - dst_x0)
    if copy_w > 0:
        canvas[oy : oy + target_h, dst_x0 : dst_x0 + copy_w] = filled[:, src_x0 : src_x0 + copy_w]
    return canvas


def compute_silhouette_iou(render_mask: np.ndarray, ref_mask: np.ndarray) -> tuple[float, np.ndarray]:
    a = normalize_mask(render_mask)
    b = normalize_mask(ref_mask)
    inter = int(np.logical_and(a, b).sum())
    union = int(np.logical_or(a, b).sum())
    iou = (inter / union) if union > 0 else 0.0
    rgb = np.zeros((a.shape[0], a.shape[1], 3), dtype=np.uint8)
    rgb[np.logical_and(a, b)] = (40, 210, 90)     # overlap: green
    rgb[np.logical_and(a, ~b)] = (230, 70, 60)    # render only: red
    rgb[np.logical_and(~a, b)] = (60, 140, 240)   # ref only: blue
    return iou, rgb


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("render_mask", type=Path)
    ap.add_argument("ref_mask", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--threshold", type=float, default=0.85)
    args = ap.parse_args()

    r_arr = np.array(Image.open(args.render_mask).convert("L")) > 127
    f_arr = np.array(Image.open(args.ref_mask).convert("L")) > 127
    iou, overlay = compute_silhouette_iou(r_arr, f_arr)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(overlay).save(args.out)
    status = "PASS" if iou >= args.threshold else "FAIL"
    print(f"[{status}] outer-silhouette IoU = {iou:.4f} (threshold >= {args.threshold:.2f}) -> {args.out}")
    if iou < args.threshold:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
