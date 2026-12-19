"""Standard-library glTF 2.0 binary (.glb) writer for the Starship environment kit.

Geometry is authored in Unreal local metres (+X forward toward pad, +Y right, +Z up, left-handed).
Before writing glTF 2.0 (right-handed, +Y up, metres), positions and normals are converted via
ue_to_gltf() and triangle winding is flipped so face orientation is preserved on UE 5.9 import.
Axis and handedness conversion is explicitly verified by the asymmetric SM_AxisProbe import check.
"""
from __future__ import annotations

import json
import math
import struct
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

Vec3 = Tuple[float, float, float]


def ue_to_gltf(v: Vec3) -> Vec3:
    """Convert Unreal local metres (+X fwd, +Y right, +Z up, LH) to glTF metres (+X, +Y up, +Z, RH).

    Unreal's Interchange glTF importer maps glTF (gx, gy, gz) -> UE (gx, +gz, gy) * 100 cm
    (verified by SM_AxisProbe in tools/unreal/import_kit.py).
    The inverse is gx = ux, gy = uz, gz = +uy (determinant -1 -> flip triangle winding).
    """
    ux, uy, uz = v
    return (ux, uz, uy)


def _norm3(v: Vec3) -> Vec3:
    l = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    if l < 1e-12:
        return (0.0, 1.0, 0.0)
    return (v[0] / l, v[1] / l, v[2] / l)


class PrimitiveData:
    """Triangle soup for one material slot in UE local metres."""

    def __init__(self, material: str) -> None:
        self.material = material
        self.positions: List[Vec3] = []
        self.normals: List[Vec3] = []
        self.indices: List[int] = []

    def add_triangle(self, p0: Vec3, p1: Vec3, p2: Vec3, normal: Vec3 | None = None) -> None:
        if normal is None:
            e1 = (p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2])
            e2 = (p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2])
            # Left-handed UE outward normal: e2 x e1 or e1 x e2 depending on winding;
            # our geom helpers emit CCW when viewed from outside in right-handed space,
            # wait: in LH (+X fwd, +Y right, +Z up), (p1-p0)x(p2-p0) points outward for CW from outside.
            n = (
                e1[1] * e2[2] - e1[2] * e2[1],
                e1[2] * e2[0] - e1[0] * e2[2],
                e1[0] * e2[1] - e1[1] * e2[0],
            )
            normal = _norm3(n)
        else:
            normal = _norm3(normal)
        base = len(self.positions)
        self.positions.extend((p0, p1, p2))
        self.normals.extend((normal, normal, normal))
        self.indices.extend((base, base + 1, base + 2))

    def add_quad(self, p0: Vec3, p1: Vec3, p2: Vec3, p3: Vec3, normal: Vec3 | None = None) -> None:
        self.add_triangle(p0, p1, p2, normal)
        self.add_triangle(p0, p2, p3, normal)


# Default metallic/roughness PBR hints embedded in the GLB (overridden by M_KitSurface instances in UE).
DEFAULT_MATERIALS: Dict[str, Tuple[Tuple[float, float, float, float], float, float]] = {
    "MI_KitSteel_Dark": ((0.12, 0.13, 0.15, 1.0), 0.78, 0.42),
    "MI_KitSteel_Painted": ((0.26, 0.35, 0.45, 1.0), 0.45, 0.44),
    "MI_KitSteel_Weathered": ((0.36, 0.21, 0.13, 1.0), 0.65, 0.68),
    "MI_KitConcrete": ((0.56, 0.54, 0.50, 1.0), 0.0, 0.92),
    "MI_KitHeatStain": ((0.06, 0.055, 0.055, 1.0), 0.20, 0.82),
    "MI_KitEmissive_Red": ((0.95, 0.12, 0.08, 1.0), 0.0, 0.30),
    "MI_KitEmissive_White": ((0.98, 0.96, 0.90, 1.0), 0.0, 0.25),
    "MI_KitCryo_LOX": ((0.91, 0.93, 0.95, 1.0), 0.12, 0.34),
    "MI_KitCryo_CH4": ((0.84, 0.80, 0.72, 1.0), 0.15, 0.42),
    "MI_KitDeluge_Steel": ((0.46, 0.49, 0.52, 1.0), 0.85, 0.30),
    "MI_KitDeluge_WaterTank": ((0.68, 0.74, 0.78, 1.0), 0.25, 0.38),
    "MI_KitWater_Pond": ((0.12, 0.26, 0.36, 1.0), 0.05, 0.18),
    "MI_KitBerm_Earth": ((0.34, 0.31, 0.23, 1.0), 0.0, 0.96),
}


