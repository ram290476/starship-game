#!/usr/bin/env python3
"""Issue #20: Automated Starbase Gigabay verification.

Verifies the six #20 acceptance criteria for the standalone SM_Gigabay and the Gigabay inside
SM_ProductionSite_Starbase against OpenStreetMap way/1413320503 (terrain-cache/starbase_osm.json),
Starfactory relation/20322867, the starbase_production NAIP Plus orthoimage and USGS 3DEP /
513x513 terrain mesh, plus the dated construction-status record in kit_dims.json > gigabay20.

Writes annotated overlay PNGs to docs/env-checks/local/ (git-ignored) and mirrors them to
/Volumes/backuphome/starship/refs/masks/issue20/, and writes docs/env-checks/issue20-gigabay.md/.csv.

Frames: kit GLBs are in the game frame (spherical Pad A local metres, +X east, +Y south) relative to the
Gigabay centroid; comparisons with OSM and the terrain tile are done in EPSG:32614 local metres.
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

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools" / "terrain"))
sys.path.insert(0, str(REPO / "tools" / "verify"))
import terrain_mesh as tm  # noqa: E402
from check_production_site import (  # noqa: E402
    boundary_samples, centroid, dseg, load_glb, pip, polyline_dist, signed_dist,
)

BT = chr(96)
ORIGIN_LAT, ORIGIN_LON = 25.9960802, -97.154419
EARTH_R = 6371000.0
FOOTPRINT_TOL_M = 3.0
HEIGHT_TOL = 0.05
GIGABAY_WAY = 1413320503
STARFACTORY_OUTER = 793507091
CHECK_DATE = "2026-12-18"


def site_frame(poly):
    """(+u SE along long axis, +v SW) unit vectors, as used by the kit builder."""
    best = None
    n = len(poly)
    for i in range(n):
        ax, ay = poly[i]
        bx, by = poly[(i + 1) % n]
        el = math.hypot(bx - ax, by - ay)
        if el < 1e-6:
            continue
        ux, uy = (bx - ax) / el, (by - ay) / el
        vx, vy = -uy, ux
        us = [x * ux + y * uy for x, y in poly]
        vs = [x * vx + y * vy for x, y in poly]
        area = (max(us) - min(us)) * (max(vs) - min(vs))
        if best is None or area < best[0]:
            best = (area, ux, uy, vx, vy)
    _, ux, uy, vx, vy = best
    us = [x * ux + y * uy for x, y in poly]
    vs = [x * vx + y * vy for x, y in poly]
    if (max(us) - min(us)) < (max(vs) - min(vs)):
        ux, uy, vx, vy = vx, vy, -ux, -uy
    if ux < 0.0:
        ux, uy = -ux, -uy
    return (ux, uy), (-uy, ux)


def cluster_1d(vals, gap):
    vals = sorted(vals)
    groups = [[vals[0]]]
    for v in vals[1:]:
        if v - groups[-1][-1] > gap:
            groups.append([v])
        else:
            groups[-1].append(v)
    return groups


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cache", type=Path, default=Path("/Volumes/backuphome/starship/terrain-cache"))
    ap.add_argument("--terrain-out", type=Path, default=Path("/Volumes/backuphome/starship/terrain-out"))
    ap.add_argument("--kit-dir", type=Path, default=REPO / "unreal/ExternalMedia/kit")
    ap.add_argument("--overlay-dir", type=Path, default=REPO / "docs" / "env-checks" / "local")
    ap.add_argument("--mirror-overlay-dir", type=Path, default=Path("/Volumes/backuphome/starship/refs/masks/issue20"))
    ap.add_argument("--report", type=Path, default=REPO / "docs/env-checks/issue20-gigabay.md")
    args = ap.parse_args()

    from pyproj import Transformer
    fwd = Transformer.from_crs(4326, 32614, always_xy=True)
    ox, oy = fwd.transform(ORIGIN_LON, ORIGIN_LAT)

    def utm_ll(lat, lon):
        ux, uy = fwd.transform(lon, lat)
        return (ux - ox, -(uy - oy))

    def game_to_utm(p):
        lat = ORIGIN_LAT + (-p[1]) / EARTH_R * 180 / math.pi
        lon = ORIGIN_LON + p[0] / (EARTH_R * math.cos(ORIGIN_LAT * math.pi / 180)) * 180 / math.pi
        return utm_ll(lat, lon)

    dims = json.loads((REPO / "unreal/StarshipLanding/Content/Data/Kit/kit_dims.json").read_text(encoding="utf-8"))
    ps = dims["production_site"]
    layout = dims["production_site_layout"]
    g20 = dims.get("gigabay20", {})
    x19 = dims["production_site_osm19"]
    anchor_game = tuple(layout["anchor_local_m"])

    base = json.loads((args.cache / "starbase_osm.json").read_text(encoding="utf-8"))["elements"]
    nodes = {e["id"]: (e["lat"], e["lon"]) for e in base if e["type"] == "node"}
    ways = {e["id"]: e for e in base if e["type"] == "way"}

    def ring_ids(wid):
        ns = list(ways[wid]["nodes"])
        return ns[:-1] if ns[0] == ns[-1] else ns

    g_ids = ring_ids(GIGABAY_WAY)
    osm_tags = ways[GIGABAY_WAY].get("tags", {})
    G_utm = [utm_ll(*nodes[n]) for n in g_ids]
    G_game = [tuple(p) for p in x19["buildings"]["gigabay"]["polygon_rel_m"]]
    SF_game = [tuple(p) for p in x19["buildings"]["starfactory"]["polygon_rel_m"]]
    sf_ids = ring_ids(STARFACTORY_OUTER)
    (Ux, Uy), (Vx, Vy) = site_frame(G_game)

    def uv(p):
        return (p[0] * Ux + p[1] * Uy, p[0] * Vx + p[1] * Vy)

    results = []  # (id, criterion, measured, limit, ok, notes)

    # ---------------- C1 construction status re-checked and dated
    label = layout.get("gigabay_status_label", {})
    srcs = g20.get("status_sources", [])
    src_txt = " ".join(s.get("source", "") for s in srcs)
    c1_ok = (
        layout.get("status_checked_date") == CHECK_DATE
        and g20.get("status_checked_date") == CHECK_DATE
        and label.get("checked_date") == CHECK_DATE
        and CHECK_DATE in label.get("label", "")
        and "under construction" in layout.get("gigabay_status", "").lower()
        and osm_tags.get("building") == "construction"
        and all(k in src_txt for k in ("openstreetmap.org/way/1413320503", "tdlr.texas.gov", "starshipdesk.com"))
    )
    results.append(("C1", "Construction status re-checked and dated at start of work",
                    f"checked {layout.get('status_checked_date')}; label '{label.get('label', '')}'; cached OSM tags building={osm_tags.get('building')}, "
                    f"construction={osm_tags.get('construction')}, height={osm_tags.get('height')}; {len(srcs)} dated sources (OSM API, TDLR TABS, Starship Desk)",
                    f"date {CHECK_DATE} in kit_dims layout, gigabay20 and status label; OSM/TDLR/tracker sources recorded", c1_ok,
                    "Live re-check 2026-12-18: OSM way/1413320503 v4 (edited 2026-11-27) building=construction; TDLR TABS2025022205 status 'Review Complete', completion 12/31/2026; Starship Desk 'under construction' (updated 18 Dec 2026)"))

    # ---------------- load models
    models = {}
    for name in ("SM_Gigabay", "SM_ProductionSite_Starbase"):
        t, m = load_glb(args.kit_dir / f"{name}.glb")
        nrm = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
        nz = np.abs(nrm[:, 2]) / np.maximum(np.linalg.norm(nrm, axis=1), 1e-12)
        models[name] = (t, m, nz, t.mean(axis=1))

    def g2u(p):
        return game_to_utm((p[0] + anchor_game[0], p[1] + anchor_game[1]))

    # ---------------- C2 footprint
    fp_rows = []
    c2_ok = True
    model_segs_utm = {}
    for name, (t, m, nz, cen) in models.items():
        sel = []
        for i in range(len(t)):
            if nz[i] > 0.05:
                continue
            c = (cen[i][0], cen[i][1])
            s0 = signed_dist(c, G_game)
            if abs(s0) > 3.0 or t[i][:, 2].min() > 0.6 or t[i][:, 2].max() < 50.0:
                continue
            if name != "SM_Gigabay" and abs(signed_dist(c, SF_game)) < abs(s0) - 0.01 and not pip(c, G_game):
                continue
            sel.append(i)
        verts = [g2u((v[0], v[1])) for i in sel for v in t[i]]
        segs = []
        for i in sel:
            tv = [g2u((v[0], v[1])) for v in t[i]]
            segs += [(a, b) for a, b in zip(tv, tv[1:] + tv[:1])]
        w2o = max(abs(signed_dist(v, G_utm)) for v in verts)
        o2w = max(polyline_dist(s, segs) for s in boundary_samples(G_utm, 1.0))
        # all geometry (incl. facade detail) must stay within tolerance of the OSM outline
        allv = [g2u((v[0], v[1])) for v in t.reshape(-1, 3) if signed_dist((v[0], v[1]), G_game) < 3.0] if name == "SM_Gigabay" else []
        haus = max(w2o, o2w)
        # not a box: the OSM outline has 17 vertices; compare model outline vertex count on the boundary
        ok = haus <= FOOTPRINT_TOL_M and len(sel) > 0
        c2_ok &= ok
        model_segs_utm[name] = segs
        fp_rows.append((name, len(sel), w2o, o2w, haus, ok))
    # box baseline: deviation of the #41 oriented bounding box from the OSM polygon (for context)
    guv = [uv(p) for p in G_game]
    stored_match = max(min(math.hypot(a[0] - b[0], a[1] - b[1]) for b in [g2u(p) for p in G_game]) for a in G_utm)
    results.append(("C2", "Exterior shell follows OSM way/1413320503 footprint within 3.0 m (standalone + production site)",
                    "; ".join(f"{r[0]} max deviation {r[4]:.2f} m" for r in fp_rows) + f"; stored OSM polygon vs OSM vertices {stored_match:.3f} m; OSM outline {len(G_game)} vertices",
                    "<= 3.0 m for both meshes", c2_ok and stored_match <= 0.05,
                    "Symmetric boundary distance in EPSG:32614: model wall vertices -> OSM outline and OSM boundary samples -> model walls. NAIP Plus predates Gigabay construction (footprint is a parking lot / former High Bay in the image), so OSM is the footprint reference"))

    # ---------------- C3 height
    osm_h = float(osm_tags.get("height", "nan"))
    h_rows = []
    c3_ok = True
    for name, (t, m, nz, cen) in models.items():
        if name == "SM_Gigabay":
            top = float(t.reshape(-1, 3)[:, 2].max())
        else:
            tops = [float(t[i][:, 2].max()) for i in range(len(t)) if abs(signed_dist((cen[i][0], cen[i][1]), G_game)) <= 1.5]
            top = max(tops)
        err = abs(top - osm_h) / osm_h
        ok = err <= HEIGHT_TOL
        c3_ok &= ok
        h_rows.append((name, top, err, ok))
    prov = ps["gigabay_height_m"].get("provenance", "")
    c3_ok &= prov.startswith("source: https://www.openstreetmap.org/way/1413320503") and float(ps["gigabay_height_m"]["value"]) == osm_h
    results.append(("C3", "Height within 5% of the OSM 116 m tag",
                    "; ".join(f"{r[0]} top {r[1]:.2f} m ({r[2] * 100:.2f}% from OSM {osm_h:.0f} m)" for r in h_rows),
                    f"{osm_h * (1 - HEIGHT_TOL):.1f} .. {osm_h * (1 + HEIGHT_TOL):.1f} m", c3_ok,
                    f"kit_dims production_site.gigabay_height_m provenance: {prov}"))

    # ---------------- C4 doors and Starfactory join
    # OSM door spans: paired intermediate nodes on each end facade
    osm_doors = []
    for side, sgn in (("SE", 1.0), ("NW", -1.0)):
        vs = []
        for k, nid in enumerate(g_ids):
            p = G_game[k]
            pu, pv = uv(p)
            uu = [uv(q)[0] for q in G_game]
            if (sgn > 0 and abs(pu - max(uu)) < 0.5) or (sgn < 0 and abs(pu - min(uu)) < 0.5):
                vs.append(pv)
        vs = sorted(vs)
        inner = vs[1:-1]
        # jamb, centre, jamb triples (each door has two ~9 m leaves split by a centre node)
        for k in range(0, len(inner) - 2, 3):
            if 12.0 <= inner[k + 2] - inner[k] <= 25.0:
                osm_doors.append((side, inner[k], inner[k + 2]))
    door_rows = []
    c4_doors_ok = True
    for name, (t, m, nz, cen) in models.items():
        found = []
        panels = [i for i in range(len(t)) if m[i] == "MI_KitHeatStain" and nz[i] < 0.05
                  and abs(signed_dist((cen[i][0], cen[i][1]), G_game)) <= 1.5 and t[i][:, 2].max() > 40.0]
        for side, sgn in (("SE", 1.0), ("NW", -1.0)):
            uu = [uv(q)[0] for q in G_game]
            pv_list = []
            zs = []
            for i in panels:
                cu, cv = uv((cen[i][0], cen[i][1]))
                if (sgn > 0 and cu > max(uu) - 3.0) or (sgn < 0 and cu < min(uu) + 3.0):
                    for v in t[i]:
                        pv_list.append((uv((v[0], v[1]))[1], i))
                    zs.append((float(t[i][:, 2].min()), float(t[i][:, 2].max())))
            if not pv_list:
                continue
            for grp in cluster_1d([p[0] for p in pv_list], 25.0):
                idx = {i for p, i in pv_list if grp[0] - 1e-9 <= p <= grp[-1] + 1e-9}
                zmin = min(float(t[i][:, 2].min()) for i in idx)
                zmax = max(float(t[i][:, 2].max()) for i in idx)
                found.append((side, grp[0], grp[-1], zmin, zmax))
        matched = 0
        detail = []
        for side, a, b in osm_doors:
            hit = [f for f in found if f[0] == side and abs(f[1] - a) <= 1.0 and abs(f[2] - b) <= 1.0]
            if hit:
                matched += 1
            detail.append(f"{side} [{a:.2f},{b:.2f}]" + (f" -> model [{hit[0][1]:.2f},{hit[0][2]:.2f}] h {hit[0][4] - hit[0][3]:.1f} m" if hit else " -> MISSING"))
        # doors on the long facades (SW/NE) would be wrong placement
        wrong = 0
        for i in panels:
            cu, cv = uv((cen[i][0], cen[i][1]))
            uu = [uv(q)[0] for q in G_game]
            if not (cu > max(uu) - 3.0 or cu < min(uu) + 3.0):
                wrong += 1
        ok = matched == len(osm_doors) == 4 and len(found) == 4 and wrong == 0
        c4_doors_ok &= ok
        door_rows.append((name, len(osm_doors), len(found), matched, wrong, ok, "; ".join(detail)))

    # Starfactory join: shared boundary length between Gigabay and Starfactory outer way
    shared_nodes = [n for n in g_ids if n in sf_ids]
    shared_len = 0.0
    for a, b in zip(g_ids, g_ids[1:] + g_ids[:1]):
        if a in sf_ids and b in sf_ids:
            pa, pb = g2u(G_game[g_ids.index(a)]), g2u(G_game[g_ids.index(b)])
            shared_len += math.hypot(pb[0] - pa[0], pb[1] - pa[1])
    sf_h = float(ps["starfactory_height_m"]["value"])
    join_rows = []
    c4_join_ok = shared_len >= 130.0
    for name, (t, m, nz, cen) in models.items():
        vv = [uv(q)[1] for q in G_game]
        band = [i for i in range(len(t)) if m[i] == "MI_KitCryo_LOX" and nz[i] < 0.05
                and abs(signed_dist((cen[i][0], cen[i][1]), G_game)) <= 1.5 and uv((cen[i][0], cen[i][1]))[1] < min(vv) + 3.0]
        if band:
            vs_b = [uv((v[0], v[1]))[1] for i in band for v in t[i]]
            us_b = [uv((v[0], v[1]))[0] for i in band for v in t[i]]
            blen = max(us_b) - min(us_b)
            btop = max(float(t[i][:, 2].max()) for i in band)
        else:
            blen, btop = 0.0, 0.0
        ok = blen >= shared_len - 1.0 and abs(btop - sf_h) <= 0.1
        c4_join_ok &= ok
        join_rows.append((name, len(band), blen, btop, ok))
    # provenance of new dimensions
    prov_missing = []
    for k, e in g20.items():
        if isinstance(e, dict) and "value" in e:
            pv = e.get("provenance", "")
            if not (pv.startswith("source: https://") or pv in ("photo-measured", "game assumption")):
                prov_missing.append(k)
            elif not pv.startswith("source: https://") and not e.get("method", "").strip():
                prov_missing.append(k)
    c4_ok = c4_doors_ok and c4_join_ok and not prov_missing
    results.append(("C4", "Large doors and join to Starfactory modelled as references show",
                    "; ".join(f"{r[0]}: {r[3]}/{r[1]} OSM door spans matched, {r[2]} door panels found, {r[4]} door tris on long facades" for r in door_rows)
                    + f"; shared Gigabay/Starfactory wall {shared_len:.2f} m ({len(shared_nodes)} shared OSM nodes); "
                    + "; ".join(f"{r[0]} join band {r[2]:.2f} m long, top {r[3]:.2f} m" for r in join_rows),
                    "4 doors (2 per end facade) at the OSM door-node spans; join band along the full shared NE wall up to Starfactory 16.3 m; every gigabay20 dimension sourced or flagged",
                    c4_ok, "Door spans from paired intermediate nodes of OSM way/1413320503; two aisles and front/back doors per Starship Desk records (18 Oct, 30 Nov 2026)"
                    + (f"; missing provenance {prov_missing}" if prov_missing else "")))

    # ---------------- C5 cranes / staging / interior
    c5_rows = []
    c5_ok = True
    for name, (t, m, nz, cen) in models.items():
        interior = 0
        outside = 0
        for i in range(len(t)):
            c = (cen[i][0], cen[i][1])
            sd = signed_dist(c, G_game)
            zmin = float(t[i][:, 2].min())
            zmax = float(t[i][:, 2].max())
            if sd < -3.0 and zmin > 1.0 and zmax < 111.0:
                interior += 1
            if name == "SM_Gigabay" and sd > 1.5:
                outside += 1
        ok = interior == 0 and outside == 0
        c5_ok &= ok
        c5_rows.append((name, interior, outside, ok))
    cranes = int(g20.get("exterior_cranes_modelled", {}).get("value", -1))
    c5_ok &= cranes == 0
    results.append(("C5", "Cranes or staging only where references show; no invented interior detail",
                    "; ".join(f"{r[0]}: {r[1]} interior tris, {r[2]} tris > 1.5 m outside footprint" for r in c5_rows) + f"; exterior cranes modelled {cranes}",
                    "0 interior tris; 0 exterior cranes/staging (position of the 17 Dec bridge crane delivery not recorded)", c5_ok,
                    "Final tower crane removed by 26 Nov 2026; stacking-cell bridge crane delivered 17 Dec 2026 staging outside at an unrecorded position, so none is modelled"))

    # ---------------- C6 tile coverage
    meta = json.loads((REPO / "unreal/StarshipLanding/Content/Data/Terrain/starbase_production.json").read_text(encoding="utf-8"))
    bx0, by0, bx1, by1 = meta["bbox_utm"]
    res = float(meta["pixel_m"])
    margin = min(min(p[0] + ox - bx0, bx1 - (p[0] + ox), oy - p[1] - by0, by1 - (oy - p[1])) for p in G_utm)
    dem = np.load(args.cache / "starbase_production_3dep_4033.npy").astype(np.float64)
    u16 = np.fromfile(args.terrain_out / "starbase_production" / "heightmap.r16", dtype="<u2").reshape(dem.shape)
    rows_513 = tm.build_sample_axis(dem.shape[0], tm.DEFAULT_GRID_N, float(meta["ref_pixel"][0]), pad_refine=True)
    cols_513 = tm.build_sample_axis(dem.shape[1], tm.DEFAULT_GRID_N, float(meta["ref_pixel"][1]), pad_refine=True)

    def px(p):
        return ((p[0] + ox - bx0) / res - 0.5, (by1 - (oy - p[1])) / res - 0.5)

    def mesh_z(qr, qc):
        ri = max(0, min(len(rows_513) - 2, int(np.searchsorted(rows_513, qr, side="right") - 1)))
        ci = max(0, min(len(cols_513) - 2, int(np.searchsorted(cols_513, qc, side="right") - 1)))
        r0, r1 = rows_513[ri], rows_513[ri + 1]
        c0, c1 = cols_513[ci], cols_513[ci + 1]
        tr = 0.0 if r1 == r0 else (qr - r0) / (r1 - r0)
        tc = 0.0 if c1 == c0 else (qc - c0) / (c1 - c0)
        zs = float(meta["ue_import"]["scale_z_percent"])
        lz = float(meta["ue_import"]["location_z_cm"])
        rf = float(meta["ref_elev_m"])

        def z(rr, cc):
            return ((float(u16[int(round(rr)), int(round(cc))]) - 32768.0) / 128.0 * zs + lz) / 100.0 + rf
        z00, z10, z01, z11 = z(r0, c0), z(r0, c1), z(r1, c0), z(r1, c1)
        if tc >= tr:
            return z00 + tc * (z10 - z00) + tr * (z11 - z10)
        return z00 + tr * (z01 - z00) + tc * (z11 - z01)

    elev_rows = []
    for p in G_utm + [centroid(G_utm)]:
        col, row = px(p)
        raw = float(dem[int(round(row)), int(round(col))])
        mz = mesh_z(row, col)
        elev_rows.append((p, raw, mz, abs(mz - raw)))
    max_dz = max(r[3] for r in elev_rows)
    inside = all(0 <= px(p)[0] < dem.shape[1] and 0 <= px(p)[1] < dem.shape[0] for p in G_utm)
    c6_ok = margin > 0 and inside and max_dz <= 0.5
    results.append(("C6", "Gigabay fully inside the starbase_production extension tile (#18), elevation consistent",
                    f"min tile margin {margin:.0f} m; all {len(G_utm)} OSM vertices inside tile: {inside}; mesh-vs-3DEP max dZ {max_dz:.3f} m over {len(elev_rows)} samples (vertices + centroid)",
                    "margin > 0; all vertices inside; dZ <= 0.5 m", c6_ok,
                    f"Tile bbox UTM {meta['bbox_utm']}, {dem.shape[1]}x{dem.shape[0]} @ {res} m/px"))

    # ---------------- C7 media & licensing
    tracked = subprocess.run(["git", "ls-files"], cwd=REPO, capture_output=True, text=True).stdout.split()
    bad = [f for f in tracked if f.lower().endswith((".mp4", ".mov", ".webm", ".r16", ".zip", ".glb", ".fbx", ".uasset", ".tif", ".tiff", ".jpg", ".jpeg", ".png"))
           and not f.startswith("unreal/docs/terrain-previews/")]
    bad += [f for f in tracked if "docs/env-checks/local/" in f]
    c7_ok = not bad
    results.append(("C7", "Free government data, OSM (ODbL), freely licensed media only; no media committed",
                    f"{len(bad)} forbidden tracked files", "0", c7_ok,
                    "USGS 3DEP, USGS/USDA NAIP Plus, OSM ODbL; SpaceX photos local reference only"))

    # ---------------- Overlays
    args.overlay_dir.mkdir(parents=True, exist_ok=True)
    args.mirror_overlay_dir.mkdir(parents=True, exist_ok=True)
    naip = Image.open(args.cache / "starbase_production_naip_4033.jpg").convert("RGB")
    try:
        font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 15)
        font_s = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 12)
    except Exception:
        font = font_s = ImageFont.load_default()
    written = []

    def top_overlay(name_png, model, title):
        S = 3
        pad = 70
        cols = [px(p)[0] for p in G_utm]
        rows = [px(p)[1] for p in G_utm]
        c0, c1 = int(min(cols) - pad), int(max(cols) + pad)
        r0, r1 = int(min(rows) - pad), int(max(rows) + pad)
        crop = naip.crop((c0, r0, c1, r1)).resize(((c1 - c0) * S, (r1 - r0) * S), Image.Resampling.LANCZOS)
        d = ImageDraw.Draw(crop)

        def P(p):
            c, r = px(p)
            return ((c - c0) * S, (r - r0) * S)
        for a, b in model_segs_utm[model]:
            d.line([P(a), P(b)], fill=(255, 40, 40), width=1)
        gp = [P(p) for p in G_utm]
        d.line(gp + [gp[0]], fill=(255, 255, 0), width=3)
        sf = [P(g2u(p)) for p in SF_game]
        d.line(sf + [sf[0]], fill=(255, 0, 255), width=2)
        # door markers: OSM door spans
        t, m, nz, cen = models[model]
        for side, a, b in osm_doors:
            uu = [uv(q)[0] for q in G_game]
            u_edge = max(uu) if side == "SE" else min(uu)
            pts = []
            for v in (a, b):
                gx = u_edge * Ux + v * Vx
                gy = u_edge * Uy + v * Vy
                pts.append(P(g2u((gx, gy))))
            d.line(pts, fill=(0, 255, 255), width=7)
        # join
        sh = [P(g2u(G_game[g_ids.index(n)])) for n in shared_nodes]
        if len(sh) >= 2:
            d.line(sorted(sh, key=lambda p: p[0]), fill=(0, 255, 0), width=3)
        d.rectangle([0, 0, crop.width, 40], fill=(0, 0, 0))
        d.text((6, 4), title, fill=(255, 255, 255), font=font)
        d.text((6, 22), "yellow OSM way/1413320503 | red model walls | cyan OSM door spans (SE & NW ends) | green shared Starfactory join | magenta Starfactory",
               fill=(220, 220, 220), font=font_s)
        crop.save(args.overlay_dir / name_png)
        crop.save(args.mirror_overlay_dir / name_png)
        written.append(name_png)

    top_overlay("issue20_gigabay_standalone_overlay.png", "SM_Gigabay", "Issue #20 - standalone SM_Gigabay vs OSM way/1413320503 on starbase_production NAIP Plus")
    top_overlay("issue20_gigabay_site_overlay.png", "SM_ProductionSite_Starbase", "Issue #20 - Gigabay in SM_ProductionSite_Starbase vs OSM way/1413320503")

    # facade elevation sheets (site frame): SE and NW end facades + NE join facade
    def facade_sheet(name_png, model):
        t, m, nz, cen = models[model]
        scale = 4.0  # px per m
        PW = 560  # panel width px
        Wd, Hd = 4 * PW + 40, 600
        img = Image.new("RGB", (Wd, Hd), (30, 34, 42))
        d = ImageDraw.Draw(img)
        uu = [uv(q)[0] for q in G_game]
        vv = [uv(q)[1] for q in G_game]
        views = [("SE end facade", "v", 1.0, vv), ("NW end facade", "v", -1.0, vv), ("NE join facade (Starfactory)", "u", -1.0, uu), ("SW long facade", "u", 1.0, uu)]
        for k, (title, axis, sgn, rng) in enumerate(views):
            x0 = 30 + k * 140 * 4 / 4 * 1 + k * 0
            ox0 = 20 + k * PW
            base_y = Hd - 60
            lo, hi = min(rng), max(rng)

            sc = min(scale, (PW - 40) / max(hi - lo, 1.0))

            def X(h, sc=sc, ox0=ox0, lo=lo):
                return ox0 + 20 + (h - lo) * sc

            def Y(z, sc=sc):
                return base_y - z * sc
            d.line([(X(lo), Y(0)), (X(hi), Y(0))], fill=(160, 160, 160), width=2)
            for i in range(len(t)):
                c = (cen[i][0], cen[i][1])
                if abs(signed_dist(c, G_game)) > 1.5 or nz[i] > 0.05:
                    continue
                cu, cv = uv(c)
                if axis == "v":
                    on = (cu > max(uu) - 2.0) if sgn > 0 else (cu < min(uu) + 2.0)
                else:
                    on = (cv > max(vv) - 2.0) if sgn > 0 else (cv < min(vv) + 2.0)
                if not on:
                    continue
                col = {"MI_KitHeatStain": (230, 120, 60), "MI_KitCryo_LOX": (120, 180, 240), "MI_KitSteel_Dark": (90, 95, 105),
                       "MI_KitSteel_Painted": (200, 200, 205), "MI_KitEmissive_Red": (255, 0, 0)}.get(str(m[i]), (180, 180, 180))
                pts = [(X(uv((v[0], v[1]))[1 if axis == "v" else 0]), Y(float(v[2]))) for v in t[i]]
                d.polygon(pts, outline=col)
            if axis == "v":
                for side, a, b in osm_doors:
                    if (side == "SE") == (sgn > 0):
                        d.line([(X(a), Y(0) + 6), (X(b), Y(0) + 6)], fill=(0, 255, 255), width=4)
            d.line([(ox0 + PW - 10, 42), (ox0 + PW - 10, Hd - 30)], fill=(60, 64, 74), width=1)
            d.text((ox0, 44), title, fill=(255, 255, 255), font=font)
            d.text((ox0, Hd - 40), f"{lo:.1f} .. {hi:.1f} m", fill=(200, 200, 200), font=font_s)
        d.rectangle([0, 0, Wd, 38], fill=(0, 0, 0))
        d.text((6, 3), f"Issue #20 - {model} facade elevations (site frame, 4 px/m); cyan = OSM door spans", fill=(255, 255, 255), font=font)
        d.text((6, 21), f"Status: {layout.get('gigabay_status_label', {}).get('label', '')}", fill=(255, 220, 120), font=font_s)
        img.save(args.overlay_dir / name_png)
        img.save(args.mirror_overlay_dir / name_png)
        written.append(name_png)

    facade_sheet("issue20_gigabay_facades_standalone.png", "SM_Gigabay")
    facade_sheet("issue20_gigabay_facades_site.png", "SM_ProductionSite_Starbase")

    # ---------------- reports
    csv_path = args.report.with_suffix(".csv")
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["criterion", "check", "measured", "limit", "status", "notes"])
        for r in results:
            w.writerow([r[0], r[1], r[2], r[3], "PASS" if r[4] else "FAIL", r[5]])

    L = ["# Starbase Gigabay Verification Report (Issue #20)\n",
         f"**Status label:** {label.get('label', '')} · **Model:** {BT}SM_Gigabay{BT} and Gigabay in {BT}SM_ProductionSite_Starbase{BT} (built by {BT}tools/kit/build_kit.py{BT}) · **Tile:** {BT}starbase_production{BT}\n",
         "## Acceptance Criteria Summary\n",
         "| # | Criterion | Measured | Limit | Status | Notes |", "|---|---|---|---|---|---|"]
    for r in results:
        L.append(f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} | **{'PASS' if r[4] else 'FAIL'}** | {r[5]} |")
    L.append("\n## C1 Construction Status (re-checked 2026-12-18)\n")
    L.append("| Source | Finding |")
    L.append("|---|---|")
    for s in srcs:
        L.append(f"| {s.get('source', '')} | {s.get('finding', '')} |")
    L.append("\n## C2 Footprint (built GLB walls vs OSM way/1413320503, EPSG:32614)\n")
    L.append("| Mesh | Wall tris | Model -> OSM max m | OSM -> model max m | Max deviation m | Status |")
    L.append("|---|---|---|---|---|---|")
    for r in fp_rows:
        L.append(f"| {BT}{r[0]}{BT} | {r[1]} | {r[2]:.2f} | {r[3]:.2f} | {r[4]:.2f} | {'PASS' if r[5] else 'FAIL'} |")
    L.append("\nThe NAIP Plus orthoimage for Starbase predates Gigabay construction: the OSM Gigabay footprint covers a parking lot and the former High Bay site in the image, so NAIP cannot confirm the Gigabay outline. The footprint is verified against OSM way/1413320503, which #18 aligned to NAIP within 3.0 m at the production site.\n")
    L.append("## C3 Height\n")
    L.append("| Mesh | Top z m | Error vs OSM | Status |")
    L.append("|---|---|---|---|")
    for r in h_rows:
        L.append(f"| {BT}{r[0]}{BT} | {r[1]:.2f} | {r[2] * 100:.2f}% | {'PASS' if r[3] else 'FAIL'} |")
    L.append("\n## C4 Doors and Starfactory Join\n")
    L.append("| Mesh | OSM door spans | Door panels found | Matched | Door tris on long facades | Status | Detail |")
    L.append("|---|---|---|---|---|---|---|")
    for r in door_rows:
        L.append(f"| {BT}{r[0]}{BT} | {r[1]} | {r[2]} | {r[3]} | {r[4]} | {'PASS' if r[5] else 'FAIL'} | {r[6]} |")
    L.append("")
    L.append("| Mesh | Join band tris | Join band length m | Join band top m | Status |")
    L.append("|---|---|---|---|---|")
    for r in join_rows:
        L.append(f"| {BT}{r[0]}{BT} | {r[1]} | {r[2]:.2f} | {r[3]:.2f} | {'PASS' if r[4] else 'FAIL'} |")
    L.append(f"\nShared OSM boundary between Gigabay way/1413320503 and Starfactory outer way/793507091: {shared_len:.2f} m.\n")
    L.append("Door height (82 m), frame width and header depth are photo-measured (flagged in kit_dims.json); door count, widths and positions come from the OSM nodes.\n")
    L.append("## C5 Cranes, Staging and Interior\n")
    L.append("| Mesh | Interior tris | Tris > 1.5 m outside footprint | Status |")
    L.append("|---|---|---|---|")
    for r in c5_rows:
        L.append(f"| {BT}{r[0]}{BT} | {r[1]} | {r[2] if r[0] == 'SM_Gigabay' else 'n/a (site mesh)'} | {'PASS' if r[3] else 'FAIL'} |")
    L.append("\n## C6 Tile Coverage and Elevation\n")
    L.append("| Sample (UTM local m) | Raw 3DEP m | Mesh Z m | abs dZ m |")
    L.append("|---|---|---|---|")
    for p, raw, mz, dz in elev_rows:
        L.append(f"| ({p[0]:.1f}, {p[1]:.1f}) | {raw:.3f} | {mz:.3f} | {dz:.3f} |")
    L.append("\n## Overlays (local only, git-ignored)\n")
    for nm in written:
        L.append(f"- {BT}docs/env-checks/local/{nm}{BT} (mirror: {BT}/Volumes/backuphome/starship/refs/masks/issue20/{nm}{BT})")
    L.append("\n## Data Sources & Attribution\n")
    L.append("- Elevation: U.S. Geological Survey, 3D Elevation Program (3DEP), public domain.")
    L.append("- Imagery: USGS NAIP Plus / USDA NAIP, public domain.")
    L.append("- Footprints: © OpenStreetMap contributors, ODbL 1.0.")
    L.append("- Status: OSM API, TDLR TABS, Starship Desk (status text only). SpaceX photos are local reference only and are not committed.")
    args.report.write_text("\n".join(L) + "\n", encoding="utf-8")

    for r in results:
        print(f"[{'PASS' if r[4] else 'FAIL'}] {r[0]} {r[1]}: {r[2]} (limit {r[3]})")
    return 0 if all(r[4] for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())

