"""Continuous 3D kit-GLB aerial preview renderer for GitHub issue #43.

Loads the real built Starbase kit GLBs from unreal/ExternalMedia/kit/ and the single
zero-cut camera/state timeline from unreal/StarshipLanding/Content/Data/AerialSequence_Starbase.json,
rendering a continuous 1280x720 30 fps H.264 yuv420p preview video covering all 7 steps:
  1. Rollout Transport (Gigabay / Production Site -> TX 4 -> Pad 2)
  2. Booster Lift onto Pad 2 OLM with Tower B chopsticks
  3. Booster Static Fire with Pad 2 water deluge & twin flame-trench steam
  4. Ship Stacking onto Booster with Tower B chopsticks
  5. Full Stack Launch with #26-grounded 33-Raptor methalox plume + deluge steam
  6. Booster Re-entry & Gulf of Mexico ocean splashdown in animated waves
  7. Ship Plasma-Sheath Re-entry, belly-flop flip, landing burn & Tower B chopstick catch

Usage:
  python tools/verify/render_aerial_preview.py \
      --out /Volumes/backuphome/starship/refs/video/previews/issue43_full_aerial_launch_to_landing.mp4
"""
from __future__ import annotations

import argparse
import json
import math
import struct
import subprocess
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

REPO = Path(__file__).resolve().parents[2]
SEQ_JSON = REPO / "unreal/StarshipLanding/Content/Data/AerialSequence_Starbase.json"
KIT_DIMS_JSON = REPO / "unreal/StarshipLanding/Content/Data/Kit/kit_dims.json"
KIT_DIR = REPO / "unreal/ExternalMedia/kit"
FFMPEG = "/opt/homebrew/bin/ffmpeg"

# Starbase world coordinates (+X east, +Y south, +Z up; metres)
PAD_B = np.array([-363.97, -73.18, 0.0], dtype=np.float64)
TOWER_B = np.array([-365.32, -108.36, 0.0], dtype=np.float64)
PROD_ANCHOR = np.array([-3300.73, 1156.05, 0.0], dtype=np.float64)
SPLASHDOWN_M = np.array([1350.0, -180.0, 0.0], dtype=np.float64)
SHORELINE_X = 500.0


def load_glb_triangles(path: Path, decimate: int = 1) -> tuple[np.ndarray, np.ndarray]:
    """Load glTF 2.0 GLB into world-axis triangles (N, 3, 3) and base RGB colors (N, 3) in [0..255].
    Converts glTF (x, y_up, z_south) -> Starbase local (x_east, y_south, z_up).
    """
    data = path.read_bytes()
    jlen = struct.unpack_from("<I", data, 12)[0]
    gltf = json.loads(data[20 : 20 + jlen].decode("utf-8"))
    bin_off = 20 + jlen + 8
    bin_data = data[bin_off:]

    accessors = gltf["accessors"]
    bvs = gltf["bufferViews"]
    materials = gltf.get("materials", [])

    def read_acc(idx: int) -> np.ndarray:
        acc = accessors[idx]
        bv = bvs[acc["bufferView"]]
        offset = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
        ctype = acc["componentType"]
        dtype = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}[ctype]
        ncomp = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[acc["type"]]
        arr = np.frombuffer(bin_data, dtype=dtype, count=acc["count"] * ncomp, offset=offset)
        return arr.reshape(acc["count"], ncomp) if ncomp > 1 else arr

    tris_list = []
    cols_list = []
    for mesh in gltf.get("meshes", []):
        for prim in mesh.get("primitives", []):
            pos_gltf = read_acc(prim["attributes"]["POSITION"]).astype(np.float64)
            # glTF (x, y_up, z_south) -> Starbase (x_east, y_south, z_up)
            pos = np.stack([pos_gltf[:, 0], pos_gltf[:, 2], pos_gltf[:, 1]], axis=1)
            if "indices" in prim:
                idx = read_acc(prim["indices"]).astype(np.int64)
                tri_idx = idx.reshape(-1, 3)
            else:
                tri_idx = np.arange(len(pos), dtype=np.int64).reshape(-1, 3)
            if decimate > 1 and len(tri_idx) > decimate * 4:
                tri_idx = tri_idx[::decimate]
            tris = pos[tri_idx]

            mat_idx = prim.get("material", None)
            rgb = np.array([185.0, 190.0, 198.0], dtype=np.float64)
            if mat_idx is not None and mat_idx < len(materials):
                pbr = materials[mat_idx].get("pbrMetallicRoughness", {})
                bcf = pbr.get("baseColorFactor", [0.72, 0.74, 0.78, 1.0])
                rgb = np.array([bcf[0] * 255.0, bcf[1] * 255.0, bcf[2] * 255.0], dtype=np.float64)
            cols = np.broadcast_to(rgb, (len(tris), 3)).copy()
            tris_list.append(tris)
            cols_list.append(cols)

    if not tris_list:
        return np.zeros((0, 3, 3), dtype=np.float64), np.zeros((0, 3), dtype=np.float64)
    return np.concatenate(tris_list, axis=0), np.concatenate(cols_list, axis=0)


def transform_tris(tris: np.ndarray, pos: np.ndarray, yaw_deg: float = 0.0, pitch_deg: float = 0.0) -> np.ndarray:
    if len(tris) == 0:
        return tris
    pts = tris.reshape(-1, 3).copy()
    if abs(pitch_deg) > 1e-4:
        rp = math.radians(pitch_deg)
        cp, sp = math.cos(rp), math.sin(rp)
        # Pitch around Y axis (tilts +Z nose toward +X east)
        x = pts[:, 0] * cp + pts[:, 2] * sp
        z = -pts[:, 0] * sp + pts[:, 2] * cp
        pts[:, 0], pts[:, 2] = x, z
    if abs(yaw_deg) > 1e-4:
        ry = math.radians(yaw_deg)
        cy, sy = math.cos(ry), math.sin(ry)
        x = pts[:, 0] * cy - pts[:, 1] * sy
        y = pts[:, 0] * sy + pts[:, 1] * cy
        pts[:, 0], pts[:, 1] = x, y
    pts += pos
    return pts.reshape(-1, 3, 3)