def build_glb_bytes(
    primitives: Sequence[PrimitiveData],
    node_name: str = "KitPart",
    extras: dict | None = None,
) -> bytes:
    """Serialize UE-metre PrimitiveData slots into a deterministic glTF 2.0 binary (.glb)."""
    non_empty = [p for p in primitives if p.indices]
    if not non_empty:
        raise ValueError("Cannot build GLB with zero triangles")

    blob = bytearray()
    buffer_views: List[dict] = []
    accessors: List[dict] = []

    def add_view(data: bytes, target: int) -> int:
        while len(blob) % 4:
            blob.append(0)
        offset = len(blob)
        blob.extend(data)
        buffer_views.append({
            "buffer": 0,
            "byteOffset": offset,
            "byteLength": len(data),
            "target": target,
        })
        return len(buffer_views) - 1

    mat_names: List[str] = []
    mat_index: Dict[str, int] = {}
    gltf_prims: List[dict] = []

    for prim in non_empty:
        if prim.material not in mat_index:
            mat_index[prim.material] = len(mat_names)
            mat_names.append(prim.material)

        g_pos = [ue_to_gltf(v) for v in prim.positions]
        g_nrm = [_norm3(ue_to_gltf(v)) for v in prim.normals]

        # Flip triangle winding because ue_to_gltf has determinant -1.
        g_idx: List[int] = []
        for i in range(0, len(prim.indices), 3):
            g_idx.append(prim.indices[i])
            g_idx.append(prim.indices[i + 2])
            g_idx.append(prim.indices[i + 1])

        xs = [v[0] for v in g_pos]
        ys = [v[1] for v in g_pos]
        zs = [v[2] for v in g_pos]

        pos_bytes = struct.pack(f"<{len(g_pos) * 3}f", *(c for v in g_pos for c in v))
        nrm_bytes = struct.pack(f"<{len(g_nrm) * 3}f", *(c for v in g_nrm for c in v))
        idx_bytes = struct.pack(f"<{len(g_idx)}I", *g_idx)

        pos_acc = len(accessors)
        accessors.append({
            "bufferView": add_view(pos_bytes, 34962),
            "componentType": 5126,
            "count": len(g_pos),
            "type": "VEC3",
            "min": [min(xs), min(ys), min(zs)],
            "max": [max(xs), max(ys), max(zs)],
        })

        nrm_acc = len(accessors)
        accessors.append({
            "bufferView": add_view(nrm_bytes, 34962),
            "componentType": 5126,
            "count": len(g_nrm),
            "type": "VEC3",
        })

        idx_acc = len(accessors)
        accessors.append({
            "bufferView": add_view(idx_bytes, 34963),
            "componentType": 5125,
            "count": len(g_idx),
            "type": "SCALAR",
        })

        gltf_prims.append({
            "attributes": {"POSITION": pos_acc, "NORMAL": nrm_acc},
            "indices": idx_acc,
            "material": mat_index[prim.material],
            "mode": 4,
        })

    materials = []
    for name in mat_names:
        rgba, metallic, roughness = DEFAULT_MATERIALS.get(name, ((0.5, 0.5, 0.5, 1.0), 0.2, 0.6))
        m: dict = {
            "name": name,
            "pbrMetallicRoughness": {
                "baseColorFactor": list(rgba),
                "metallicFactor": metallic,
                "roughnessFactor": roughness,
            },
        }
        if "Emissive" in name:
            m["emissiveFactor"] = [rgba[0], rgba[1], rgba[2]]
        materials.append(m)

    while len(blob) % 4:
        blob.append(0)

    gltf: dict = {
        "asset": {"version": "2.0", "generator": "starship-game tools/kit/glb.py"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"name": node_name, "mesh": 0}],
        "meshes": [{"name": node_name, "primitives": gltf_prims}],
        "materials": materials,
        "accessors": accessors,
        "bufferViews": buffer_views,
        "buffers": [{"byteLength": len(blob)}],
    }
    if extras:
        gltf["asset"]["extras"] = extras

    json_bytes = json.dumps(gltf, sort_keys=True, separators=(",", ":")).encode("utf-8")
    while len(json_bytes) % 4:
        json_bytes += b" "

    total_len = 12 + 8 + len(json_bytes) + 8 + len(blob)
    header = struct.pack("<III", 0x46546C67, 2, total_len)
    json_chunk = struct.pack("<II", len(json_bytes), 0x4E4F534A) + json_bytes
    bin_chunk = struct.pack("<II", len(blob), 0x004E4942) + bytes(blob)
    return header + json_chunk + bin_chunk


def write_glb(path: Path, primitives: Sequence[PrimitiveData], node_name: str = "KitPart", extras: dict | None = None) -> bytes:
    data = build_glb_bytes(primitives, node_name=node_name, extras=extras)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return data


def validate_glb(data: bytes) -> dict:
    """Validate GLB container framing and return the parsed glTF JSON dict."""
    if len(data) < 28:
        raise ValueError("GLB too short")
    magic, version, total_len = struct.unpack_from("<III", data, 0)
    if magic != 0x46546C67:
        raise ValueError(f"Bad GLB magic: {magic:#x}")
    if version != 2:
        raise ValueError(f"Bad glTF version: {version}")
    if total_len != len(data):
        raise ValueError(f"Length mismatch: header {total_len} != actual {len(data)}")
    json_len, json_type = struct.unpack_from("<II", data, 12)
    if json_type != 0x4E4F534A:
        raise ValueError(f"First chunk not JSON: {json_type:#x}")
    gltf = json.loads(data[20 : 20 + json_len].decode("utf-8"))
    bin_off = 20 + json_len
    bin_len, bin_type = struct.unpack_from("<II", data, bin_off)
    if bin_type != 0x004E4942:
        raise ValueError(f"Second chunk not BIN: {bin_type:#x}")
    if bin_off + 8 + bin_len != total_len:
        raise ValueError("BIN chunk does not end at total_len")
    return gltf
