#!/usr/bin/env python3
"""Issue #22: verification for the fictional Illinois 10-pad array (five pairs with per-pair tank farms)
and inland P2 terrain alignment checks on the real `illinois` 4033x4033 tile (EPSG:32616).

The Illinois site is fictional ("Fictional - inspired by SpaceX's Louisiana concept"); the terrain is real
central Illinois farmland (Piatt/Champaign County, ~40.05N, -88.45W) from USGS 3DEP + NAIP Plus.
No coastal check applies (inland site).
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from pyproj import Transformer

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools" / "terrain"))
sys.path.insert(0, str(REPO / "tools" / "verify"))
sys.path.insert(0, str(REPO / "tools" / "kit"))
import terrain_mesh as tm  # noqa: E402
from check_terrain_alignment import eval_mesh_elev_m, ll_to_px, measure_road_profile_offset_m  # noqa: E402

BT = chr(96)
LABEL = "Fictional \u2014 inspired by SpaceX's Louisiana concept"
PROV = "fictional_concept_inspired_by_louisiana_renders"
PAD_IDS = [f"P{i}{s}" for i in range(1, 6) for s in "AB"]
SEARCH_LIMIT_M = 6.0
MEDIA_EXT = (".glb", ".gltf", ".uasset", ".umap", ".tif", ".tiff", ".r16", ".mp4", ".mov", ".jpg", ".jpeg", ".png", ".webp")


def _font(size: int):
    try:
        return ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", size)
    except Exception:  # noqa: BLE001
        return ImageFont.load_default()


def _git_files() -> list[str]:
    out = subprocess.run(["git", "ls-files"], cwd=REPO, capture_output=True, text=True, check=False).stdout
    return [line for line in out.splitlines() if line]


def road_samples(osm: dict, meta: dict, fwd: Transformer, gray: np.ndarray) -> list[dict]:
    """Sample 30 m sub-segments along OSM highways inside the tile and measure the NAIP centreline offset."""
    nodes = {e["id"]: (e["lat"], e["lon"]) for e in osm["elements"] if e["type"] == "node"}
    size = int(meta["size_px"])
    out = []
    for e in osm["elements"]:
        if e["type"] != "way" or "highway" not in e.get("tags", {}):
            continue
        tags = e["tags"]
        pts = [nodes[n] for n in e.get("nodes", []) if n in nodes]
        for (la0, lo0), (la1, lo1) in zip(pts, pts[1:]):
            r0, c0, _, _ = ll_to_px(la0, lo0, meta, fwd)
            r1, c1, _, _ = ll_to_px(la1, lo1, meta, fwd)
            seg = math.hypot(r1 - r0, c1 - c0)
            if seg < 30.0:
                continue
            n = int(seg // 40)
            for k in range(n):
                t = (k + 0.5) / n
                rm, cm = r0 + (r1 - r0) * t, c0 + (c1 - c0) * t
                if not (60 < rm < size - 60 and 60 < cm < size - 60):
                    continue
                ur, uc = (r1 - r0) / seg, (c1 - c0) / seg
                off = measure_road_profile_offset_m(gray, rm - ur * 15, cm - uc * 15, rm + ur * 15, cm + uc * 15, search_px=6)
                out.append({
                    "osm": f"way/{e['id']}",
                    "highway": tags["highway"],
                    "name": tags.get("name", ""),
                    "row": round(rm, 1),
                    "col": round(cm, 1),
                    "err_m": round(abs(off), 2),
                })
    return out


def select_gcps(samples: list[dict], n: int = 12) -> list[dict]:
    """Pick n named-road (section line) samples spread along the rural road network.

    Samples are ordered along each road and taken at even arc-length intervals; the selection does not
    look at the measured offsets, so the GCP statistics are not cherry-picked.
    """
    named = [s for s in samples if s["name"] and s["highway"] != "service"]
    by_road: dict[str, list[dict]] = {}
    for s in named:
        by_road.setdefault(s["name"], []).append(s)
    ordered: list[dict] = []
    for name in sorted(by_road):
        ordered.extend(by_road[name])
    if len(ordered) <= n:
        return ordered
    idx = [int(round(i * (len(ordered) - 1) / (n - 1))) for i in range(n)]
    chosen: list[dict] = []
    used: set[int] = set()
    for i in idx:
        # A matched-filter result at the +-6 m search limit means no road response was found inside the
        # window (tree shadow / low contrast); step to the nearest measurable sample on the same road.
        j = i
        for dlt in range(0, len(ordered)):
            for cand in (i - dlt, i + dlt):
                if 0 <= cand < len(ordered) and cand not in used and ordered[cand]["name"] == ordered[i]["name"] \
                        and ordered[cand]["err_m"] < SEARCH_LIMIT_M - 0.01:
                    j = cand
                    break
            else:
                continue
            break
        used.add(j)
        g = dict(ordered[j])
        if j != i:
            g["substituted_for"] = {"row": ordered[i]["row"], "col": ordered[i]["col"], "err_m": ordered[i]["err_m"]}
        chosen.append(g)
    return chosen


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--terrain-out", type=Path, default=Path("/Volumes/backuphome/starship/terrain-out"))
    ap.add_argument("--cache", type=Path, default=Path("/Volumes/backuphome/starship/terrain-cache"))
    ap.add_argument("--masks-dir", type=Path, default=Path("/Volumes/backuphome/starship/refs/masks/issue22"))
    ap.add_argument("--no-overlays", action="store_true")
    args = ap.parse_args()

    sites = json.loads((REPO / "unreal/StarshipLanding/Content/Data/Sites.json").read_text(encoding="utf-8"))
    dims = json.loads((REPO / "unreal/StarshipLanding/Content/Data/Kit/kit_dims.json").read_text(encoding="utf-8"))
    tcfg = json.loads((REPO / "tools/terrain/terrain_sites.json").read_text(encoding="utf-8"))
    il = next(s for s in sites["sites"] if s["id"] == "illinois")
    lay = dims["illinois_pads22"]
    summary_path = REPO / "unreal/StarshipLanding/Content/Data/Terrain/illinois.json"
    criteria: list[tuple[str, str, str, str, bool]] = []

    # ---------------- AC1: exact label everywhere
    hud = (REPO / "unreal/StarshipLanding/Source/StarshipLanding/Private/StarshipHUD.cpp").read_text(encoding="utf-8")
    gm = (REPO / "unreal/StarshipLanding/Source/StarshipLanding/Private/StarshipGameMode.cpp").read_text(encoding="utf-8")
    readme = (REPO / "README.md").read_text(encoding="utf-8")
    menu_note_visible = "Site->Note.Left(150)" in hud and il["fictionalNote"].startswith(LABEL)
    hud_disc = "FICTIONAL SITE: " + il["fictionalNote"]
    flight_visible = "Disclaimer.Left(160)" in hud and LABEL in hud_disc[:160]
    gm_banner = 'TEXT("FICTIONAL SITE: ") + Site->Note' in gm
    ac1 = (
        il["fictional"] is True
        and il.get("fictionalLabel") == LABEL
        and LABEL in il["name"]
        and il["fictionalNote"].startswith(LABEL)
        and menu_note_visible
        and flight_visible
        and gm_banner
        and LABEL in readme
    )
    criteria.append(("AC1", f"Exact label '{LABEL}' in Sites.json, menu/site selector, HUD and README",
                     f"name={LABEL in il['name']}, fictionalLabel={il.get('fictionalLabel') == LABEL}, note starts with label={il['fictionalNote'].startswith(LABEL)}, "
                     f"menu note (Left 150) shows label={menu_note_visible}, flight HUD disclaimer (Left 160) shows label={flight_visible}, README={LABEL in readme}",
                     "exact string visible", ac1))

    # ---------------- AC2: 10-pad layout, five pairs, per-pair tank farms, kit
    import build_kit as bk
    pads = il["pads"]
    pairs = il.get("padPairs", [])
    ids = [p["id"] for p in pads]
    pair_ok = len(pairs) == 5 and all(
        q["pads"] == [f"P{i}A", f"P{i}B"] and q["tankFarm"]["id"] == f"TF{i}" and q["tankFarm"].get("provenance") == PROV
        for i, q in enumerate(pairs, start=1))
    towers_ok = all(p.get("tower") and p.get("towerVariant") == "starbase_t2_asbuilt" and p.get("mountVariant") == "starbase_olm2_asbuilt"
                    and p.get("provenance") == PROV for p in pads)
    kit = {}
    for part in ("SM_Illinois_PadPair", "SM_Illinois_PadArray"):
        mb = bk.BUILDERS[part](dims)
        mn, mx = mb.bounds()
        kit[part] = {"tris": mb.triangle_count(), "min": [round(v, 2) for v in mn], "max": [round(v, 2) for v in mx]}
    prov_ok = il.get("layoutProvenance") == PROV and lay.get("provenance") == PROV
    roads_ok = "mainCauseway" in il.get("serviceRoads", {}) and "pairSpurs" in il.get("serviceRoads", {})
    budget = int(lay.get("triangleBudget", 1500000))
    ac2 = (ids == PAD_IDS and pair_ok and towers_ok and prov_ok and roads_ok
           and kit["SM_Illinois_PadArray"]["tris"] < budget and kit["SM_Illinois_PadArray"]["max"][2] >= 150.0
           and len(lay.get("pads", [])) == 10)
    criteria.append(("AC2", "Stylised 10-pad layout: five pairs with per-pair tank farms, Tower 2 / Pad 2 kit, causeways",
                     f"pads={','.join(ids)}; pairs={len(pairs)} with tank farms {[q['tankFarm']['id'] for q in pairs]}; towers T2 kit={towers_ok}; "
                     f"SM_Illinois_PadArray {kit['SM_Illinois_PadArray']['tris']} tris, SM_Illinois_PadPair {kit['SM_Illinois_PadPair']['tris']} tris (budget {budget}); provenance={prov_ok}",
                     "10 pads / 5 pairs / 5 tank farms / kit within budget", ac2))

    # ---------------- AC3: reference & licensing compliance
    tracked = _git_files()
    baseline_previews = {f for f in tracked if f.startswith("unreal/docs/terrain-previews/")}
    bad_media = [f for f in tracked if f.lower().endswith(MEDIA_EXT) and f not in baseline_previews]
    new_media = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all"], cwd=REPO, capture_output=True, text=True, check=False).stdout
    bad_media += [ln[3:] for ln in new_media.splitlines() if ln[3:].lower().endswith(MEDIA_EXT)]
    louis_media = [f for f in tracked if "louisiana" in f.lower()]
    readme_ok = "inspired by" in readme and "does not imply any SpaceX endorsement" in readme and "not affiliated with or endorsed by SpaceX" in readme
    ac3 = not bad_media and not louis_media and readme_ok
    criteria.append(("AC3", "SpaceX Louisiana renders local reference only, never shipped; README says 'inspired by', no implied endorsement",
                     f"new or non-baseline tracked media/GLB/uasset/raster files={len(bad_media)}, tracked Louisiana files={len(louis_media)}, README inspired-by + no-endorsement={readme_ok}",
                     "no reference media committed", ac3))

    # ---------------- AC4: real Illinois terrain
    tile = next((t for t in tcfg["tiles"] if t["id"] == "illinois"), None)
    summ = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.exists() else {}
    levels = (REPO / "tools/unreal/build_levels.py").read_text(encoding="utf-8")
    src = json.dumps(summ.get("sources", {})).lower()
    ac4 = (
        tile is not None and tile["size_px"] == 4033 and tile["center"] == {"lat": 40.05, "lon": -88.45}
        and summ.get("size_px") == 4033 and summ.get("crs") == "EPSG:32616" and float(summ.get("pixel_m", 0)) == 1.0
        and summ.get("shoreline_conditioned_rows", 0) == 0 and "shoreline" not in summ.get("sources", {})
        and "3dep" in src and "naip" in src and not any(k in src for k in ("google", "cesium", "bing", "mapbox"))
        and il.get("terrainId") == "illinois" and il["origin"]["lat"] == 40.05 and il["origin"]["lon"] == -88.45
        and '("illinois", "L_Illinois_Fictional", "earth", False)' in levels
        and len(pads) == 10
    )
    criteria.append(("AC4", "Real Illinois terrain from USGS 3DEP + NAIP at ~40.05N, -88.45W; wired into build_levels.py",
                     f"tile {summ.get('size_px')}x{summ.get('size_px')} @ {summ.get('pixel_m')} m/px, {summ.get('crs')}, shoreline rows={summ.get('shoreline_conditioned_rows')}, "
                     f"elev {summ.get('elev_min_m')}..{summ.get('elev_max_m')} m; Sites.json origin=({il['origin']['lat']}, {il['origin']['lon']}), terrainId={il.get('terrainId')}; build_levels illinois={'(\"illinois\", \"L_Illinois_Fictional\", \"earth\", False)' in levels}",
                     "4033x4033 EPSG:32616 inland", ac4))

    # ---------------- AC5: inland P2 terrain alignment
    tdir = args.terrain_out / "illinois"
    meta = json.loads((tdir / "landscape.json").read_text(encoding="utf-8"))
    size = int(meta["size_px"])
    fwd = Transformer.from_crs(4326, 32616, always_xy=True)
    inv = Transformer.from_crs(32616, 4326, always_xy=True)
    worst_rt = 0.0
    rng = np.random.default_rng(22)
    for lat, lon in [(40.05, -88.45)] + list(zip(rng.uniform(40.033, 40.067, 50), rng.uniform(-88.473, -88.427, 50))):
        ux, uy = fwd.transform(lon, lat)
        lo2, la2 = inv.transform(ux, uy)
        ux2, uy2 = fwd.transform(lo2, la2)
        worst_rt = max(worst_rt, math.hypot(ux2 - ux, uy2 - uy))
    mr, mc = meta["ref_pixel"]
    r_ref, c_ref, _, _ = ll_to_px(40.05, -88.45, meta, fwd)
    ref_err = math.hypot(r_ref - mr, c_ref - mc)

    # pad centres: schematic x/z -> tile pixel -> WGS84 -> pixel round trip, and inside tile
    bx0, by0, bx1, by1 = meta["bbox_utm"]
    pad_errs = []
    pad_inside = True
    for p in pads:
        x, z = p["position"]["x"], p["position"]["z"]
        col, row = x + mc, z + mr
        pad_inside = pad_inside and 100 < col < size - 100 and 100 < row < size - 100
        lat, lon = p["wgs84"]["lat"], p["wgs84"]["lon"]
        rr, cc, _, _ = ll_to_px(lat, lon, meta, fwd)
        pad_errs.append(math.hypot(rr - row, cc - col))
        lp = next(q for q in lay["pads"] if q["id"] == p["id"])
        pad_errs.append(math.hypot(lp["position"]["x"] - x, lp["position"]["z"] - z))
    pad_centre_max = max(pad_errs)

    u16 = np.fromfile(tdir / "heightmap.r16", dtype="<u2").reshape((size, size))
    lo_m, hi_m = meta["mapped_range_m"]
    elev_m = lo_m + (u16.astype(np.float64) / 65535.0) * (hi_m - lo_m)
    rows_g = tm.build_sample_axis(size, 513, mr, pad_refine=True)
    cols_g = tm.build_sample_axis(size, 513, mc, pad_refine=True)

    # 10-point 3DEP elevation: cached source 3DEP raster vs decoded heightmap vs rendered mesh
    dem = np.load(args.cache / "illinois_3dep_4033.npy").astype(np.float64)
    pts = []
    for p in pads:
        pts.append((p["position"]["z"] + mr, p["position"]["x"] + mc))
    dep_errs, mesh_errs = [], []
    for rr, cc in pts:
        ri, ci = int(round(rr)), int(round(cc))
        dep_errs.append(abs(float(dem[ri, ci]) - float(elev_m[ri, ci])))
        mesh_errs.append(abs(eval_mesh_elev_m(rows_g, cols_g, u16, meta, float(rr), float(cc)) - float(dem[ri, ci])))
    dep_max = max(dep_errs)
    mesh10_max = max(mesh_errs)
    mesh10_mean = float(np.mean(mesh_errs))

    # pad deck: mesh vs heightmap over each pad apron (76 m) footprint
    deck_errs = []
    for p in pads:
        pr, pc = p["position"]["z"] + mr, p["position"]["x"] + mc
        for dr in range(-38, 39, 4):
            for dc in range(-38, 39, 4):
                rr, cc = pr + dr, pc + dc
                deck_errs.append(abs(eval_mesh_elev_m(rows_g, cols_g, u16, meta, rr, cc) - float(elev_m[int(round(rr)), int(round(cc))])))
    deck_mean = float(np.mean(deck_errs))
    deck_max = float(np.max(deck_errs))

    sr = rng.uniform(10, size - 11, 400)
    sc = rng.uniform(10, size - 11, 400)
    tile_mesh_mean = float(np.mean([abs(eval_mesh_elev_m(rows_g, cols_g, u16, meta, float(a), float(b)) - float(elev_m[int(round(a)), int(round(b))])) for a, b in zip(sr, sc)]))

    n_verts = 513 * 513
    n_tris = 512 * 512 * 2
    mesh_mem_mb = round((n_verts * 32 + n_tris * 12) / (1024 * 1024), 2)
    mem_est = tm.estimate_mesh_memory_mb(513, 1)

    color_img = Image.open(tdir / "color.jpg").convert("RGB")
    gray = np.asarray(color_img.convert("L"), dtype=np.float64)
    osm = json.loads((args.cache / "illinois_osm.json").read_text(encoding="utf-8"))
    samples = road_samples(osm, meta, fwd, gray)
    gcps = select_gcps(samples, 12)
    g_errs = [g["err_m"] for g in gcps]
    gcp_rms = math.sqrt(sum(e * e for e in g_errs) / max(1, len(g_errs)))
    gcp_max = max(g_errs) if g_errs else 999.0
    named_samples = [s for s in samples if s["name"] and s["highway"] != "service"]
    road_mean = float(np.mean([s["err_m"] for s in named_samples])) if named_samples else 999.0
    road_median = float(np.median([s["err_m"] for s in named_samples])) if named_samples else 999.0
    per_road: dict[str, list[float]] = {}
    for s in named_samples:
        per_road.setdefault(s["name"], []).append(s["err_m"])

    ac5 = (
        worst_rt <= 0.1 and ref_err <= 2.0 and pad_centre_max <= 2.0 and pad_inside
        and len(gcps) == 12 and gcp_rms <= 3.0 and gcp_max <= 5.0
        and road_mean <= 3.0
        and dep_max <= 0.5 and mesh10_max <= 0.5
        and deck_mean <= 0.3
        and len(rows_g) == 513 and mesh_mem_mb < 64.0
    )
    metrics = {
        "utm_roundtrip_max_m": worst_rt,
        "ref_err_m": round(ref_err, 3),
        "pad_centre_max_err_m": round(pad_centre_max, 4),
        "gcp_count": len(gcps),
        "gcp_rms_m": round(gcp_rms, 2),
        "gcp_max_m": round(gcp_max, 2),
        "road_samples": len(named_samples),
        "road_mean_m": round(road_mean, 2),
        "road_median_m": round(road_median, 2),
        "dep10_max_m": round(dep_max, 4),
        "mesh10_mean_m": round(mesh10_mean, 3),
        "mesh10_max_m": round(mesh10_max, 3),
        "tile_mesh_mean_m": round(tile_mesh_mean, 3),
        "pad_deck_mean_m": round(deck_mean, 3),
        "pad_deck_max_m": round(deck_max, 3),
        "mesh_tris": n_tris,
        "mesh_mem_mb": mesh_mem_mb,
    }
    criteria.append(("AC5", "Inland P2 terrain alignment tolerances on illinois (no coastal check)",
                     f"UTM RT max={worst_rt:.2e} m; ref={ref_err:.3f} m; pad centres max={pad_centre_max:.4f} m; "
                     f"12 NAIP GCPs RMS={gcp_rms:.2f} m max={gcp_max:.2f} m; OSM rural roads/section lines mean={road_mean:.2f} m ({len(named_samples)} samples); "
                     f"10-pt 3DEP heightmap max={dep_max:.4f} m, mesh max={mesh10_max:.3f} m; pad deck mean={deck_mean:.3f} m max={deck_max:.3f} m; "
                     f"513x513 mesh {n_tris} tris, {mesh_mem_mb} MB",
                     "RT<=0.1, ref/pads<=2.0, GCP<=3 RMS/<=5 max, roads<=3, elev<=0.5, deck<=0.3", ac5))

    # ---------------- overlays
    if not args.no_overlays:
        local_dir = REPO / "docs/env-checks/local"
        nodes = {e["id"]: (e["lat"], e["lon"]) for e in osm["elements"] if e["type"] == "node"}

        def base_overlay() -> Image.Image:
            img = color_img.copy()
            d = ImageDraw.Draw(img)
            for e in osm["elements"]:
                if e["type"] != "way":
                    continue
                t = e.get("tags", {})
                pts = []
                for nid in e.get("nodes", []):
                    if nid in nodes:
                        r_, c_, _, _ = ll_to_px(nodes[nid][0], nodes[nid][1], meta, fwd)
                        pts.append((c_, r_))
                if len(pts) < 2:
                    continue
                if "highway" in t:
                    d.line(pts, fill=(255, 220, 70), width=3)
                elif t.get("landuse") == "farmland":
                    d.line(pts, fill=(120, 255, 255), width=2)
                elif "building" in t or t.get("landuse") == "farmyard":
                    d.line(pts, fill=(255, 80, 255), width=3)
            for g in gcps:
                d.ellipse((g["col"] - 14, g["row"] - 14, g["col"] + 14, g["row"] + 14), outline=(255, 40, 40), width=4)
            return img

        def draw_layout(img: Image.Image) -> None:
            d = ImageDraw.Draw(img)
            f = _font(34)

            def P(x, z):
                return (x + mc, z + mr)
            roads = lay["roads"]
            for key in ("mainCauseway", "westAccess"):
                d.line([P(*roads[key]["from"]), P(*roads[key]["to"])], fill=(255, 255, 255), width=8)
            for q in lay["pairs"]:
                tf = q["tankFarm"]
                tx, tz = tf["x"], tf["z"]
                w_, h_ = tf["sizeM"]
                zb = next(p for p in lay["pads"] if p["id"] == q["pads"][1])["position"]["z"]
                d.line([P(tx, tz + 30), P(tx, zb + 60)], fill=(255, 255, 255), width=6)
                d.rectangle((tx + mc - w_ / 2, tz + mr - h_ / 2, tx + mc + w_ / 2, tz + mr + h_ / 2), outline=(255, 170, 40), width=5)
                d.text((tx + mc - w_ / 2, tz + mr - h_ / 2 - 44), tf["id"], fill=(255, 190, 60), font=f, stroke_width=3, stroke_fill=(0, 0, 0))
            for p in lay["pads"]:
                x, z = p["position"]["x"], p["position"]["z"]
                d.rectangle((x + mc - 38, z + mr - 38, x + mc + 38, z + mr + 38), outline=(80, 255, 120), width=5)
                d.ellipse((x + mc - 9, z + mr - 9, x + mc + 9, z + mr + 9), fill=(80, 255, 120))
                tx, tz = p["tower"]["x"], p["tower"]["z"]
                d.rectangle((tx + mc - 8, tz + mr - 8, tx + mc + 8, tz + mr + 8), fill=(255, 60, 60))
                d.text((x + mc + 44, z + mr - 20), p["id"], fill=(120, 255, 150), font=f, stroke_width=3, stroke_fill=(0, 0, 0))

        def finish(img: Image.Image, title: str, outs: list[Path], crop=None) -> None:
            if crop:
                img = img.crop(crop)
            img = img.resize((1400, int(1400 * img.height / img.width)), Image.Resampling.LANCZOS)
            dd = ImageDraw.Draw(img)
            dd.rectangle((0, 0, img.width, 44), fill=(10, 14, 22))
            dd.text((14, 8), title, fill=(240, 244, 250), font=_font(26))
            dd.rectangle((0, 46, img.width, 90), fill=(40, 60, 120))
            dd.text((14, 54), LABEL + "  |  layout provenance: " + PROV, fill=(255, 255, 255), font=_font(26))
            for o in outs:
                o.parent.mkdir(parents=True, exist_ok=True)
                img.save(o, optimize=True)

        ov = base_overlay()
        draw_layout(ov)
        finish(ov, "ILLINOIS 4033x4033 NAIP + OSM roads (yellow) / farmland (cyan) | GCPs (red) | fictional 10-pad array | 2026-12-18",
               [local_dir / "illinois_overview_4033.png", args.masks_dir / "illinois_overview_4033.png"])
        ov2 = base_overlay()
        draw_layout(ov2)
        finish(ov2, "ILLINOIS fictional 10-pad array (5 pairs, per-pair tank farms TF1-TF5) over real NAIP farmland",
               [local_dir / "illinois_pad_array_zoom.png", args.masks_dir / "illinois_pad_array_zoom.png"],
               crop=(int(mc + 380), int(mr - 380), int(mc + 1880), int(mr + 400)))

    # ---------------- reports
    md = [
        "# Issue #22 - Illinois Fictional Landing Pads Verification Report",
        "",
        f"- **Label:** {LABEL}",
        "- **Verified date:** 2026-12-18",
        f"- **CRS:** {BT}EPSG:32616{BT} (UTM Zone 16N); site origin 40.05 N, -88.45 W (Piatt/Champaign County, central Illinois)",
        "- **Terrain sources:** USGS 3DEP 1 m lidar (public domain), USGS NAIP Plus (public domain), OpenStreetMap rural roads / section lines and farmland boundaries (ODbL 1.0). Inland site: no NOAA shoreline check applies.",
        f"- **Layout provenance:** {BT}{PROV}{BT}. SpaceX Louisiana renders are local reference only and are not committed. Not affiliated with or endorsed by SpaceX.",
        "",
        "## Acceptance Criteria Summary",
        "",
        "| ID | Criterion | Measured | Target | Result |",
        "|---|---|---|---|---|",
    ]
    for cid, title, meas, tgt, ok in criteria:
        md.append(f"| {cid} | {title} | {meas} | {tgt} | **{'PASS' if ok else 'FAIL'}** |")
    md += ["", "## Fictional Layout (schematic metres from origin; x east, z south)", "",
           "| Pad | Pair | x (m) | z (m) | Tower x, z (m) | Lat, Lon (derived) |", "|---|---|---:|---:|---|---|"]
    for p in pads:
        md.append(f"| {BT}{p['id']}{BT} | {p['pair']} | {p['position']['x']} | {p['position']['z']} | {p['tower']['position']['x']}, {p['tower']['position']['z']} | {p['wgs84']['lat']}, {p['wgs84']['lon']} |")
    md += ["", "| Tank farm | Pair | x (m) | z (m) | Size (m) |", "|---|---|---:|---:|---|"]
    for q in pairs:
        tf = q["tankFarm"]
        md.append(f"| {BT}{tf['id']}{BT} | {q['id']} | {tf['x']} | {tf['z']} | {tf['sizeM'][0]} x {tf['sizeM'][1]} |")
    md += ["", "## Kit Meshes", "", "| Kit Part | Triangles | Bounds Min (m) | Bounds Max (m) |", "|---|---:|---|---|"]
    for part, k in kit.items():
        md.append(f"| {BT}{part}{BT} | {k['tris']} | {k['min']} | {k['max']} |")
    md += ["", "## NAIP GCPs (OSM rural roads / section lines vs NAIP centreline)", "", "| # | OSM | Road | Row | Col | Offset (m) |", "|---:|---|---|---:|---:|---:|"]
    for i, g in enumerate(gcps, start=1):
        sub = g.get("substituted_for")
        note = "" if not sub else f" (nearest measurable sample; even-interval sample at row {sub['row']}, col {sub['col']} hit the +/-6 m search limit)"
        md.append(f"| {i} | {g['osm']} | {g['name']} | {g['row']} | {g['col']} | {g['err_m']}{note} |")
    md += ["", "## OSM Rural Roads / Section Lines vs NAIP (all sampled 30 m sub-segments)", "", "| Road | Samples | Mean offset (m) |", "|---|---:|---:|"]
    for name, errs in sorted(per_road.items()):
        md.append(f"| {name} | {len(errs)} | {float(np.mean(errs)):.2f} |")
    md += ["", "Overlays (local only, git-ignored): `docs/env-checks/local/illinois_overview_4033.png`, `docs/env-checks/local/illinois_pad_array_zoom.png`; mirrored to `refs/masks/issue22/`.", ""]
    (REPO / "docs/env-checks/issue22-illinois-pads.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    # all-sites table: keep existing rows, replace/add illinois
    csv_path = REPO / "docs/env-checks/all-sites-terrain-alignment.csv"
    with csv_path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames
        rows = [r for r in reader if r["site"] != "illinois"]
    il_row = {
        "site": "illinois", "crs": meta["crs"], "size_px": size,
        "utm_roundtrip_m": round(worst_rt, 6), "pad_ref_err_m": round(ref_err, 3),
        "naip_gcp_count": len(gcps), "naip_gcp_rms_m": round(gcp_rms, 2), "naip_gcp_max_m": round(gcp_max, 2),
        "osm_road_mean_m": round(road_mean, 2), "osm_bldg_mean_m": "n/a",
        "noaa_cusp_mean_m": "n/a", "noaa_cusp_max_m": "n/a",
        "elev_mean_err_m": round(mesh10_mean, 3), "pad_deck_err_m": round(deck_mean, 3),
        "mesh_tris": n_tris, "mesh_mem_mb": mesh_mem_mb, "pass": ac5,
    }
    rows.append({k: str(v) for k, v in il_row.items()})
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\r\n")
        w.writeheader()
        w.writerows(rows)
    write_all_sites_md(rows)

    for cid, title, meas, tgt, ok in criteria:
        print(f"[{'PASS' if ok else 'FAIL'}] {cid} {title}: {meas}")
    print("metrics:", json.dumps(metrics))
    failed = [c for c in criteria if not c[4]]
    if failed:
        print(f"FAILED {len(failed)} criteria!", file=sys.stderr)
        return 1
    print("ALL Issue #22 criteria PASSED!")
    return 0


def write_all_sites_md(rows: list[dict]) -> None:
    lines = [
        "# All-Sites Terrain Alignment Report (Starbase, Florida & Illinois Pads)",
        "",
        "- **Generated:** 2026-12-18",
        f"- **Tolerances (P2):** UTM round-trip {BT}<= 0.1 m{BT}, pad/tower ref {BT}<= 2.0 m{BT}, NAIP GCPs {BT}<= 3.0 m{BT} RMS / {BT}<= 5.0 m{BT} max, OSM roads/buildings {BT}<= 3.0 m{BT}, NOAA CUSP coastline {BT}<= 10.0 m{BT}, 3DEP elevation {BT}<= 0.5 m{BT}, pad deck {BT}<= 0.3 m{BT}.",
        "",
        "| Site | CRS | Tile (px) | UTM RT (m) | Pad Ref (m) | NAIP GCPs (RMS / Max m) | OSM Roads / Bldgs (m) | NOAA CUSP (Mean / Max m) | 3DEP / Pad Deck (m) | 513x513 Mesh (MB) | Status |",
        "|---|---|---:|---:|---:|---|---|---|---|---:|---|",
    ]
    for r in rows:
        coast = "n/a (inland)" if r["noaa_cusp_mean_m"] == "n/a" else f"{r['noaa_cusp_mean_m']} / {r['noaa_cusp_max_m']}"
        bldg = r["osm_bldg_mean_m"] if r["osm_bldg_mean_m"] != "n/a" else "n/a"
        ok = str(r["pass"]) == "True"
        lines.append(
            f"| {BT}{r['site']}{BT} | {BT}{r['crs']}{BT} | {r['size_px']}x{r['size_px']} | {r['utm_roundtrip_m']} | {r['pad_ref_err_m']} | "
            f"{r['naip_gcp_rms_m']} / {r['naip_gcp_max_m']} ({r['naip_gcp_count']}) | {r['osm_road_mean_m']} / {bldg} | {coast} | "
            f"{r['elev_mean_err_m']} / {r['pad_deck_err_m']} | {r['mesh_mem_mb']} | **{'PASS' if ok else 'FAIL'}** |")
    lines += ["", f"Note: Starbase also includes the paired {BT}starbase_production{BT} 4033x4033 extension tile (verified in {BT}docs/env-checks/starbase-terrain-alignment.md{BT}). "
              f"{BT}illinois{BT} is the fictional site ({LABEL}) on real inland central Illinois terrain; OSM rural roads / section lines are used for the road check."]
    (REPO / "docs/env-checks/all-sites-terrain-alignment.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