def make_cylinder_tris(radius: float, z0: float, z1: float, segs: int, color: tuple[int, int, int], dark_half: bool = False) -> tuple[np.ndarray, np.ndarray]:
    angles = np.linspace(0.0, 2.0 * math.pi, segs + 1)
    tris = []
    cols = []
    for i in range(segs):
        a0, a1 = angles[i], angles[i + 1]
        p00 = [radius * math.cos(a0), radius * math.sin(a0), z0]
        p10 = [radius * math.cos(a1), radius * math.sin(a1), z0]
        p11 = [radius * math.cos(a1), radius * math.sin(a1), z1]
        p01 = [radius * math.cos(a0), radius * math.sin(a0), z1]
        c = (32, 34, 38) if (dark_half and math.cos(0.5 * (a0 + a1)) > 0.0) else color
        tris.append([p00, p10, p11])
        tris.append([p00, p11, p01])
        cols.append(c)
        cols.append(c)
    return np.array(tris, dtype=np.float64), np.array(cols, dtype=np.float64)


def make_cone_tris(radius: float, z0: float, z1: float, segs: int, color: tuple[int, int, int], dark_half: bool = False) -> tuple[np.ndarray, np.ndarray]:
    angles = np.linspace(0.0, 2.0 * math.pi, segs + 1)
    tip = [0.0, 0.0, z1]
    tris, cols = [], []
    for i in range(segs):
        a0, a1 = angles[i], angles[i + 1]
        p0 = [radius * math.cos(a0), radius * math.sin(a0), z0]
        p1 = [radius * math.cos(a1), radius * math.sin(a1), z0]
        c = (32, 34, 38) if (dark_half and math.cos(0.5 * (a0 + a1)) > 0.0) else color
        tris.append([p0, p1, tip])
        cols.append(c)
    return np.array(tris, dtype=np.float64), np.array(cols, dtype=np.float64)


def make_box_tris(x0, x1, y0, y1, z0, z1, color: tuple[int, int, int]) -> tuple[np.ndarray, np.ndarray]:
    v = np.array([
        [x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0],
        [x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1],
    ], dtype=np.float64)
    idx = [
        (0, 1, 2), (0, 2, 3), (4, 6, 5), (4, 7, 6),
        (0, 4, 5), (0, 5, 1), (1, 5, 6), (1, 6, 2),
        (2, 6, 7), (2, 7, 3), (3, 7, 4), (3, 4, 0),
    ]
    tris = np.array([[v[a], v[b], v[c]] for a, b, c in idx], dtype=np.float64)
    cols = np.broadcast_to(np.array(color, dtype=np.float64), (len(tris), 3)).copy()
    return tris, cols


def build_booster_mesh() -> tuple[np.ndarray, np.ndarray]:
    # Super Heavy Booster: 71.0 m tall, 9.0 m diameter (observed)
    parts = [
        make_cylinder_tris(4.5, 0.0, 3.2, 12, (48, 50, 56)),          # 33-Raptor engine skirt
        make_cylinder_tris(4.5, 3.2, 66.5, 12, (208, 214, 222)),      # stainless steel tank
        make_cylinder_tris(4.55, 66.5, 71.0, 12, (36, 38, 44)),       # vented hot-stage ring
        # 4 grid fins
        make_box_tris(4.4, 7.2, -1.2, 1.2, 63.0, 65.5, (55, 58, 64)),
        make_box_tris(-7.2, -4.4, -1.2, 1.2, 63.0, 65.5, (55, 58, 64)),
        make_box_tris(-1.2, 1.2, 4.4, 7.2, 63.0, 65.5, (55, 58, 64)),
        make_box_tris(-1.2, 1.2, -7.2, -4.4, 63.0, 65.5, (55, 58, 64)),
    ]
    return np.concatenate([p[0] for p in parts]), np.concatenate([p[1] for p in parts])


def build_ship_mesh() -> tuple[np.ndarray, np.ndarray]:
    # Starship Upper Stage: 50.3 m tall, 9.0 m diameter, black TPS windward belly (observed)
    parts = [
        make_cylinder_tris(4.5, 0.0, 35.5, 12, (216, 222, 230), dark_half=True),
        make_cone_tris(4.5, 35.5, 50.3, 12, (216, 222, 230), dark_half=True),
        # Aft flaps
        make_box_tris(-1.0, 1.0, 4.3, 9.2, 1.5, 13.5, (42, 44, 50)),
        make_box_tris(-1.0, 1.0, -9.2, -4.3, 1.5, 13.5, (42, 44, 50)),
        # Forward flaps
        make_box_tris(-0.8, 0.8, 3.0, 6.8, 35.0, 43.5, (42, 44, 50)),
        make_box_tris(-0.8, 0.8, -6.8, -3.0, 35.0, 43.5, (42, 44, 50)),
    ]
    return np.concatenate([p[0] for p in parts]), np.concatenate([p[1] for p in parts])


def eval_catmull_rom(p0, p1, p2, p3, u: float) -> np.ndarray:
    u2 = u * u
    u3 = u2 * u
    return 0.5 * (
        (2.0 * p1)
        + (-p0 + p2) * u
        + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * u2
        + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * u3
    )


def sample_camera(spec: dict, t_s: float) -> tuple[np.ndarray, np.ndarray, float]:
    kfs = spec["camera_keyframes"]
    t = max(0.0, min(float(spec["total_duration_s"]), float(t_s)))
    seg = 0
    for i in range(len(kfs) - 1):
        if kfs[i]["t_s"] <= t <= kfs[i + 1]["t_s"]:
            seg = i
            break
        if t > kfs[i + 1]["t_s"]:
            seg = i
    i0 = max(0, seg - 1)
    i1 = seg
    i2 = min(len(kfs) - 1, seg + 1)
    i3 = min(len(kfs) - 1, seg + 2)
    span = max(1e-6, kfs[i2]["t_s"] - kfs[i1]["t_s"])
    u = max(0.0, min(1.0, (t - kfs[i1]["t_s"]) / span))
    pos = eval_catmull_rom(
        np.array(kfs[i0]["pos_m"], dtype=np.float64),
        np.array(kfs[i1]["pos_m"], dtype=np.float64),
        np.array(kfs[i2]["pos_m"], dtype=np.float64),
        np.array(kfs[i3]["pos_m"], dtype=np.float64),
        u,
    )
    look = eval_catmull_rom(
        np.array(kfs[i0]["look_m"], dtype=np.float64),
        np.array(kfs[i1]["look_m"], dtype=np.float64),
        np.array(kfs[i2]["look_m"], dtype=np.float64),
        np.array(kfs[i3]["look_m"], dtype=np.float64),
        u,
    )
    fov = kfs[i1]["fov_deg"] + (kfs[i2]["fov_deg"] - kfs[i1]["fov_deg"]) * u
    return pos, look, float(fov)


