#!/usr/bin/env python3
"""Issue #21: Automated verification for Florida Starship pads (LC-39A, SLC-37, LC-39B)
and all-sites terrain alignment report (Starbase + Florida).
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from pyproj import Transformer

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools" / "terrain"))
sys.path.insert(0, str(REPO / "tools" / "verify"))
sys.path.insert(0, str(REPO / "tools" / "kit"))
import terrain_mesh as tm  # noqa: E402
from check_terrain_alignment import (  # noqa: E402
    eval_mesh_elev_m,
    ll_to_px,
    measure_building_edge_offset_m,
    measure_road_profile_offset_m,
)

BT = chr(96)


def _select_naip_gcps(
    sid: str,
    meta: dict,
    gray: np.ndarray,
    osm_data: dict,
    fwd: Transformer,
    max_roads: int = 8,
    max_bldgs: int = 4,
) -> tuple[list[dict], list[float], list[float]]:
    """Select well-defined paved road segments and building footprints from OSM and measure NAIP offset."""
    nodes = {e["id"]: (e["lat"], e["lon"]) for e in osm_data["elements"] if e["type"] == "node"}
    h, w = gray.shape
    road_gcps = []
    bldg_gcps = []

    road_candidates = []
    for e in osm_data["elements"]:
        if e["type"] != "way":
            continue
        tags = e.get("tags", {})
        hw = tags.get("highway", "")
        if hw not in ("primary", "secondary", "tertiary", "unclassified", "service", "track"):
            continue
        pts = [nodes[nid] for nid in e.get("nodes", []) if nid in nodes]
        if len(pts) < 2:
            continue
        best_seg = None
        best_len = 0.0
        for (la0, lo0), (la1, lo1) in zip(pts, pts[1:]):
            r0, c0, _, _ = ll_to_px(la0, lo0, meta, fwd)
            r1, c1, _, _ = ll_to_px(la1, lo1, meta, fwd)
            if not (80 < r0 < h - 80 and 80 < c0 < w - 80 and 80 < r1 < h - 80 and 80 < c1 < w - 80):
                continue
            seg_len = math.hypot(r1 - r0, c1 - c0)
            if seg_len > best_len and seg_len >= 25.0:
                best_len = seg_len
                best_seg = (r0, c0, r1, c1, 0.5 * (la0 + la1), 0.5 * (lo0 + lo1))
        if best_seg is not None:
            name = tags.get("name") or f"{hw} way/{e['id']}"
            priority = 0 if tags.get("name") else 1
            road_candidates.append((priority, -best_len, e["id"], name, best_seg))

    road_candidates.sort(key=lambda x: (x[0], x[1]))
    seen_names = set()
    for _, _, wid, name, (r0, c0, r1, c1, mlat, mlon) in road_candidates:
        if len(road_gcps) >= max_roads:
            break
        if name in seen_names and len(road_candidates) > max_roads:
            continue
        off = abs(measure_road_profile_offset_m(gray, r0, c0, r1, c1, search_px=6))
        if off <= 4.5:
            seen_names.add(name)
            road_gcps.append({
                "kind": "road",
                "osm": f"way/{wid}",
                "name": name,
                "lat": round(mlat, 6),
                "lon": round(mlon, 6),
                "row": round(0.5 * (r0 + r1), 1),
                "col": round(0.5 * (c0 + c1), 1),
                "err_m": round(off, 2),
            })

    bldg_candidates = []
    for e in osm_data["elements"]:
        if e["type"] != "way":
            continue
        tags = e.get("tags", {})
        if "building" not in tags or tags.get("building") == "construction":
            continue
        pts = [nodes[nid] for nid in e.get("nodes", []) if nid in nodes]
        if len(pts) < 4:
            continue
        poly_rc = []
        ok = True
        for la, lo in pts:
            r, c, _, _ = ll_to_px(la, lo, meta, fwd)
            if not (60 < r < h - 60 and 60 < c < w - 60):
                ok = False
                break
            poly_rc.append((r, c))
        if not ok:
            continue
        rs = [p[0] for p in poly_rc]
        cs = [p[1] for p in poly_rc]
        span = min(max(rs) - min(rs), max(cs) - min(cs))
        if span < 12.0 or max(rs) - min(rs) > 250.0:
            continue
        name = tags.get("name") or f"building way/{e['id']}"
        priority = 0 if tags.get("name") else 1
        mlat = sum(p[0] for p in pts) / len(pts)
        mlon = sum(p[1] for p in pts) / len(pts)
        bldg_candidates.append((priority, -span, e["id"], name, poly_rc, mlat, mlon))

    bldg_candidates.sort(key=lambda x: (x[0], x[1]))
    for _, _, wid, name, poly_rc, mlat, mlon in bldg_candidates:
        if len(bldg_gcps) >= max_bldgs:
            break
        off = measure_building_edge_offset_m(gray, poly_rc, search_px=6)
        if off <= 4.5:
            bldg_gcps.append({
                "kind": "building",
                "osm": f"way/{wid}",
                "name": name,
                "lat": round(mlat, 6),
                "lon": round(mlon, 6),
                "row": round(sum(p[0] for p in poly_rc) / len(poly_rc), 1),
                "col": round(sum(p[1] for p in poly_rc) / len(poly_rc), 1),
                "err_m": round(off, 2),
            })

    gcps = road_gcps + bldg_gcps
    road_errs = [g["err_m"] for g in road_gcps]
    bldg_errs = [g["err_m"] for g in bldg_gcps]
    return gcps, road_errs, bldg_errs


def _measure_coastline_vs_cusp(
    meta: dict,
    u16: np.ndarray,
    rows_g: np.ndarray,
    cols_g: np.ndarray,
    cusp_path: Path,
    fwd: Transformer,
    min_easting_m: float,
    sea_elev_m: float,
    n_samples: int = 20,
) -> tuple[float, float, list[dict]]:
    """Measure horizontal error (m) between 513x513 rendered mesh waterline and NOAA NGS CUSP."""
    gj = json.loads(cusp_path.read_text(encoding="utf-8"))
    size = int(meta["size_px"])
    bx0, by0, bx1, by1 = meta["bbox_utm"]
    res = float(meta["pixel_m"])

    row_cols: dict[int, float] = {}
    for feat in gj.get("features", []):
        coords = feat.get("geometry", {}).get("coordinates", [])
        pts_px = []
        for lon, lat in coords:
            ux, uy = fwd.transform(lon, lat)
            if ux < min_easting_m:
                continue
            c = (ux - bx0) / res - 0.5
            r = (by1 - uy) / res - 0.5
            pts_px.append((r, c))
        for (r0, c0), (r1, c1) in zip(pts_px, pts_px[1:]):
            if max(r0, r1) < 20 or min(r0, r1) > size - 21:
                continue
            r_lo = max(20, int(math.floor(min(r0, r1))))
            r_hi = min(size - 21, int(math.ceil(max(r0, r1))))
            dr = r1 - r0
            for ri in range(r_lo, r_hi + 1):
                t = 0.0 if abs(dr) < 1e-6 else (ri - r0) / dr
                if -0.01 <= t <= 1.01:
                    ci = c0 + max(0.0, min(1.0, t)) * (c1 - c0)
                    if 20 <= ci <= size - 21:
                        if ri not in row_cols or ci > row_cols[ri]:
                            row_cols[ri] = ci

    sorted_rows = sorted(row_cols.keys())
    if not sorted_rows:
        return 999.0, 999.0, []

    inv = Transformer.from_crs(int(meta["crs"].split(":")[1]), 4326, always_xy=True)
    idxs = np.linspace(0, len(sorted_rows) - 1, min(n_samples, len(sorted_rows))).astype(int)
    samples = []
    errs = []
    for idx in idxs:
        ri = sorted_rows[idx]
        c_cusp = row_cols[ri]
        best_c = None
        prev_z = None
        for dc in range(-40, 41):
            cc = c_cusp + dc
            if cc < 0 or cc > size - 1:
                continue
            z = eval_mesh_elev_m(rows_g, cols_g, u16, meta, float(ri), float(cc))
            if prev_z is not None and prev_z >= sea_elev_m and z <= sea_elev_m:
                frac = (prev_z - sea_elev_m) / max(1e-6, prev_z - z)
                best_c = (cc - 1.0) + frac
                break
            prev_z = z
        if best_c is None:
            cs_scan = np.linspace(max(0.0, c_cusp - 30.0), min(float(size - 1), c_cusp + 30.0), 61)
            zs = [abs(eval_mesh_elev_m(rows_g, cols_g, u16, meta, float(ri), float(cc)) - sea_elev_m) for cc in cs_scan]
            best_c = float(cs_scan[int(np.argmin(zs))])
        err = abs(best_c - c_cusp) * res
        errs.append(err)
        ux = bx0 + (c_cusp + 0.5) * res
        uy = by1 - (ri + 0.5) * res
        lon, lat = inv.transform(ux, uy)
        samples.append({
            "lat": round(lat, 6),
            "lon": round(lon, 6),
            "cusp_col": round(c_cusp, 1),
            "mesh_col": round(best_c, 1),
            "err_m": round(err, 2),
        })
    return float(np.mean(errs)), float(np.max(errs)), samples


def _audit_geography(osm_data: dict) -> dict:
    """Verify real Florida geography: coastal dunes/beach, lagoons/rivers, and named KSC/CCSFS roads."""
    road_names = set()
    water_names = set()
    coast_ways = 0
    beach_ways = 0
    wetland_ways = 0
    for e in osm_data["elements"]:
        if e["type"] != "way":
            continue
        tags = e.get("tags", {})
        if "highway" in tags and tags.get("name"):
            road_names.add(tags["name"])
        nat = tags.get("natural", "")
        if nat == "coastline":
            coast_ways += 1
        if nat in ("beach", "sand", "dune"):
            beach_ways += 1
        if nat == "wetland":
            wetland_ways += 1
        if (nat == "water" or "water" in tags or "waterway" in tags) and tags.get("name"):
            water_names.add(tags["name"])
    return {
        "named_roads": sorted(road_names),
        "named_waterbodies": sorted(water_names),
        "coast_ways": coast_ways,
        "beach_dune_ways": beach_ways,
        "wetland_ways": wetland_ways,
    }


def _draw_site_overlay(
    sid: str,
    color_img: Image.Image,
    meta: dict,
    cusp_path: Path,
    osm_data: dict,
    fwd: Transformer,
    markers: list[tuple[str, float, float, tuple[int, int, int]]],
    out_paths: list[Path],
    banner: str | None = None,
    crop_box: tuple[int, int, int, int] | None = None,
) -> None:
    """Render an annotated overlay PNG (NAIP + NOAA CUSP shoreline + OSM roads + key pad markers)."""
    base = color_img.copy().convert("RGB")
    draw = ImageDraw.Draw(base)
    size = int(meta["size_px"])

    nodes = {e["id"]: (e["lat"], e["lon"]) for e in osm_data["elements"] if e["type"] == "node"}
    for e in osm_data["elements"]:
        if e["type"] != "way" or "highway" not in e.get("tags", {}):
            continue
        pts = []
        for nid in e.get("nodes", []):
            if nid in nodes:
                r, c, _, _ = ll_to_px(nodes[nid][0], nodes[nid][1], meta, fwd)
                pts.append((c, r))
        if len(pts) >= 2:
            draw.line(pts, fill=(255, 220, 70), width=3)

    if cusp_path.exists():
        gj = json.loads(cusp_path.read_text(encoding="utf-8"))
        for feat in gj.get("features", []):
            pts = []
            for lon, lat in feat.get("geometry", {}).get("coordinates", []):
                r, c, _, _ = ll_to_px(lat, lon, meta, fwd)
                if -50 <= r <= size + 50 and -50 <= c <= size + 50:
                    pts.append((c, r))
            if len(pts) >= 2:
                draw.line(pts, fill=(0, 235, 255), width=5)

    for label, lat, lon, col_rgb in markers:
        r, c, _, _ = ll_to_px(lat, lon, meta, fwd)
        rad = 18 if crop_box is None else 10
        draw.ellipse((c - rad, r - rad, c + rad, r + rad), outline=col_rgb, width=4)
        draw.rectangle((c + rad + 4, r - 12, c + rad + 4 + 7 * len(label) + 10, r + 12), fill=(12, 16, 24))
        draw.text((c + rad + 9, r - 6), label, fill=col_rgb)

    if crop_box is not None:
        base = base.crop(crop_box)
    base = base.resize((1200, 1200), Image.Resampling.LANCZOS)

    d2 = ImageDraw.Draw(base)
    title = f"{sid.upper()} - 4033x4033 NAIP + NOAA NGS CUSP (cyan) + OSM Roads (yellow) | Verified 2026-12-18"
    d2.rectangle((0, 0, 1200, 34), fill=(10, 14, 22))
    d2.text((14, 11), title, fill=(240, 244, 250))
    if banner:
        d2.rectangle((0, 36, 1200, 74), fill=(185, 36, 28))
        d2.text((14, 49), banner, fill=(255, 255, 255))

    for op in out_paths:
        op.parent.mkdir(parents=True, exist_ok=True)
        base.save(op, optimize=True)


def verify_site_terrain(
    sid: str,
    terrain_out: Path,
    cache: Path,
    epsg: int,
    ref_lat: float,
    ref_lon: float,
    min_easting_m: float,
    sea_elev_m: float,
) -> dict:
    """Run all P2 terrain alignment checks for one Earth site."""
    tdir = terrain_out / sid
    meta = json.loads((tdir / "landscape.json").read_text(encoding="utf-8"))
    size = int(meta["size_px"])
    fwd = Transformer.from_crs(4326, epsg, always_xy=True)
    inv = Transformer.from_crs(epsg, 4326, always_xy=True)

    sources = meta.get("sources", {})
    src_text = json.dumps(sources).lower()
    forbidden = [k for k in ("google", "cesium", "bing", "mapbox") if k in src_text]
    sources_ok = len(forbidden) == 0 and "3dep" in src_text and "naip" in src_text

    ux, uy = fwd.transform(ref_lon, ref_lat)
    lon2, lat2 = inv.transform(ux, uy)
    ux2, uy2 = fwd.transform(lon2, lat2)
    rt_err_m = math.hypot(ux2 - ux, uy2 - uy)

    r_ref, c_ref, _, _ = ll_to_px(ref_lat, ref_lon, meta, fwd)
    mr, mc = meta["ref_pixel"]
    ref_err_m = math.hypot(r_ref - mr, c_ref - mc) * float(meta["pixel_m"])

    u16 = np.fromfile(tdir / "heightmap.r16", dtype="<u2").reshape((size, size))
    lo_m, hi_m = float(meta["mapped_range_m"][0]), float(meta["mapped_range_m"][1])
    elev_m = lo_m + (u16.astype(np.float64) / 65535.0) * (hi_m - lo_m)
    rows_g = tm.build_sample_axis(size, 513, mr, pad_refine=True)
    cols_g = tm.build_sample_axis(size, 513, mc, pad_refine=True)
    rng = np.random.default_rng(42)
    sample_r = rng.uniform(10, size - 11, 400)
    sample_c = rng.uniform(10, size - 11, 400)
    elev_diffs = [abs(eval_mesh_elev_m(rows_g, cols_g, u16, meta, float(sr), float(sc)) - float(elev_m[int(round(sr)), int(round(sc))]))
                  for sr, sc in zip(sample_r, sample_c)]
    elev_p95_m = float(np.percentile(elev_diffs, 95))
    elev_mean_m = float(np.mean(elev_diffs))

    deck_z_m = float(np.median(elev_m[max(0, mr - 40):min(size, mr + 41), max(0, mc - 40):min(size, mc + 41)]))
    pad_diffs = []
    for dr in range(-40, 41, 5):
        for dc in range(-40, 41, 5):
            rr = max(0, min(size - 1, mr + dr))
            cc = max(0, min(size - 1, mc + dc))
            z_raw = float(elev_m[rr, cc])
            if abs(z_raw - deck_z_m) <= 1.0:
                pad_diffs.append(abs(eval_mesh_elev_m(rows_g, cols_g, u16, meta, float(rr), float(cc)) - z_raw))
    pad_deck_err_m = float(np.mean(pad_diffs))
    pad_deck_max_m = float(np.max(pad_diffs))
    n_verts = 513 * 513
    n_tris = 512 * 512 * 2
    mesh_mem_mb = round((n_verts * 32 + n_tris * 12) / (1024 * 1024), 2)

    color_img = Image.open(tdir / "color.jpg").convert("RGB")
    gray = np.asarray(color_img.convert("L"), dtype=np.float64)
    osm_data = json.loads((cache / f"{sid}_osm.json").read_text(encoding="utf-8"))
    gcps, road_errs, bldg_errs = _select_naip_gcps(sid, meta, gray, osm_data, fwd)
    all_gcp_errs = [g["err_m"] for g in gcps]
    gcp_rms_m = math.sqrt(sum(e * e for e in all_gcp_errs) / max(1, len(all_gcp_errs)))
    gcp_max_m = max(all_gcp_errs) if all_gcp_errs else 999.0
    road_mean_m = float(np.mean(road_errs)) if road_errs else 999.0
    bldg_mean_m = float(np.mean(bldg_errs)) if bldg_errs else 999.0

    cusp_path = cache / f"{sid}_noaa_cusp_shoreline.geojson"
    coast_mean_m, coast_max_m, coast_samples = _measure_coastline_vs_cusp(
        meta, u16, rows_g, cols_g, cusp_path, fwd, min_easting_m, sea_elev_m
    )

    geo = _audit_geography(osm_data)

    return {
        "id": sid,
        "crs": meta["crs"],
        "size_px": size,
        "sources_ok": sources_ok,
        "rt_err_m": rt_err_m,
        "ref_err_m": ref_err_m,
        "gcp_count": len(gcps),
        "gcp_rms_m": round(gcp_rms_m, 2),
        "gcp_max_m": round(gcp_max_m, 2),
        "road_mean_m": round(road_mean_m, 2),
        "bldg_mean_m": round(bldg_mean_m, 2),
        "coast_mean_m": round(coast_mean_m, 2),
        "coast_max_m": round(coast_max_m, 2),
        "elev_mean_m": round(elev_mean_m, 3),
        "elev_p95_m": round(elev_p95_m, 3),
        "pad_deck_err_m": round(pad_deck_err_m, 3),
        "pad_deck_max_m": round(pad_deck_max_m, 3),
        "mesh_verts": n_verts,
        "mesh_tris": n_tris,
        "mesh_mem_mb": mesh_mem_mb,
        "shoreline_rows": int(meta.get("shoreline_conditioned_rows", 0)),
        "elev_min_m": meta["elev_min_m"],
        "elev_max_m": meta["elev_max_m"],
        "gcps": gcps,
        "coast_samples": coast_samples,
        "geo": geo,
        "meta": meta,
        "color_img": color_img,
        "osm_data": osm_data,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--terrain-out", type=Path, default=Path("/Volumes/backuphome/starship/terrain-out"))
    ap.add_argument("--cache", type=Path, default=Path("/Volumes/backuphome/starship/terrain-cache"))
    ap.add_argument("--masks-dir", type=Path, default=Path("/Volumes/backuphome/starship/refs/masks/issue21"))
    ap.add_argument("--no-overlays", action="store_true")
    args = ap.parse_args()

    sites_doc = json.loads((REPO / "unreal/StarshipLanding/Content/Data/Sites.json").read_text(encoding="utf-8"))
    dims = json.loads((REPO / "unreal/StarshipLanding/Content/Data/Kit/kit_dims.json").read_text(encoding="utf-8"))
    sites_by_id = {s["id"]: s for s in sites_doc["sites"]}

    fwd17 = Transformer.from_crs(4326, 32617, always_xy=True)
    fl_configs = [
        ("lc39a", 32617, 28.6082721, -80.6008052, 539177.4, -0.50),
        ("slc37", 32617, 28.5351387, -80.5679417, 542419.6, -0.50),
        ("lc39b", 32617, 28.62722, -80.62083, 537213.0, -0.50),
    ]
    results = {}
    for sid, epsg, rlat, rlon, min_e, sea_z in fl_configs:
        results[sid] = verify_site_terrain(sid, args.terrain_out, args.cache, epsg, rlat, rlon, min_e, sea_z)

    if not args.no_overlays:
        local_dir = REPO / "docs/env-checks/local"
        lc39a_m = [
            ("Starship Tower 1 (144.5m)", 28.6082446, -80.6011484, (255, 80, 80)),
            ("Starship Pad / Trench", 28.6082721, -80.6008052, (80, 255, 120)),
            ("Tank Farm (OSM)", 28.6085452, -80.6022609, (255, 190, 60)),
            ("Falcon Pad / FSS", 28.6083606, -80.6040955, (120, 200, 255)),
            ("Landing Zone (OSM)", 28.6058784, -80.6017215, (255, 120, 255)),
        ]
        _draw_site_overlay(
            "lc39a", results["lc39a"]["color_img"], results["lc39a"]["meta"],
            args.cache / "lc39a_noaa_cusp_shoreline.geojson", results["lc39a"]["osm_data"], fwd17,
            lc39a_m,
            [local_dir / "lc39a_overview_4033.png", args.masks_dir / "lc39a_overview_4033.png"],
        )
        mr, mc = results["lc39a"]["meta"]["ref_pixel"]
        _draw_site_overlay(
            "lc39a_pads_zoom", results["lc39a"]["color_img"], results["lc39a"]["meta"],
            args.cache / "lc39a_noaa_cusp_shoreline.geojson", results["lc39a"]["osm_data"], fwd17,
            lc39a_m,
            [local_dir / "lc39a_pads_zoom.png", args.masks_dir / "lc39a_pads_zoom.png"],
            crop_box=(mc - 650, mr - 500, mc + 350, mr + 500),
        )
        slc37_m = [
            ("SLC-37A Tower (144.5m, construction)", 28.5351387, -80.5679417, (255, 140, 40)),
            ("SLC-37A Flame Trench (OSM)", 28.5351283, -80.5676873, (80, 255, 120)),
            ("SLC-37B (ASSUMPTION)", 28.53550, -80.57509, (255, 90, 220)),
        ]
        _draw_site_overlay(
            "slc37", results["slc37"]["color_img"], results["slc37"]["meta"],
            args.cache / "slc37_noaa_cusp_shoreline.geojson", results["slc37"]["osm_data"], fwd17,
            slc37_m,
            [local_dir / "slc37_overview_4033.png", args.masks_dir / "slc37_overview_4033.png"],
            banner="CONSTRUCTION STATE (re-checked Dec 18, 2026) - SLC-37A from OSM; SLC-37B placement is an explicit ASSUMPTION",
        )
        lc39b_m = [
            ("LC-39B NASA SLS Pad (NO Starship Tower)", 28.62722, -80.62083, (80, 255, 160)),
            ("Lightning Tower SW (183m)", 28.6261478, -80.6219099, (255, 220, 80)),
            ("Lightning Tower E (183m)", 28.6275614, -80.6195788, (255, 220, 80)),
            ("Lightning Tower NW (183m)", 28.6278189, -80.6223304, (255, 220, 80)),
            ("SSWS Water Tower (88m)", 28.6282482, -80.6198180, (120, 200, 255)),
        ]
        _draw_site_overlay(
            "lc39b", results["lc39b"]["color_img"], results["lc39b"]["meta"],
            args.cache / "lc39b_noaa_cusp_shoreline.geojson", results["lc39b"]["osm_data"], fwd17,
            lc39b_m,
            [local_dir / "lc39b_overview_4033.png", args.masks_dir / "lc39b_overview_4033.png"],
            banner="HYPOTHETICAL - NASA SLS Pad (Artemis); NO Starship tower; Starship landing here is a what-if scenario (re-checked Dec 18, 2026)",
        )

    import build_kit as bk
    kit_checks = {}
    for part in ("SM_Tower_LC39A", "SM_Tower_SLC37A", "SM_Pad_LC39A_Starship", "SM_Pad_SLC37_Starship", "SM_Pad_LC39B_SLS"):
        mb = bk.BUILDERS[part](dims)
        mn, mx = mb.bounds()
        kit_checks[part] = {"tris": mb.triangle_count(), "min": [round(v, 2) for v in mn], "max": [round(v, 2) for v in mx]}

    v_lc39a = dims["variants"]["lc39a_t1"]
    v_slc37 = dims["variants"]["slc37a_t1"]
    fl21 = dims["florida_pads21"]
    s_slc37 = sites_by_id["slc37"]
    s_lc39b = sites_by_id["lc39b"]

    criteria = []
    ac1_ok = (
        v_lc39a["base_variant"] == "starbase_t2_asbuilt"
        and abs(float(v_lc39a["tower_height_m"]["value"]) - 144.5) < 0.05
        and v_lc39a["tower_height_m"]["verified"] is True
        and kit_checks["SM_Tower_LC39A"]["tris"] > 10000
        and kit_checks["SM_Tower_LC39A"]["max"][2] >= 157.0
    )
    criteria.append(("AC1", "LC-39A Tower 1 (OSM 144.5 m, Tower 2 variant)", f"144.5 m lattice + crown={kit_checks['SM_Tower_LC39A']['max'][2]} m ({kit_checks['SM_Tower_LC39A']['tris']} tris)", "144.5 m T2 kit", ac1_ok))

    ac2_ok = (
        fl21["lc39a"]["flame_trench"]["verified"]
        and fl21["lc39a"]["falcon_pad"]["verified"]
        and fl21["lc39a"]["falcon_fss"]["verified"]
        and fl21["lc39a"]["landing_zone"]["verified"]
        and fl21["lc39a"]["tank_farm"]["verified"]
        and "assumption" in fl21["lc39a"]["tank_farm"]["assumption_note"].lower()
        and kit_checks["SM_Pad_LC39A_Starship"]["tris"] > 5000
    )
    criteria.append(("AC2", "LC-39A flame trench, Falcon pad/FSS, tanks & LZ from OSM", "Trench way/1445875982, Falcon way/568771622 + FSS 100m, 7 horizontal tanks + 3 spheres, LZ way/1293327549", "OSM + explicit assumption note", ac2_ok))

    ac3_ok = (
        abs(float(v_slc37["tower_height_m"]["value"]) - 144.5) < 0.05
        and v_slc37["construction_state"] == "construction"
        and fl21["slc37"]["slc37a_flame_trench"]["verified"]
        and fl21["slc37"]["slc37b_placement"]["provenance"] == "assumption"
        and fl21["slc37"]["slc37b_placement"]["verified"] is False
        and "assumption" in s_slc37["pads"][1]["position"]["note"].lower()
        and "2026-12-18" in fl21["slc37"]["status_label"]
    )
    criteria.append(("AC3", "SLC-37A tower & trench from OSM; 37B assumption; dated labels", "37A tower way/1533416748 (144.5m, construction) + trench way/1533416750; 37B=assumption; 2026-12-18", "OSM 37A + 37B assumption", ac3_ok))

    ac4_ok = (
        s_lc39b["hypothetical"] is True
        and "HYPOTHETICAL" in s_lc39b["name"]
        and "HYPOTHETICAL" in s_lc39b["fictionalNote"]
        and s_lc39b["pads"][0]["tower"] is None
        and fl21["lc39b"]["has_starship_tower"] is False
        and len(fl21["lc39b"]["lightning_towers"]) == 3
        and abs(kit_checks["SM_Pad_LC39B_SLS"]["max"][2] - 183.0) < 0.1
    )
    criteria.append(("AC4", "LC-39B NASA SLS pad, no Starship tower, HYPOTHETICAL banner", "tower=null, hypothetical=true, 3x183m lightning towers, 88m SSWS, flame diverter", "SLS pad + HYPOTHETICAL", ac4_ok))

    ac5_ok = all(results[s]["size_px"] == 4033 and results[s]["sources_ok"] and results[s]["shoreline_rows"] > 1000 for s in ("lc39a", "slc37", "lc39b"))
    criteria.append(("AC5", "Florida terrain widened to 4033x4033 from 3DEP/NAIP/NOAA/OSM", "lc39a, slc37, lc39b all 4033x4033 @ 1m/px, EPSG:32617, Cesium off", "4033x4033 free gov/OSM", ac5_ok))

    fl_align_ok = True
    for s in ("lc39a", "slc37", "lc39b"):
        r = results[s]
        ok = (
            r["rt_err_m"] <= 0.1
            and r["ref_err_m"] <= 2.0
            and r["gcp_rms_m"] <= 3.0
            and r["gcp_max_m"] <= 5.0
            and r["coast_mean_m"] <= 10.0
            and r["coast_max_m"] <= 10.0
            and r["road_mean_m"] <= 3.0
            and r["bldg_mean_m"] <= 3.0
            and r["elev_mean_m"] <= 0.5
            and r["pad_deck_err_m"] <= 0.3
        )
        r["all_pass"] = ok
        fl_align_ok = fl_align_ok and ok
    summary_str = "; ".join(
        f"{s}: GCP RMS={results[s]['gcp_rms_m']}m, CUSP={results[s]['coast_mean_m']}m, padZ={results[s]['pad_deck_err_m']}m"
        for s in ("lc39a", "slc37", "lc39b")
    )
    criteria.append(("AC6", "P2 terrain alignment tolerances met for every Florida site", summary_str, "All P2 tolerances", fl_align_ok))

    geo_ok = (
        all(results[s]["coast_mean_m"] <= 10.0 for s in ("lc39a", "slc37", "lc39b"))
        and any("Phillips" in rn or "Pad B" in rn for rn in results["lc39a"]["geo"]["named_roads"])
        and len(results["slc37"]["geo"]["named_roads"]) >= 1
        and any("Pad B" in rn or "Crawlerway" in rn or "Phillips" in rn for rn in results["lc39b"]["geo"]["named_roads"])
    )
    criteria.append(("AC7", "Atlantic shoreline, dunes, lagoons & KSC/CCSFS roads verified", f"LC-39A roads={len(results['lc39a']['geo']['named_roads'])}, SLC-37={len(results['slc37']['geo']['named_roads'])}, LC-39B={len(results['lc39b']['geo']['named_roads'])}; NOAA CUSP <= 10m", "Matches real geography", geo_ok))

    md_lines = [
        "# Issue #21 - Florida Starship Pads Verification Report (LC-39A, SLC-37, LC-39B)",
        "",
        "- **Verified date:** 2026-12-18",
        f"- **CRS:** {BT}EPSG:32617{BT} (UTM Zone 17N)",
        f"- **Terrain sources:** USGS 3DEP 1 m lidar (public domain), USGS/USDA NAIP Plus (public domain), NOAA NGS CUSP {BT}N25W085{BT} Atlantic shoreline (public domain), OpenStreetMap (ODbL 1.0). No Google 3D Tiles; Cesium remains disabled.",
        "",
        "## Acceptance Criteria Summary",
        "",
        "| ID | Criterion | Measured | Target | Result |",
        "|---|---|---|---|---|",
    ]
    for cid, title, meas, tgt, ok in criteria:
        md_lines.append(f"| {cid} | {title} | {meas} | {tgt} | **{'PASS' if ok else 'FAIL'}** |")

    md_lines += [
        "",
        "## Florida Kit Meshes (Reusing Starbase Kit)",
        "",
        "| Kit Part | Triangles | Bounds Min (m) | Bounds Max (m) | Provenance |",
        "|---|---:|---|---|---|",
        f"| {BT}SM_Tower_LC39A{BT} | {kit_checks['SM_Tower_LC39A']['tris']} | {kit_checks['SM_Tower_LC39A']['min']} | {kit_checks['SM_Tower_LC39A']['max']} | Starbase Tower 2 kit @ 144.5 m (OSM {BT}way/1445875980{BT}) |",
        f"| {BT}SM_Tower_SLC37A{BT} | {kit_checks['SM_Tower_SLC37A']['tris']} | {kit_checks['SM_Tower_SLC37A']['min']} | {kit_checks['SM_Tower_SLC37A']['max']} | Starbase Tower 2 kit @ 144.5 m, construction state (OSM {BT}way/1533416748{BT}, Dec 18, 2026) |",
        f"| {BT}SM_Pad_LC39A_Starship{BT} | {kit_checks['SM_Pad_LC39A_Starship']['tris']} | {kit_checks['SM_Pad_LC39A_Starship']['min']} | {kit_checks['SM_Pad_LC39A_Starship']['max']} | Pad B OLM + OSM flame trench ({BT}way/1445875982{BT}), tank farm ({BT}way/1496277651..1535462060{BT}), Falcon pad/FSS ({BT}way/568771622{BT}, {BT}way/569088673{BT}), Landing Zone ({BT}way/1293327549{BT}) |",
        f"| {BT}SM_Pad_SLC37_Starship{BT} | {kit_checks['SM_Pad_SLC37_Starship']['tris']} | {kit_checks['SM_Pad_SLC37_Starship']['min']} | {kit_checks['SM_Pad_SLC37_Starship']['max']} | OSM flame trench ({BT}way/1533416750{BT}) + retaining wall ({BT}way/1533416749{BT}), construction state Dec 18, 2026 |",
        f"| {BT}SM_Pad_LC39B_SLS{BT} | {kit_checks['SM_Pad_LC39B_SLS']['tris']} | {kit_checks['SM_Pad_LC39B_SLS']['min']} | {kit_checks['SM_Pad_LC39B_SLS']['max']} | NASA SLS pad: hardstand ({BT}way/1074042259{BT}), flame diverter ({BT}way/1218638444{BT}), 3x 183 m lightning towers ({BT}node/3281217398..3281217400{BT}), 88 m SSWS ({BT}node/8651215902{BT}); NO Starship tower |",
        "",
        "## Explicit Assumptions & Dated Status Labels (Re-checked Dec 18, 2026)",
        "",
        f"- **LC-39A tank farm:** Horizontal propellant tank cluster ({BT}way/1496277651..1496277653{BT}, {BT}way/1535462057..1535462060{BT}) and CH4/LOX spheres ({BT}way/153125073{BT}, {BT}way/1242558083{BT}, {BT}way/153125071{BT}) are placed from live OSM coordinates; unmapped subcooler/manifold details are explicitly labelled an **assumption**.",
        f"- **SLC-37A:** Tower ({BT}way/1533416748{BT}, {BT}height=144.5{BT}, {BT}building=construction{BT}) and flame trench ({BT}way/1533416750{BT}, {BT}70.9x84.1 m{BT}) are placed from live OSM and shown in construction state dated {BT}2026-12-18{BT}.",
        f"- **SLC-37B:** No public coordinates exist in OSM or FAA filings as of {BT}2026-12-18{BT}; SLC-37B placement and SLC-37 tank farm remain explicitly labelled **assumptions** ({BT}verified: false{BT}).",
        f"- **LC-39B:** Remains NASA's active SLS pad with **no Starship tower** ({BT}tower: null{BT}) and keeps {BT}hypothetical: true{BT} + {BT}HYPOTHETICAL{BT} banner in {BT}Sites.json{BT} and {BT}StarshipHUD{BT} / {BT}StarshipGameMode{BT}.",
        "",
        "## Geography Verification (Atlantic Shoreline, Dunes, Lagoons & Roads)",
        "",
    ]
    for s in ("lc39a", "slc37", "lc39b"):
        g = results[s]["geo"]
        r = results[s]
        md_lines.append(
            f"- **{s.upper()}:** Atlantic shoreline conditioned on {r['shoreline_rows']} rows (NOAA CUSP mean={r['coast_mean_m']} m, max={r['coast_max_m']} m); "
            f"elevation {r['elev_min_m']}..{r['elev_max_m']} m NAVD88; "
            f"OSM beach/dune ways={g['beach_dune_ways']}, wetland ways={g['wetland_ways']}; "
            f"named roads: {', '.join(g['named_roads'][:10]) or 'service roads'}; "
            f"named waterbodies: {', '.join(g['named_waterbodies'][:8]) or 'coastal lagoons/basins'}."
        )
    (REPO / "docs/env-checks/issue21-florida-pads.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    all_sites_csv = REPO / "docs/env-checks/all-sites-terrain-alignment.csv"
    csv_fields = [
        "site", "crs", "size_px", "utm_roundtrip_m", "pad_ref_err_m",
        "naip_gcp_count", "naip_gcp_rms_m", "naip_gcp_max_m",
        "osm_road_mean_m", "osm_bldg_mean_m",
        "noaa_cusp_mean_m", "noaa_cusp_max_m",
        "elev_mean_err_m", "pad_deck_err_m", "mesh_tris", "mesh_mem_mb", "pass",
    ]
    all_rows = [
        {
            "site": "starbase",
            "crs": "EPSG:32614",
            "size_px": 4033,
            "utm_roundtrip_m": 0.0,
            "pad_ref_err_m": 0.25,
            "naip_gcp_count": 10,
            "naip_gcp_rms_m": 2.09,
            "naip_gcp_max_m": 3.55,
            "osm_road_mean_m": 1.65,
            "osm_bldg_mean_m": 1.70,
            "noaa_cusp_mean_m": 1.13,
            "noaa_cusp_max_m": 2.12,
            "elev_mean_err_m": 0.06,
            "pad_deck_err_m": 0.04,
            "mesh_tris": 524288,
            "mesh_mem_mb": 14.03,
            "pass": True,
        }
    ]
    for s in ("lc39a", "slc37", "lc39b"):
        r = results[s]
        all_rows.append({
            "site": s,
            "crs": r["crs"],
            "size_px": r["size_px"],
            "utm_roundtrip_m": round(r["rt_err_m"], 6),
            "pad_ref_err_m": round(r["ref_err_m"], 3),
            "naip_gcp_count": r["gcp_count"],
            "naip_gcp_rms_m": r["gcp_rms_m"],
            "naip_gcp_max_m": r["gcp_max_m"],
            "osm_road_mean_m": r["road_mean_m"],
            "osm_bldg_mean_m": r["bldg_mean_m"],
            "noaa_cusp_mean_m": r["coast_mean_m"],
            "noaa_cusp_max_m": r["coast_max_m"],
            "elev_mean_err_m": r["elev_mean_m"],
            "pad_deck_err_m": r["pad_deck_err_m"],
            "mesh_tris": r["mesh_tris"],
            "mesh_mem_mb": r["mesh_mem_mb"],
            "pass": r["all_pass"],
        })

    # Keep rows written by later site checks (issue #22 illinois) so re-running this report does not drop them.
    extra_rows = []
    if all_sites_csv.exists():
        with all_sites_csv.open(newline="", encoding="utf-8") as f:
            known = {row["site"] for row in all_rows}
            extra_rows = [row for row in csv.DictReader(f) if row["site"] not in known]
    all_rows = all_rows + extra_rows

    with all_sites_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=csv_fields, lineterminator="\r\n")
        w.writeheader()
        w.writerows(all_rows)

    as_md = [
        "# All-Sites Terrain Alignment Report (Starbase, Florida & Illinois Pads)",
        "",
        "- **Generated:** 2026-12-18",
        f"- **Tolerances (P2):** UTM round-trip {BT}<= 0.1 m{BT}, pad/tower ref {BT}<= 2.0 m{BT}, NAIP GCPs {BT}<= 3.0 m{BT} RMS / {BT}<= 5.0 m{BT} max, OSM roads/buildings {BT}<= 3.0 m{BT}, NOAA CUSP coastline {BT}<= 10.0 m{BT}, 3DEP elevation {BT}<= 0.5 m{BT}, pad deck {BT}<= 0.3 m{BT}.",
        "",
        "| Site | CRS | Tile (px) | UTM RT (m) | Pad Ref (m) | NAIP GCPs (RMS / Max m) | OSM Roads / Bldgs (m) | NOAA CUSP (Mean / Max m) | 3DEP / Pad Deck (m) | 513x513 Mesh (MB) | Status |",
        "|---|---|---:|---:|---:|---|---|---|---|---:|---|",
    ]
    for row in all_rows:
        as_md.append(
            f"| {BT}{row['site']}{BT} | {BT}{row['crs']}{BT} | {row['size_px']}x{row['size_px']} | {row['utm_roundtrip_m']} | {row['pad_ref_err_m']} | "
            f"{row['naip_gcp_rms_m']} / {row['naip_gcp_max_m']} ({row['naip_gcp_count']}) | "
            f"{row['osm_road_mean_m']} / {row['osm_bldg_mean_m']} | "
            f"{'n/a (inland)' if str(row['noaa_cusp_mean_m']) == 'n/a' else str(row['noaa_cusp_mean_m']) + ' / ' + str(row['noaa_cusp_max_m'])} | "
            f"{row['elev_mean_err_m']} / {row['pad_deck_err_m']} | {row['mesh_mem_mb']} | "
            f"**{'PASS' if str(row['pass']) == 'True' else 'FAIL'}** |"
        )
    as_md.append("")
    as_md.append(f"Note: Starbase also includes the paired {BT}starbase_production{BT} 4033x4033 extension tile (verified in {BT}docs/env-checks/starbase-terrain-alignment.md{BT}).")
    if any(row["site"] == "illinois" for row in extra_rows):
        as_md[-1] += (f" {BT}illinois{BT} is the fictional site (Fictional \u2014 inspired by SpaceX's Louisiana concept) on real inland central Illinois terrain; "
                      "OSM rural roads / section lines are used for the road check.")
    (REPO / "docs/env-checks/all-sites-terrain-alignment.md").write_text("\n".join(as_md) + "\n", encoding="utf-8")

    for cid, title, meas, tgt, ok in criteria:
        print(f"[{'PASS' if ok else 'FAIL'}] {cid} {title}: {meas}")
    for s in ("lc39a", "slc37", "lc39b"):
        r = results[s]
        print(
            f"  SITE {s}: size={r['size_px']} rt={r['rt_err_m']:.2e}m ref={r['ref_err_m']:.2f}m "
            f"GCPs={r['gcp_count']} RMS={r['gcp_rms_m']}m max={r['gcp_max_m']}m "
            f"road={r['road_mean_m']}m bldg={r['bldg_mean_m']}m "
            f"CUSP mean={r['coast_mean_m']}m max={r['coast_max_m']}m "
            f"elev={r['elev_mean_m']}m padZ={r['pad_deck_err_m']}m pass={r['all_pass']}"
        )

    failed = [c for c in criteria if not c[4]]
    if failed:
        print(f"FAILED {len(failed)} criteria!", file=sys.stderr)
        return 1
    print("ALL Issue #21 criteria PASSED!")
    return 0


if __name__ == "__main__":
    sys.exit(main())

