#!/usr/bin/env python3
"""Offline standard-library GLB kit generator for Starbase towers and mounts.

Reads unreal/StarshipLanding/Content/Data/Kit/kit_dims.json and writes GLB parts
plus kit_report.json into the git-ignored unreal/ExternalMedia/kit/ directory.
No Blender and no third-party Python packages required.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from geom import MeshBuilder  # noqa: E402
from glb import write_glb  # noqa: E402

DEFAULT_DIMS = REPO / "unreal" / "StarshipLanding" / "Content" / "Data" / "Kit" / "kit_dims.json"
DEFAULT_OUT = REPO / "unreal" / "ExternalMedia" / "kit"


def val(entry: dict) -> float:
    return float(entry["value"])


def build_axis_probe(dims: dict) -> MeshBuilder:
    """Asymmetric 3-axis calibration probe (+X=10 m, +Y=6 m, +Z=14 m) for UE glTF import verification."""
    p = dims["axis_probe"]
    xm, ym, zm = val(p["x_m"]), val(p["y_m"]), val(p["z_m"])
    mb = MeshBuilder()
    # Base block at origin (0..1 m)
    mb.add_box_minmax((0.0, 0.0, 0.0), (1.0, 1.0, 1.0), "MI_KitConcrete")
    # +X arm: 0..xm
    mb.add_box_minmax((0.0, 0.0, 0.0), (xm, 0.8, 0.8), "MI_KitSteel_Dark")
    # +Y arm: 0..ym
    mb.add_box_minmax((0.0, 0.0, 0.0), (0.8, ym, 0.8), "MI_KitSteel_Painted")
    # +Z arm: 0..zm
    mb.add_box_minmax((0.0, 0.0, 0.0), (0.8, 0.8, zm), "MI_KitHeatStain")
    # Asymmetric fin on +X/+Y quadrant so mirroring is immediately visible
    mb.add_box_minmax((xm * 0.6, 0.8, 0.0), (xm * 0.8, ym * 0.5, 1.5), "MI_KitEmissive_Red")
    return mb


BUILDERS = {
    "SM_AxisProbe": build_axis_probe,
}


def build_all(dims_path: Path = DEFAULT_DIMS, out_dir: Path = DEFAULT_OUT, only: str | None = None) -> dict:
    dims = json.loads(dims_path.read_text(encoding="utf-8"))
    out_dir.mkdir(parents=True, exist_ok=True)
    report: dict = {"schemaVersion": dims["schemaVersion"], "parts": {}}
    names = [only] if only else list(BUILDERS.keys())
    for name in names:
        if name not in BUILDERS:
            raise SystemExit(f"Unknown kit part: {name}")
        mb = BUILDERS[name](dims)
        glb_path = out_dir / f"{name}.glb"
        data = write_glb(glb_path, mb.primitives(), node_name=name)
        mn, mx = mb.bounds()
        report["parts"][name] = {
            "glb": glb_path.name,
            "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "triangles": mb.triangle_count(),
            "bounds_min_m": [round(v, 4) for v in mn],
            "bounds_max_m": [round(v, 4) for v in mx],
        }
    (out_dir / "kit_report.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dims", type=Path, default=DEFAULT_DIMS)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--only", type=str, default=None)
    args = ap.parse_args()
    rep = build_all(args.dims, args.out, args.only)
    for name, info in rep["parts"].items():
        print(f"[KitBuild] {name}: {info['triangles']} tris, {info['bytes']} B, bounds {info['bounds_min_m']}..{info['bounds_max_m']}")


if __name__ == "__main__":
    main()