def build_polyline(waypoints: list[list[float]]) -> tuple[np.ndarray, np.ndarray]:
    pts = np.array(waypoints, dtype=np.float64)
    diffs = np.diff(pts, axis=0)
    lens = np.linalg.norm(diffs, axis=1)
    cum = np.concatenate([[0.0], np.cumsum(lens)])
    return pts, cum


def eval_polyline(pts: np.ndarray, cum: np.ndarray, progress: float) -> tuple[np.ndarray, float]:
    p = max(0.0, min(1.0, progress))
    dist = p * cum[-1]
    idx = int(np.searchsorted(cum, dist, side="right") - 1)
    idx = max(0, min(len(pts) - 2, idx))
    seg_len = max(1e-6, cum[idx + 1] - cum[idx])
    u = (dist - cum[idx]) / seg_len
    pos = pts[idx] * (1.0 - u) + pts[idx + 1] * u
    d = pts[idx + 1] - pts[idx]
    yaw_deg = math.degrees(math.atan2(d[1], d[0]))
    return pos, yaw_deg


class CameraBasis:
    def __init__(self, pos: np.ndarray, look: np.ndarray, fov_deg: float, w: int, h: int):
        self.pos = pos
        self.w = w
        self.h = h
        fwd = look - pos
        fwd = fwd / max(1e-6, np.linalg.norm(fwd))
        world_up = np.array([0.0, 0.0, 1.0], dtype=np.float64)
        right = np.cross(fwd, world_up)
        rn = np.linalg.norm(right)
        right = right / rn if rn > 1e-6 else np.array([1.0, 0.0, 0.0])
        up = np.cross(right, fwd)
        self.fwd = fwd
        self.right = right
        self.up = up
        self.focal = (0.5 * w) / math.tan(math.radians(fov_deg * 0.5))

    def project_point(self, pt: np.ndarray) -> tuple[float, float, float] | None:
        d = pt - self.pos
        z = float(np.dot(d, self.fwd))
        if z <= 2.0:
            return None
        x = float(np.dot(d, self.right))
        y = float(np.dot(d, self.up))
        u = 0.5 * self.w + (x / z) * self.focal
        v = 0.5 * self.h - (y / z) * self.focal
        return (u, v, z)

    def project_tris(self, tris: np.ndarray, cols: np.ndarray, sun_dir: np.ndarray) -> list[tuple[float, list[tuple[float, float]], tuple[int, int, int]]]:
        if len(tris) == 0:
            return []
        rel = tris - self.pos
        # Transform to camera space: (N, 3)
        cx = np.einsum("ijk,k->ij", rel, self.right)
        cy = np.einsum("ijk,k->ij", rel, self.up)
        cz = np.einsum("ijk,k->ij", rel, self.fwd)

        # Keep triangles fully in front of near plane and within 4800 m
        valid = (cz.min(axis=1) > 4.0) & (cz.max(axis=1) < 5200.0)
        if not np.any(valid):
            return []
        tris_v = tris[valid]
        cols_v = cols[valid]
        cx, cy, cz = cx[valid], cy[valid], cz[valid]

        u = 0.5 * self.w + (cx / cz) * self.focal
        v = 0.5 * self.h - (cy / cz) * self.focal

        # Frustum cull in screen space
        in_screen = (
            (u.max(axis=1) >= -40) & (u.min(axis=1) <= self.w + 40) &
            (v.max(axis=1) >= -40) & (v.min(axis=1) <= self.h + 40)
        )
        if not np.any(in_screen):
            return []
        tris_v = tris_v[in_screen]
        cols_v = cols_v[in_screen]
        u, v, cz = u[in_screen], v[in_screen], cz[in_screen]

        # Flat shading with sun + sky ambient + atmospheric haze
        e1 = tris_v[:, 1] - tris_v[:, 0]
        e2 = tris_v[:, 2] - tris_v[:, 0]
        normals = np.cross(e1, e2)
        nlen = np.linalg.norm(normals, axis=1, keepdims=True)
        normals = normals / np.maximum(nlen, 1e-6)
        ndotl = np.abs(np.einsum("ij,j->i", normals, sun_dir))
        shade = 0.42 + 0.58 * ndotl
        depth = cz.mean(axis=1)
        haze = np.clip((depth - 450.0) / 3600.0, 0.0, 0.65)
        sky_col = np.array([175.0, 205.0, 232.0], dtype=np.float64)
        lit = cols_v * shade[:, None]
        final_col = lit * (1.0 - haze[:, None]) + sky_col * haze[:, None]
        final_col = np.clip(final_col, 0, 255).astype(np.uint8)

        order = np.argsort(-depth)
        out = []
        for i in order:
            c = final_col[i]
            poly = [(float(u[i, 0]), float(v[i, 0])), (float(u[i, 1]), float(v[i, 1])), (float(u[i, 2]), float(v[i, 2]))]
            out.append((float(depth[i]), poly, (int(c[0]), int(c[1]), int(c[2]))))
        return out


