"""Terrain mesh sampling & OBJ export helpers shared by build_levels.py, verify scripts, and tests.

Upgrades terrain mesh sampling from uniform 257x257 (15.75 m/vertex on a 4033 px tile) to a
513x513 pad-refined non-uniform grid (~2.5 m/vertex near the pads, ~11.5 m at the outer edges)
with exact UV mapping and Mac Scalability High memory safety (~18 MB GPU buffers per tile).
"""
from __future__ import annotations

import array
import json
import math
from pathlib import Path

DEFAULT_GRID_N = 513
PAD_REFINE_SIGMA_PX = 450.0
PAD_REFINE_FOCUS_WEIGHT = 3.5
# Sea-level plane elevation in NAVD88 metres matching the NOAA NGS CUSP hydro-conditioned waterline
STARBASE_SEA_ELEV_M = -0.95


def build_sample_axis(
    size: int,
    grid_n: int = DEFAULT_GRID_N,
    ref_idx: float | None = None,
    pad_refine: bool = True,
    sigma_px: float = PAD_REFINE_SIGMA_PX,
    focus_weight: float = PAD_REFINE_FOCUS_WEIGHT,
) -> list[int]:
    """Return grid_n strictly increasing pixel indices in [0, size - 1].

    When pad_refine=True and ref_idx is inside [0, size - 1], vertices are concentrated
    smoothly around ref_idx via a Gaussian density weight so pad/tower/shoreline zones get
    ~2.5 m spacing while total vertex count stays 513x513 (263k verts, 524k tris, ~18 MB GPU).
    """
    if grid_n < 2:
        raise ValueError(f"grid_n must be >= 2, got {grid_n}")
    if size < 2:
        raise ValueError(f"size must be >= 2, got {size}")
    if not pad_refine or ref_idx is None or not (0 <= ref_idx <= size - 1):
        step = (size - 1) / (grid_n - 1)
        return [min(size - 1, int(round(i * step))) for i in range(grid_n)]

    inv_2sig2 = 0.5 / (sigma_px * sigma_px)
    cdf = [0.0] * size
    acc = 0.0
    for i in range(size):
        d = i - ref_idx
        w = 1.0 + focus_weight * math.exp(-d * d * inv_2sig2)
        acc += w
        cdf[i] = acc
    total = cdf[-1]

    out: list[int] = [0]
    lo = 0
    for k in range(1, grid_n - 1):
        target = cdf[0] + (total - cdf[0]) * (k / (grid_n - 1))
        while lo < size - 2 and cdf[lo + 1] < target:
            lo += 1
        idx = lo + 1 if abs(cdf[lo + 1] - target) < abs(cdf[lo] - target) else lo
        idx = max(out[-1] + 1, min(size - (grid_n - k), idx))
        out.append(idx)
    out.append(size - 1)
    return out


def estimate_mesh_memory_mb(grid_n: int = DEFAULT_GRID_N, num_tiles: int = 1) -> dict:
    """Estimate Unreal StaticMesh GPU vertex+index buffer and 4K BC7 texture memory."""
    verts = grid_n * grid_n
    tris = 2 * (grid_n - 1) * (grid_n - 1)
    geom_mb = (verts * 28 + tris * 12) / (1024 * 1024)
    tex_bc7_mb = (4096 * 4096 * 1.0 * 1.333) / (1024 * 1024)
    return {
        "grid_n": grid_n,
        "vertices_per_tile": verts,
        "triangles_per_tile": tris,
        "geometry_mb_per_tile": round(geom_mb, 2),
        "ortho_texture_bc7_mb_per_tile": round(tex_bc7_mb, 2),
        "total_vram_mb": round((geom_mb + tex_bc7_mb) * num_tiles, 2),
        "num_tiles": num_tiles,
    }


def write_terrain_obj(
    tile_dir: Path,
    obj_path: Path,
    grid_n: int = DEFAULT_GRID_N,
    pad_refine: bool = True,
    world_offset_xy_cm: tuple[float, float] = (0.0, 0.0),
    world_offset_z_cm: float = 0.0,
) -> dict:
    """Sample heightmap.r16 onto a grid_n x grid_n (pad-refined) OBJ mesh with exact UE cm coords.

    Fixes the legacy ref_pixel [row, col] ordering and preserves exact ortho UVs via u = col/(size-1),
    v = 1 - row/(size-1) even under non-uniform pad-refined sampling.
    """
    meta = json.loads((tile_dir / "landscape.json").read_text(encoding="utf-8"))
    size = int(meta["size_px"])
    pixel_m = float(meta["pixel_m"])
    z_scale = float(meta["ue_import"]["scale_z_percent"])
    loc_z_cm = float(meta["ue_import"]["location_z_cm"])
    # build_terrain.py writes ref_pixel as [row, col]
    ref_row, ref_col = meta.get("ref_pixel", [size // 2, size // 2])

    rows = build_sample_axis(size, grid_n=grid_n, ref_idx=float(ref_row), pad_refine=pad_refine)
    cols = build_sample_axis(size, grid_n=grid_n, ref_idx=float(ref_col), pad_refine=pad_refine)

    raw = array.array("H")
    raw.frombytes((tile_dir / "heightmap.r16").read_bytes())

    ox_cm, oy_cm = world_offset_xy_cm
    denom = float(size - 1)
    with open(obj_path, "w", encoding="utf-8") as f:
        f.write(f"# StarshipLanding terrain {meta['id']} ({grid_n}x{grid_n}, pad_refine={pad_refine})\n")
        for row in rows:
            y_cm = (row - ref_row) * pixel_m * 100.0 + oy_cm
            for col in cols:
                x_cm = (col - ref_col) * pixel_m * 100.0 + ox_cm
                u16 = raw[row * size + col]
                z_cm = (u16 - 32768.0) / 128.0 * z_scale + loc_z_cm + world_offset_z_cm
                f.write(f"v {x_cm:.2f} {y_cm:.2f} {z_cm:.2f}\n")
        for row in rows:
            v = 1.0 - row / denom
            for col in cols:
                u = col / denom
                f.write(f"vt {u:.6f} {v:.6f}\n")
        for r in range(grid_n - 1):
            row0 = r * grid_n + 1
            row1 = (r + 1) * grid_n + 1
            for c in range(grid_n - 1):
                i00 = row0 + c
                i10 = i00 + 1
                i01 = row1 + c
                i11 = i01 + 1
                f.write(f"f {i00}/{i00} {i10}/{i10} {i11}/{i11}\n")
                f.write(f"f {i00}/{i00} {i11}/{i11} {i01}/{i01}\n")

    meta["mesh_sampling"] = {
        "grid_n": grid_n,
        "pad_refine": pad_refine,
        "min_spacing_m": round(min(cols[i + 1] - cols[i] for i in range(grid_n - 1)) * pixel_m, 2),
        "max_spacing_m": round(max(cols[i + 1] - cols[i] for i in range(grid_n - 1)) * pixel_m, 2),
    }
    return meta