def build_static_scene(dims: dict) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Load real built Starbase kit GLBs + coastal ground/beach tiles."""
    tris_all, cols_all = [], []

    def add_glb(filename: str, world_pos: np.ndarray, yaw_deg: float = 0.0, decimate: int = 1):
        p = KIT_DIR / filename
        if not p.exists():
            return
        t, c = load_glb_triangles(p, decimate=decimate)
        t = transform_tris(t, world_pos, yaw_deg=yaw_deg)
        tris_all.append(t)
        cols_all.append(c)

    # 1. Production site (Gigabay, Mega Bays 1 & 2, Starfactory)
    add_glb("SM_ProductionSite_Starbase.glb", PROD_ANCHOR, decimate=1)
    # 2. Rollout corridor (continuous OSM TX 4 / Boca Chica Blvd)
    add_glb("SM_RolloutCorridor_Starbase.glb", np.array([0.0, 0.0, 0.0]), decimate=1)
    # 3. Tank farm & deluge farm (decimated slightly for fast per-frame rendering)
    add_glb("SM_TankFarm_Starbase.glb", np.array([-260.0, -40.0, 0.0]), decimate=4)
    add_glb("SM_DelugeFarm_Starbase.glb", np.array([-315.0, -140.0, 0.0]), decimate=3)
    # 4. Pad 2 (OLP-2) mount and pad structures
    add_glb("SM_OLM_PadB.glb", PAD_B, decimate=2)
    add_glb("SM_Pad2_Structures.glb", PAD_B, decimate=1)
    # 5. Tower B (8 truss sections * 16.1 m + 12.9 m crown = 141.7 m + base)
    truss_t, truss_c = load_glb_triangles(KIT_DIR / "SM_TrussSection.glb", decimate=2)
    for k in range(8):
        tris_all.append(transform_tris(truss_t, TOWER_B + np.array([0.0, 0.0, k * 16.1]), yaw_deg=90.0))
        cols_all.append(truss_c)
    add_glb("SM_TowerCrown.glb", TOWER_B + np.array([0.0, 0.0, 8 * 16.1]), yaw_deg=90.0, decimate=1)

    # 6. Boca Chica coastal flats & sandy beach strip (x = -4000..+500 m)
    def add_quad(x0, x1, y0, y1, z, col):
        q = np.array([
            [[x0, y0, z], [x1, y0, z], [x1, y1, z]],
            [[x0, y0, z], [x1, y1, z], [x0, y1, z]],
        ], dtype=np.float64)
        c = np.array([col, col], dtype=np.float64)
        tris_all.append(q)
        cols_all.append(c)

    # Subdivided ground tiles so painter's algorithm sorts cleanly
    xs_land = np.linspace(-3900.0, 440.0, 12)
    ys_land = np.linspace(-1000.0, 1700.0, 8)
    for ix in range(len(xs_land) - 1):
        for iy in range(len(ys_land) - 1):
            col = (146, 138, 114) if (ix + iy) % 2 == 0 else (138, 132, 108)
            add_quad(xs_land[ix], xs_land[ix + 1], ys_land[iy], ys_land[iy + 1], -3.0, col)
    # Sandy Boca Chica Beach shoreline (x = 440..515 m)
    for iy in range(len(ys_land) - 1):
        add_quad(440.0, 515.0, ys_land[iy], ys_land[iy + 1], -2.6, (214, 198, 162))

    return (
        np.concatenate(tris_all, axis=0),
        np.concatenate(cols_all, axis=0),
        *load_glb_triangles(KIT_DIR / "SM_SPMT_Booster.glb", decimate=3),
    )


def build_animated_ocean_tris(t_s: float) -> tuple[np.ndarray, np.ndarray]:
    """Animated 3D Gulf of Mexico waves east of Boca Chica Beach (x = 515..2600 m)."""
    xs = np.linspace(515.0, 2500.0, 18)
    ys = np.linspace(-950.0, 850.0, 14)
    X, Y = np.meshgrid(xs, ys)
    Z = (
        2.2 * np.sin(0.045 * X + 0.025 * Y - 2.6 * t_s)
        + 0.7 * np.cos(0.08 * Y - 0.03 * X + 1.9 * t_s)
        - 0.3
    )
    tris = []
    cols = []
    ny, nx = X.shape
    for j in range(ny - 1):
        for i in range(nx - 1):
            p00 = [X[j, i], Y[j, i], Z[j, i]]
            p10 = [X[j, i + 1], Y[j, i + 1], Z[j, i + 1]]
            p11 = [X[j + 1, i + 1], Y[j + 1, i + 1], Z[j + 1, i + 1]]
            p01 = [X[j + 1, i], Y[j + 1, i], Z[j + 1, i]]
            crest = 0.25 * (Z[j, i] + Z[j, i + 1] + Z[j + 1, i + 1] + Z[j + 1, i])
            # Shallow turquoise surf near beach transitioning to deep Gulf blue
            shore_t = max(0.0, min(1.0, (X[j, i] - 515.0) / 380.0))
            foam = max(0.0, (crest - 0.35) * 85.0)
            r = int(min(255, 36 * (1 - shore_t) + 18 * shore_t + foam))
            g = int(min(255, 118 * (1 - shore_t) + 66 * shore_t + foam))
            b = int(min(255, 148 * (1 - shore_t) + 114 * shore_t + foam))
            tris.append([p00, p10, p11])
            tris.append([p00, p11, p01])
            cols.append((r, g, b))
            cols.append((r, g, b))
    return np.array(tris, dtype=np.float64), np.array(cols, dtype=np.float64)


def draw_sky_background(w: int, h: int, pitch_rad: float) -> Image.Image:
    # Vertical gradient sky from deep zenith blue to warm Gulf coastal horizon
    horizon_y = int(np.clip(h * (0.50 + 0.85 * math.sin(pitch_rad)), -h * 0.4, h * 1.3))
    yy = np.linspace(0.0, 1.0, h)[:, None]
    sky_top = np.array([42.0, 88.0, 152.0])
    sky_mid = np.array([124.0, 174.0, 218.0])
    sky_hor = np.array([218.0, 224.0, 228.0])
    ocean_bg = np.array([28.0, 74.0, 116.0])

    hy = max(1, min(h - 1, horizon_y))
    arr = np.zeros((h, w, 3), dtype=np.uint8)
    for y in range(h):
        if y <= hy:
            t = y / float(max(1, hy))
            col = sky_top * (1 - t) + sky_mid * t if t < 0.65 else sky_mid * (1 - (t - 0.65) / 0.35) + sky_hor * ((t - 0.65) / 0.35)
        else:
            t = min(1.0, (y - hy) / float(max(1, h - hy)))
            col = sky_hor * (1 - t) + ocean_bg * t
        arr[y, :, :] = col.astype(np.uint8)
    return Image.fromarray(arr, mode="RGB")


def draw_raptor_plume_vfx(vfx_draw: ImageDraw.ImageDraw, cam: CameraBasis, nozzle_world: np.ndarray, length_m: float, radius_m: float, intensity: float, t_s: float):
    """#26-grounded 33-Raptor methalox plume: violet-lavender sheath + white-gold core + Mach diamonds."""
    if intensity <= 0.02:
        return
    p_top = cam.project_point(nozzle_world)
    p_bot = cam.project_point(nozzle_world + np.array([0.0, 0.0, -length_m]))
    if p_top is None or p_bot is None:
        return
    u0, v0, z0 = p_top
    u1, v1, z1 = p_bot
    rad_px = max(4.0, (radius_m / max(15.0, z0)) * cam.focal)
    flicker = 0.92 + 0.08 * math.sin(t_s * 42.0)

    # Outer violet-lavender methalox sheath (#8E7CF8 from Flight 13/Holy Grail refs)
    poly_outer = [
        (u0 - rad_px * 1.15, v0),
        (u0 + rad_px * 1.15, v0),
        (u1 + rad_px * 0.45 * flicker, v1),
        (u1 - rad_px * 0.45 * flicker, v1),
    ]
    vfx_draw.polygon(poly_outer, fill=(142, 124, 248, int(175 * intensity)))

    # Warm amber mid-plume
    poly_mid = [
        (u0 - rad_px * 0.78, v0),
        (u0 + rad_px * 0.78, v0),
        (u1 + rad_px * 0.22, v0 + (v1 - v0) * 0.78),
        (u1 - rad_px * 0.22, v0 + (v1 - v0) * 0.78),
    ]
    vfx_draw.polygon(poly_mid, fill=(255, 198, 118, int(215 * intensity)))

    # Blazing white-gold core + Mach diamonds
    poly_core = [
        (u0 - rad_px * 0.46, v0),
        (u0 + rad_px * 0.46, v0),
        (u1, v0 + (v1 - v0) * 0.52),
    ]
    vfx_draw.polygon(poly_core, fill=(255, 248, 224, int(245 * intensity)))

    for k in range(1, 5):
        frac = k * 0.16
        du = u0 + (u1 - u0) * frac
        dv = v0 + (v1 - v0) * frac
        dr = rad_px * (0.42 - k * 0.06)
        vfx_draw.ellipse([du - dr, dv - dr * 1.4, du + dr, dv + dr * 1.4], fill=(255, 232, 175, int(230 * intensity)))


def draw_deluge_steam_vfx(vfx_draw: ImageDraw.ImageDraw, cam: CameraBasis, pad_pos: np.ndarray, intensity: float, t_s: float):
    """#26-grounded bilateral Pad 2 flame-trench deluge steam clouds with warm inner bounce."""
    if intensity <= 0.02:
        return
    # Twin trench plumes erupting +Y and -Y plus radial apron steam
    for side in (-1.0, 1.0):
        for k in range(6):
            dist = 14.0 + k * 14.0 + 4.0 * math.sin(t_s * 3.5 + k)
            alt = 8.0 + k * 7.5 + 3.0 * math.cos(t_s * 2.8 + k * 1.3)
            wpt = pad_pos + np.array([side * (k * 3.0), side * dist, alt])
            proj = cam.project_point(wpt)
            if proj is None:
                continue
            u, v, z = proj
            r_px = max(8.0, ((16.0 + k * 5.0) / max(20.0, z)) * cam.focal)
            alpha = int(min(220, (195 - k * 20) * intensity))
            # Cream-white steam (#EAE4D8) with warm orange-gold inner glow near OLM
            col = (255, 196, 128, alpha) if k < 2 else (238, 232, 222, alpha)
            vfx_draw.ellipse([u - r_px * 1.25, v - r_px * 0.85, u + r_px * 1.25, v + r_px * 0.85], fill=col)


def draw_ocean_splashdown_vfx(vfx_draw: ImageDraw.ImageDraw, cam: CameraBasis, splash_pos: np.ndarray, post_impact: float, t_s: float):
    """Gulf of Mexico booster ocean splashdown: towering water-spray column & expanding foam rings."""
    if post_impact <= 0.0:
        return
    # Expanding concentric white foam rings on ocean surface
    for ring_idx in range(3):
        rad_m = 10.0 + (52.0 * post_impact) * (1.0 - ring_idx * 0.25)
        pts2d = []
        for a in np.linspace(0, 2 * math.pi, 24, endpoint=False):
            p = cam.project_point(splash_pos + np.array([rad_m * math.cos(a), rad_m * math.sin(a), 0.5]))
            if p is not None:
                pts2d.append((p[0], p[1]))
        if len(pts2d) >= 6:
            alpha = int(max(30, (215 - ring_idx * 50) * (1.0 - 0.45 * post_impact)))
            vfx_draw.polygon(pts2d, outline=(240, 248, 255, alpha), fill=(215, 236, 248, alpha // 3))

    # Towering spray & mist column
    spray_h = 44.0 * math.sin(min(1.0, post_impact * 1.25) * math.pi * 0.75)
    for k in range(7):
        frac = k / 6.0
        ang = k * 1.1 + t_s * 2.0
        off = np.array([math.cos(ang) * (4.0 + frac * 12.0), math.sin(ang) * (4.0 + frac * 12.0), frac * spray_h])
        p = cam.project_point(splash_pos + off)
        if p is None:
            continue
        u, v, z = p
        r_px = max(6.0, ((11.0 + frac * 9.0) / max(20.0, z)) * cam.focal)
        alpha = int(max(20, 210 * (1.0 - 0.55 * post_impact) * (1.0 - 0.35 * frac)))
        vfx_draw.ellipse([u - r_px, v - r_px * 1.1, u + r_px, v + r_px * 1.1], fill=(236, 246, 255, alpha))


def draw_plasma_sheath_vfx(vfx_draw: ImageDraw.ImageDraw, cam: CameraBasis, ship_pos: np.ndarray, pitch_deg: float, intensity: float, t_s: float):
    """Ship re-entry ionized plasma sheath: magenta-violet shock layer + white-pink stagnation glow + amber wake."""
    if intensity <= 0.02:
        return
    rp = math.radians(pitch_deg)
    axis = np.array([math.sin(rp), 0.0, math.cos(rp)], dtype=np.float64)
    # Windward belly normal points downward/forward
    windward = np.array([math.cos(rp), 0.0, -math.sin(rp)], dtype=np.float64)
    # Trailing wake behind ship
    wake_dir = np.array([0.85, -0.15, 0.50], dtype=np.float64)

    for k in range(8):
        frac = k / 7.0
        wpt = ship_pos + axis * (frac * 52.0) + windward * 3.5
        p = cam.project_point(wpt)
        if p is None:
            continue
        u, v, z = p
        r_px = max(7.0, ((11.5 - 3.5 * abs(frac - 0.5)) / max(20.0, z)) * cam.focal)
        pulse = 0.90 + 0.10 * math.sin(t_s * 24.0 + k)
        # Outer magenta-violet ionized shock layer (#D85CF0)
        vfx_draw.ellipse(
            [u - r_px * 1.45 * pulse, v - r_px * 1.15 * pulse, u + r_px * 1.45 * pulse, v + r_px * 1.15 * pulse],
            fill=(216, 92, 240, int(170 * intensity)),
        )
        # Inner hot white-pink windward stagnation glow (#FFF0F8)
        vfx_draw.ellipse(
            [u - r_px * 0.65, v - r_px * 0.55, u + r_px * 0.65, v + r_px * 0.55],
            fill=(255, 232, 248, int(235 * intensity)),
        )

    # Trailing ionized amber-magenta wake
    for k in range(1, 6):
        wpt = ship_pos + axis * 24.0 + wake_dir * (k * 18.0)
        p = cam.project_point(wpt)
        if p is None:
            continue
        u, v, z = p
        r_px = max(5.0, ((13.0 + k * 4.5) / max(20.0, z)) * cam.focal)
        alpha = int(max(15, (145 - k * 24) * intensity))
        col = (255, 148, 68, alpha) if k > 2 else (216, 108, 242, alpha)
        vfx_draw.ellipse([u - r_px * 1.5, v - r_px * 0.75, u + r_px * 1.5, v + r_px * 0.75], fill=col)


def draw_hud(img: Image.Image, spec: dict, t_s: float, cam_pos: np.ndarray):
    draw = ImageDraw.Draw(img, "RGBA")
    w, h = img.size
    steps = spec["steps"]
    cur_step = steps[-1]
    for st in steps:
        if st["start_s"] <= t_s <= st["end_s"]:
            cur_step = st
            break

    try:
        font_title = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 22)
        font_sub = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 14)
    except Exception:
        font_title = ImageFont.load_default()
        font_sub = ImageFont.load_default()

    # Top-left translucent broadcast pill
    draw.rounded_rectangle([20, 18, 845, 92], radius=10, fill=(10, 14, 22, 182), outline=(255, 255, 255, 55), width=1)
    draw.text((34, 26), cur_step["label"], fill=(248, 250, 255, 255), font=font_title)
    tc = cur_step["time_compression"]
    sub = (
        f"T+{t_s:05.2f}s / {spec['total_duration_s']:.1f}s   |   "
        f"CONTINUOUS AERIAL CAMERA (0 CUTS)   |   "
        f"ALT {cam_pos[2]:.0f}m   |   "
        f"TIME: {tc['factor']:.1f}x ({tc['provenance']})"
    )
    draw.text((34, 60), sub, fill=(185, 212, 240, 240), font=font_sub)

    # Bottom 7-step progress bar
    bar_y = h - 22
    bar_x0, bar_x1 = 24, w - 24
    draw.rounded_rectangle([bar_x0, bar_y, bar_x1, bar_y + 8], radius=4, fill=(15, 20, 30, 175))
    prog = max(0.0, min(1.0, t_s / float(spec["total_duration_s"])))
    fill_x = bar_x0 + int((bar_x1 - bar_x0) * prog)
    draw.rounded_rectangle([bar_x0, bar_y, max(bar_x0 + 6, fill_x), bar_y + 8], radius=4, fill=(96, 176, 255, 235))
    for st in steps[1:]:
        sx = bar_x0 + int((bar_x1 - bar_x0) * (st["start_s"] / float(spec["total_duration_s"])))
        draw.line([(sx, bar_y - 2), (sx, bar_y + 10)], fill=(255, 255, 255, 160), width=1)


def render_video(out_path: Path, keyframes_dir: Path | None = None) -> None:
    t0 = time.time()
    spec = json.loads(SEQ_JSON.read_text())
    dims = json.loads(KIT_DIMS_JSON.read_text())

    w, h = spec["resolution"]
    fps = int(spec["fps"])
    total_s = float(spec["total_duration_s"])
    total_frames = int(round(total_s * fps))

    # Build static scene from real built kit GLBs
    static_tris, static_cols, spmt_b_t, spmt_b_c = build_static_scene(dims)
    spmt_s_t, spmt_s_c = load_glb_triangles(KIT_DIR / "SM_SPMT_Ship.glb", decimate=3)
    carriage_t, carriage_c = load_glb_triangles(KIT_DIR / "SM_Carriage.glb", decimate=1)
    arm_l_t, arm_l_c = load_glb_triangles(KIT_DIR / "SM_Chopstick_T2_L.glb", decimate=2)
    arm_r_t, arm_r_c = load_glb_triangles(KIT_DIR / "SM_Chopstick_T2_R.glb", decimate=2)
    booster_t, booster_c = build_booster_mesh()
    ship_t, ship_c = build_ship_mesh()

    # Exact OSM TX 4 rollout polyline from kit_dims.json
    rc = dims["rollout_corridor_layout"]
    booster_route, booster_cum = build_polyline([rc["booster_start_m"], rc["gigabay_exit_m"], *rc["tx4_waypoints_m"], rc["pad_b_lift_zone_m"]])
    ship_route, ship_cum = build_polyline([rc["ship_start_m"], rc["gigabay_exit_m"], *rc["tx4_waypoints_m"], rc["pad_b_lift_zone_m"]])
    pad_b_lift = np.array(rc["pad_b_lift_zone_m"], dtype=np.float64)

    sun_dir = np.array([0.48, -0.36, 0.80], dtype=np.float64)
    sun_dir /= np.linalg.norm(sun_dir)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    if keyframes_dir is not None:
        keyframes_dir.mkdir(parents=True, exist_ok=True)
    kf_times = {1: 0.4, 2: 7.0, 3: 10.0, 4: 13.0, 5: 16.0, 6: 21.6, 7: 24.4, 8: 27.6}
    saved_kf = set()

    cmd = [
        FFMPEG, "-y", "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{w}x{h}", "-pix_fmt", "rgb24", "-r", str(fps), "-i", "-",
        "-an", "-vcodec", "libx264", "-pix_fmt", "yuv420p", "-preset", "fast", "-crf", "20",
        str(out_path),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)

    for frame in range(total_frames):
        t_s = frame / float(fps)
        cam_pos, cam_look, fov_deg = sample_camera(spec, t_s)
        cam = CameraBasis(cam_pos, cam_look, fov_deg, w, h)
        pitch_rad = math.asin(max(-0.99, min(0.99, float(cam.fwd[2]))))

        img = draw_sky_background(w, h, pitch_rad)
        draw = ImageDraw.Draw(img)

        # Dynamic geometry for this frame
        dyn_tris = []
        dyn_cols = []

        # Animated Gulf of Mexico waves
        ocean_t, ocean_c = build_animated_ocean_tris(t_s)
        dyn_tris.append(ocean_t)
        dyn_cols.append(ocean_c)

        # Default chopstick carriage & arms state
        carriage_z = 92.0
        arm_open = 16.0

        # Vehicle transforms & VFX flags
        booster_pos = None
        booster_pitch = 0.0
        ship_pos = None
        ship_pitch = 0.0
        plume_nozzle = None
        plume_len = 0.0
        plume_rad = 6.0
        plume_int = 0.0
        deluge_int = 0.0
        splash_post = 0.0
        plasma_int = 0.0

        if t_s < 5.5:
            # Step 1: Rollout transport along OSM TX 4
            p = t_s / 5.5
            bp, byaw = eval_polyline(booster_route, booster_cum, min(1.0, p * 1.12))
            sp, syaw = eval_polyline(ship_route, ship_cum, max(0.0, min(1.0, (p - 0.14) * 1.14)))
            dyn_tris.append(transform_tris(spmt_b_t, bp, yaw_deg=byaw))
            dyn_cols.append(spmt_b_c)
            dyn_tris.append(transform_tris(spmt_s_t, sp, yaw_deg=syaw))
            dyn_cols.append(spmt_s_c)
            booster_pos = bp + np.array([0.0, 0.0, 5.7])
            ship_pos = sp + np.array([0.0, 0.0, 5.3])
        elif t_s < 8.5:
            # Step 2: Booster lift onto Pad 2 OLM with Tower B chopsticks
            u = (t_s - 5.5) / 3.0
            smooth = u * u * (3 - 2 * u)
            lift_arc = math.sin(smooth * math.pi) * 28.0
            booster_pos = pad_b_lift * (1.0 - smooth) + PAD_B * smooth + np.array([0.0, 0.0, 5.7 * (1.0 - smooth) + 22.4 * smooth + lift_arc])
            carriage_z = booster_pos[2] + 62.0
            arm_open = 4.0 if 0.15 < u < 0.85 else 16.0
            # Ship waits on Ship SPMT nearby
            ship_wait = pad_b_lift + np.array([-26.0, 12.0, 0.0])
            dyn_tris.append(transform_tris(spmt_s_t, ship_wait))
            dyn_cols.append(spmt_s_c)
            ship_pos = ship_wait + np.array([0.0, 0.0, 5.3])
        elif t_s < 11.5:
            # Step 3: Booster Static Fire & Pad 2 Water Deluge
            u = (t_s - 8.5) / 3.0
            booster_pos = PAD_B + np.array([0.0, 0.0, 22.4])
            carriage_z = 96.0
            arm_open = 22.0
            burn = math.sin(u * math.pi)
            plume_nozzle = PAD_B + np.array([0.0, 0.0, 21.5])
            plume_len = 24.0
            plume_rad = 6.2
            plume_int = min(1.0, burn * 1.15)
            deluge_int = min(1.0, 0.35 + 0.65 * burn)
            ship_wait = pad_b_lift + np.array([-26.0, 12.0, 0.0])
            dyn_tris.append(transform_tris(spmt_s_t, ship_wait))
            dyn_cols.append(spmt_s_c)
            ship_pos = ship_wait + np.array([0.0, 0.0, 5.3])
        elif t_s < 14.5:
            # Step 4: Ship Stacking onto Booster with Tower B chopsticks
            u = (t_s - 11.5) / 3.0
            smooth = u * u * (3 - 2 * u)
            booster_pos = PAD_B + np.array([0.0, 0.0, 22.4])
            ship_wait = pad_b_lift + np.array([-26.0, 12.0, 5.3])
            stack_top = PAD_B + np.array([0.0, 0.0, 22.4 + 71.0])
            arc_z = math.sin(smooth * math.pi) * 26.0
            ship_pos = ship_wait * (1.0 - smooth) + stack_top * smooth + np.array([0.0, 0.0, arc_z])
            carriage_z = min(132.0, ship_pos[2] + 34.0)
            arm_open = 4.0 if 0.15 < u < 0.85 else 18.0
        elif t_s < 18.5:
            # Step 5: Full Stack Launch (33-Raptor Plume + Deluge Steam)
            u = (t_s - 14.5) / 4.0
            alt = 22.4 + 28.0 * u + 480.0 * (u ** 2.3)
            downrange = 190.0 * (u ** 2.2)
            pitch = 22.0 * (u ** 1.6)
            booster_pos = PAD_B + np.array([downrange, -15.0 * u, alt])
            booster_pitch = pitch
            rp = math.radians(pitch)
            ship_pos = booster_pos + np.array([math.sin(rp) * 71.0, 0.0, math.cos(rp) * 71.0])
            ship_pitch = pitch
            carriage_z = 115.0
            arm_open = 24.0
            plume_nozzle = booster_pos
            plume_len = 75.0 + 45.0 * u
            plume_rad = 7.4
            plume_int = 1.0
            deluge_int = max(0.0, 1.0 - u * 0.72)
        elif t_s < 23.0:
            # Step 6: Booster Re-entry & Gulf of Mexico Ocean Splashdown in waves
            u = (t_s - 18.5) / 4.5
            if t_s < 21.4:
                du = (t_s - 18.5) / 2.9
                alt = 260.0 * ((1.0 - du) ** 1.65)
                booster_pos = SPLASHDOWN_M + np.array([-45.0 * (1.0 - du), 0.0, alt])
                booster_pitch = 6.0 * (1.0 - du)
                plume_nozzle = booster_pos
                plume_len = 42.0
                plume_rad = 4.2
                plume_int = 0.78
            else:
                # Tipping/floating in Gulf waves with splashdown spray
                post = (t_s - 21.4) / 1.6
                splash_post = min(1.0, post)
                booster_pos = SPLASHDOWN_M + np.array([0.0, 0.0, max(-12.0, -8.0 * post)])
                booster_pitch = min(78.0, 78.0 * (post ** 0.7))
        else:
            # Step 7: Ship Plasma-Sheath Re-entry, Belly-Flop Flip, Landing Burn & Tower B Chopstick Catch
            u = (t_s - 23.0) / 5.0
            catch_pt = PAD_B + np.array([0.0, -4.0, 62.0])
            if t_s < 26.2:
                # High-energy plasma re-entry in belly-flop attitude descending from east toward Starbase
                ru = (t_s - 23.0) / 3.2
                start_pt = np.array([340.0, -165.0, 440.0], dtype=np.float64)
                flip_pt = PAD_B + np.array([28.0, -10.0, 165.0])
                ship_pos = start_pt * (1.0 - ru) + flip_pt * ru
                ship_pitch = 72.0 * (1.0 - 0.15 * ru)
                peak_dist = abs(t_s - 24.4)
                plasma_int = max(0.0, min(1.0, 1.0 - peak_dist / 1.8))
            else:
                # Belly-flop flip -> vertical landing burn -> Tower B chopstick catch
                lu = min(1.0, (t_s - 26.2) / 1.55)
                smooth = lu * lu * (3 - 2 * lu)
                flip_pt = PAD_B + np.array([28.0, -10.0, 165.0])
                ship_pos = flip_pt * (1.0 - smooth) + catch_pt * smooth
                ship_pitch = max(0.0, 61.0 * ((1.0 - min(1.0, lu * 1.65)) ** 1.4))
                if lu < 0.92:
                    plume_nozzle = ship_pos
                    plume_len = 36.0
                    plume_rad = 3.4
                    plume_int = max(0.25, 0.85 * (1.0 - lu * 0.6))
            carriage_z = catch_pt[2] + 34.0
            arm_open = 24.0 if t_s < 27.35 else max(3.5, 24.0 - 20.5 * min(1.0, (t_s - 27.35) / 0.55))

        # Add Tower B carriage + animated chopsticks
        dyn_tris.append(transform_tris(carriage_t, TOWER_B + np.array([0.0, 0.0, carriage_z]), yaw_deg=90.0))
        dyn_cols.append(carriage_c)
        dyn_tris.append(transform_tris(arm_l_t, TOWER_B + np.array([-3.0, 7.0, carriage_z]), yaw_deg=90.0 + arm_open))
        dyn_cols.append(arm_l_c)
        dyn_tris.append(transform_tris(arm_r_t, TOWER_B + np.array([3.0, 7.0, carriage_z]), yaw_deg=90.0 - arm_open))
        dyn_cols.append(arm_r_c)

        if booster_pos is not None:
            dyn_tris.append(transform_tris(booster_t, booster_pos, pitch_deg=booster_pitch))
            dyn_cols.append(booster_c)
        if ship_pos is not None:
            dyn_tris.append(transform_tris(ship_t, ship_pos, pitch_deg=ship_pitch))
            dyn_cols.append(ship_c)

        all_tris = np.concatenate([static_tris, *dyn_tris], axis=0)
        all_cols = np.concatenate([static_cols, *dyn_cols], axis=0)
        projected = cam.project_tris(all_tris, all_cols, sun_dir)
        for _, poly, col in projected:
            draw.polygon(poly, fill=col)

        # Soft blurred VFX layer (Raptor plume, deluge steam, ocean splashdown, plasma sheath)
        if plume_int > 0.02 or deluge_int > 0.02 or splash_post > 0.0 or plasma_int > 0.02:
            vfx = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            vd = ImageDraw.Draw(vfx, "RGBA")
            if deluge_int > 0.02:
                draw_deluge_steam_vfx(vd, cam, PAD_B, deluge_int, t_s)
            if plume_nozzle is not None and plume_int > 0.02:
                draw_raptor_plume_vfx(vd, cam, plume_nozzle, plume_len, plume_rad, plume_int, t_s)
            if splash_post > 0.0:
                draw_ocean_splashdown_vfx(vd, cam, SPLASHDOWN_M, splash_post, t_s)
            if ship_pos is not None and plasma_int > 0.02:
                draw_plasma_sheath_vfx(vd, cam, ship_pos, ship_pitch, plasma_int, t_s)
            vfx_soft = vfx.filter(ImageFilter.GaussianBlur(radius=4.5))
            img = Image.alpha_composite(img.convert("RGBA"), vfx_soft).convert("RGB")

        draw_hud(img, spec, t_s, cam_pos)

        if keyframes_dir is not None:
            for k_id, kt in kf_times.items():
                if k_id not in saved_kf and abs(t_s - kt) < (0.6 / fps):
                    img.save(keyframes_dir / f"kf_{k_id:02d}_t{kt:04.1f}s.jpg", quality=88)
                    saved_kf.add(k_id)

        proc.stdin.write(img.tobytes())

    proc.stdin.close()
    rc_code = proc.wait()
    if rc_code != 0:
        raise RuntimeError(f"ffmpeg exited with code {rc_code}")
    elapsed = time.time() - t0
    print(f"Rendered {total_frames} frames ({total_s:.1f}s @ {fps}fps, {w}x{h}) -> {out_path} in {elapsed:.1f}s")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path("/Volumes/backuphome/starship/refs/video/previews/issue43_full_aerial_launch_to_landing.mp4"))
    ap.add_argument("--keyframes-dir", type=Path, default=None)
    args = ap.parse_args()
    render_video(args.out, args.keyframes_dir)


if __name__ == "__main__":
    main()
