#!/usr/bin/env python3
"""Issue #19: Automated Starbase production site verification.

Checks the seven #19 acceptance criteria against OpenStreetMap (terrain-cache/starbase_osm.json plus the
Overpass extract of Sanchez relation/17099726 in terrain-cache/issue19/sanchez.json), the starbase_production
NAIP Plus orthoimage and USGS 3DEP / 513x513 terrain mesh, and the built SM_ProductionSite_Starbase kit GLB.

Writes annotated overlay PNGs to docs/env-checks/local/ (git-ignored) and mirrors them to
/Volumes/backuphome/starship/refs/masks/issue19/, and writes the committed report
docs/env-checks/issue19-production-site.md and .csv.

Coordinate frames
  * EPSG:32614 local metres (+X east, +Y south) relative to the Pad A origin: used by both Starbase terrain tiles.
  * Game frame: spherical FSiteDatabase::LatLonToLocalM metres used by Sites.json props, the kit layouts,
    rollout (#42) and the aerial sequence (#43). At the production site the two frames differ by
    ~42 m and ~0.8 deg (UTM meridian convergence), see docs/env-checks/starbase-terrain-alignment.md.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import struct
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools" / "terrain"))
import terrain_mesh as tm  # noqa: E402

BT = chr(96)
ORIGIN_LAT, ORIGIN_LON = 25.9960802, -97.154419
EARTH_R = 6371000.0
FOOTPRINT_TOL_M = 3.0

REQUIRED = {
    "starfactory": ("relation", 20322867),
    "megabay1": ("way", 984432804),
    "megabay2": ("way", 1174313744),
}
SANCHEZ_REL = 17099726


# ---------------------------------------------------------------- geometry helpers
def dseg(p, a, b) -> float:
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    t = 0.0 if L == 0 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / L))
    return math.hypot(p[0] - ax - t * dx, p[1] - ay - t * dy)


def pip(p, P) -> bool:
    x, y = p
    c = False
    for (x1, y1), (x2, y2) in zip(P, P[1:] + P[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            c = not c
    return c


def signed_dist(p, P) -> float:
    d = min(dseg(p, a, b) for a, b in zip(P, P[1:] + P[:1]))
    return -d if pip(p, P) else d


def boundary_samples(P, step=1.0):
    out = []
    for a, b in zip(P, P[1:] + P[:1]):
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        n = max(1, int(L / step))
        for k in range(n):
            t = k / n
            out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    return out


def centroid(P):
    return (sum(p[0] for p in P) / len(P), sum(p[1] for p in P) / len(P))


def polyline_dist(p, segs) -> float:
    return min(dseg(p, a, b) for a, b in segs)


# ---------------------------------------------------------------- GLB loading (with material names)
def load_glb(path: Path):
    data = path.read_bytes()
    jlen = struct.unpack_from("<I", data, 12)[0]
    g = json.loads(data[20:20 + jlen].decode("utf-8"))
    bd = data[20 + jlen + 8:]

    def acc(i):
        a = g["accessors"][i]
        bv = g["bufferViews"][a["bufferView"]]
        off = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
        dt = {5121: np.uint8, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}[a["componentType"]]
        n = {"SCALAR": 1, "VEC3": 3}[a["type"]]
        r = np.frombuffer(bd, dtype=dt, count=a["count"] * n, offset=off)
        return r.reshape(-1, n) if n > 1 else r

    tris, mats = [], []
    for m in g.get("meshes", []):
        for p in m["primitives"]:
            pos = acc(p["attributes"]["POSITION"]).astype(np.float64)
            pos = np.stack([pos[:, 0], pos[:, 2], pos[:, 1]], axis=1)  # glTF -> (east, south, up)
            idx = acc(p["indices"]).astype(np.int64).reshape(-1, 3) if "indices" in p else np.arange(len(pos)).reshape(-1, 3)
            tris.append(pos[idx])
            mats += [g["materials"][p["material"]].get("name", "")] * len(idx)
    return np.concatenate(tris), np.array(mats)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cache", type=Path, default=Path("/Volumes/backuphome/starship/terrain-cache"))
    ap.add_argument("--terrain-out", type=Path, default=Path("/Volumes/backuphome/starship/terrain-out"))
    ap.add_argument("--kit-dir", type=Path, default=REPO / "unreal/ExternalMedia/kit")
    ap.add_argument("--overlay-dir", type=Path, default=REPO / "docs" / "env-checks" / "local")
    ap.add_argument("--mirror-overlay-dir", type=Path, default=Path("/Volumes/backuphome/starship/refs/masks/issue19"))
    ap.add_argument("--report", type=Path, default=REPO / "docs/env-checks/issue19-production-site.md")
    args = ap.parse_args()

    from pyproj import Transformer
    fwd = Transformer.from_crs(4326, 32614, always_xy=True)

    dims = json.loads((REPO / "unreal/StarshipLanding/Content/Data/Kit/kit_dims.json").read_text(encoding="utf-8"))
    x19 = dims["production_site_osm19"]
    ps = dims["production_site"]
    base = json.loads((args.cache / "starbase_osm.json").read_text(encoding="utf-8"))["elements"]
    sx_path = args.cache / "issue19" / "sanchez.json"
    san = json.loads(sx_path.read_text(encoding="utf-8"))["elements"] if sx_path.exists() else []
    nodes = {e["id"]: (e["lat"], e["lon"]) for e in base + san if e["type"] == "node"}
    ways = {e["id"]: e for e in base + san if e["type"] == "way"}
    rels = {e["id"]: e for e in base + san if e["type"] == "relation"}
    ox, oy = fwd.transform(ORIGIN_LON, ORIGIN_LAT)

    def utm_ll(lat, lon):
        ux, uy = fwd.transform(lon, lat)
        return (ux - ox, -(uy - oy))

    def sph_ll(lat, lon):
        return ((lon - ORIGIN_LON) * math.pi / 180 * math.cos(ORIGIN_LAT * math.pi / 180) * EARTH_R,
                -(lat - ORIGIN_LAT) * math.pi / 180 * EARTH_R)

    def game_to_utm(p):
        north = -p[1]
        lat = ORIGIN_LAT + north / EARTH_R * 180 / math.pi
        lon = ORIGIN_LON + p[0] / (EARTH_R * math.cos(ORIGIN_LAT * math.pi / 180)) * 180 / math.pi
        return utm_ll(lat, lon)

    def ring(wid):
        ns = list(ways[wid]["nodes"])
        return ns[:-1] if ns[0] == ns[-1] else ns

    def stitch(wids):
        segs = [list(ways[w]["nodes"]) for w in wids]
        rg = segs.pop(0)
        while segs:
            for i, s in enumerate(segs):
                if s[0] == rg[-1]:
                    rg += s[1:]; segs.pop(i); break
                if s[-1] == rg[-1]:
                    rg += s[::-1][1:]; segs.pop(i); break
                if s[-1] == rg[0]:
                    rg = s[:-1] + rg; segs.pop(i); break
                if s[0] == rg[0]:
                    rg = s[::-1][:-1] + rg; segs.pop(i); break
            else:
                raise RuntimeError("cannot stitch relation ring")
        return rg[:-1] if rg[0] == rg[-1] else rg

    # ---------------- OSM reference geometry in EPSG:32614 local metres
    osm_utm: dict[str, list] = {}
    osm_ids: dict[str, str] = {}
    osm_found: dict[str, bool] = {}
    sf_members = [m["ref"] for m in rels[20322867]["members"] if m["role"] == "outer"] if 20322867 in rels else []
    osm_found["starfactory"] = 793507091 in sf_members
    osm_utm["starfactory"] = [utm_ll(*nodes[n]) for n in ring(793507091)]
    osm_ids["starfactory"] = "relation/20322867 (outer way/793507091)"
    for key in ("gigabay", "megabay1", "megabay2"):
        wid = {"gigabay": 1413320503, "megabay1": 984432804, "megabay2": 1174313744}[key]
        osm_found[key] = wid in ways
        osm_utm[key] = [utm_ll(*nodes[n]) for n in ring(wid)]
        osm_ids[key] = f"way/{wid}"
    san_members = rels.get(SANCHEZ_REL, {}).get("members", [])
    san_outer = [m["ref"] for m in san_members if m["role"] == "outer"]
    osm_found["sanchez_site"] = bool(san_outer) and all(w in ways for w in san_outer)
    osm_utm["sanchez_site"] = [utm_ll(*nodes[n]) for n in stitch(san_outer)] if osm_found["sanchez_site"] else []
    osm_ids["sanchez_site"] = "relation/17099726 (outer ways " + ", ".join(str(w) for w in san_outer) + ")"
    support = {}
    for key, v in x19["support_buildings"].items():
        wid = int(v["osm_url"].rsplit("/", 1)[1])
        support[key] = [utm_ll(*nodes[n]) for n in ring(wid)]
        osm_ids[key] = f"way/{wid}"
    displays = {}
    for key, v in x19["rocket_garden_displays"].items():
        wid = int(v["osm_url"].rsplit("/", 1)[1])
        displays[key] = [utm_ll(*nodes[n]) for n in ring(wid)]
        osm_ids[key] = f"way/{wid}"

    # ---------------- model geometry from the built GLB (game frame, relative to Gigabay centroid)
    glb_path = args.kit_dir / "SM_ProductionSite_Starbase.glb"
    tris, mats = load_glb(glb_path)
    anchor_game = tuple(dims["production_site_layout"]["anchor_local_m"])
    nrm = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    nl = np.linalg.norm(nrm, axis=1)
    nz = np.abs(nrm[:, 2]) / np.maximum(nl, 1e-12)
    cen = tris.mean(axis=1)

    stored = {}
    for grp in ("buildings", "support_buildings", "rocket_garden_displays"):
        for k, v in x19[grp].items():
            stored[k] = [tuple(p) for p in v["polygon_rel_m"]]
    san_ring_game = [tuple(p) for p in x19["sanchez_site"]["polygon_rel_m"]]

    HEIGHT_KEYS = {
        "starfactory": "starfactory_height_m", "gigabay": "gigabay_height_m",
        "megabay1": "megabay1_height_m", "megabay2": "megabay2_height_m",
        "raptor_nest": "raptor_nest_height_m", "inventory_tent": "inventory_tent_height_m",
        "ground_fabrication": "ground_fabrication_height_m",
        "sanchez_building_1240886756": "sanchez_support_unmeasured_height_m",
        "sanchez_warehouse_1201582207": "sanchez_support_unmeasured_height_m",
        "sanchez_warehouse_1201582208": "sanchez_support_unmeasured_height_m",
    }

    def model_outline_game(key, P):
        """Vertical wall triangles of this structure: nearest stored polygon is this one, close to its boundary,
        and in the upper part of the structure (excludes ground aprons and neighbouring buildings)."""
        cand = []
        for i in range(len(tris)):
            if nz[i] > 0.05:
                continue
            c = (cen[i][0], cen[i][1])
            s0 = signed_dist(c, P)
            if abs(s0) > 3.0:
                continue
            if any(abs(signed_dist(c, Q)) < abs(s0) - 0.01 for kk, Q in stored.items() if kk != key):
                continue
            cand.append(i)
        if not cand:
            return []
        ztop = float(np.percentile([tris[i][:, 2].max() for i in cand], 95))
        # Structures sharing walls (Gigabay/Mega Bays join Starfactory) can leak taller triangles into cand;
        # the structure's own top is the modal wall-top height among candidates.
        tops = [round(float(tris[i][:, 2].max()), 1) for i in cand]
        vals, counts = np.unique(np.array(tops), return_counts=True)
        own_top = float(vals[int(np.argmax(counts))])
        hk = HEIGHT_KEYS.get(key)
        exp_h = float(ps[hk]["value"]) if hk else own_top
        sel = [i for i in cand if tris[i][:, 2].min() <= 0.6 and 0.7 * exp_h <= tris[i][:, 2].max() <= exp_h + 0.5
               and mats[i] not in ("MI_KitDeluge_Steel", "MI_KitHeatStain", "MI_KitConcrete")]
        return sel

    results = []  # (criterion, check, measured, limit, pass, notes)
    fp_rows = []

    # ---------------- Criterion 1: OSM placement
    c1_notes = []
    c1_ok = True
    placement_rows = []
    for key in ("starfactory", "megabay1", "megabay2", "gigabay"):
        stored_utm = [tuple(p) for p in x19["buildings"][key]["polygon_utm_local_m"]]
        anchor_utm = tuple(x19["anchor_utm_local_m"])
        stored_abs = [(p[0] + anchor_utm[0], p[1] + anchor_utm[1]) for p in stored_utm]
        # stored vertices vs OSM vertices
        vmax = max(min(math.hypot(a[0] - b[0], a[1] - b[1]) for b in osm_utm[key]) for a in stored_abs)
        oc, sc = centroid(osm_utm[key]), centroid(stored_abs)
        cerr = math.hypot(oc[0] - sc[0], oc[1] - sc[1])
        ok = osm_found[key] and vmax <= 0.05 and cerr <= 0.05
        c1_ok &= ok
        placement_rows.append((key, osm_ids[key], osm_found[key], oc, cerr, vmax, ok))
    san_stored_abs = [(p[0] + x19["anchor_utm_local_m"][0], p[1] + x19["anchor_utm_local_m"][1])
                      for p in x19["sanchez_site"]["polygon_utm_local_m"]]
    vmax = max(min(math.hypot(a[0] - b[0], a[1] - b[1]) for b in osm_utm["sanchez_site"]) for a in san_stored_abs)
    ok = osm_found["sanchez_site"] and vmax <= 0.05
    c1_ok &= ok
    placement_rows.append(("sanchez_site", osm_ids["sanchez_site"], osm_found["sanchez_site"], centroid(osm_utm["sanchez_site"]), 0.0, vmax, ok))
    for grp, coll in (("support", support), ("display", displays)):
        for key, P in coll.items():
            src = x19["support_buildings" if grp == "support" else "rocket_garden_displays"][key]
            st = [(p[0] + x19["anchor_utm_local_m"][0], p[1] + x19["anchor_utm_local_m"][1]) for p in src["polygon_utm_local_m"]]
            vmax = max(min(math.hypot(a[0] - b[0], a[1] - b[1]) for b in P) for a in st)
            ok = vmax <= 0.05
            c1_ok &= ok
            placement_rows.append((key, osm_ids[key], True, centroid(P), 0.0, vmax, ok))
    worst_v = max(r[5] for r in placement_rows)
    results.append(("C1", "OSM placement of Starfactory, Mega Bay 1/2, Sanchez site, support buildings (EPSG:32614)",
                    f"{len(placement_rows)} features, max stored-vs-OSM vertex error {worst_v:.3f} m",
                    "all OSM IDs found; <= 0.05 m", c1_ok,
                    "OSM IDs read from terrain-cache/starbase_osm.json; relation/17099726 from Overpass extract (absent from cached bbox extract)"))

    # model placement: GLB vertices (game frame) -> EPSG:32614, compared with OSM
    def game_rel_to_utm(p):
        return game_to_utm((p[0] + anchor_game[0], p[1] + anchor_game[1]))

    # ---------------- Criterion 2: footprint accuracy from the built mesh
    overlays_model = {}  # key -> list of model wall segments in UTM
    max_fp = 0.0
    c2_ok = True
    targets = [(k, osm_utm[k]) for k in ("starfactory", "megabay1", "megabay2", "gigabay")]
    targets += [(k, support[k]) for k in support]
    for key, P_osm in targets:
        sel = model_outline_game(key, stored[key])
        if not sel:
            fp_rows.append((key, osm_ids[key], float("nan"), float("nan"), float("nan"), False, "no wall triangles found"))
            c2_ok = False
            continue
        verts_utm = []
        segs_utm = []
        for i in sel:
            tv = [game_rel_to_utm((v[0], v[1])) for v in tris[i]]
            verts_utm += tv
            for a, b in zip(tv, tv[1:] + tv[:1]):
                segs_utm.append((a, b))
        wall_to_osm = max(abs(signed_dist(v, P_osm)) for v in verts_utm)
        osm_to_wall = max(polyline_dist(s, segs_utm) for s in boundary_samples(P_osm, 1.0))
        haus = max(wall_to_osm, osm_to_wall)
        ok = haus <= FOOTPRINT_TOL_M
        c2_ok &= ok
        max_fp = max(max_fp, haus)
        overlays_model[key] = segs_utm
        fp_rows.append((key, osm_ids[key], wall_to_osm, osm_to_wall, haus, ok, f"{len(sel)} wall tris"))
    # Sanchez perimeter curb
    curb_segs = []
    curb_pts = []
    ring = san_ring_game
    for i in range(len(tris)):
        if mats[i] != "MI_KitConcrete" or tris[i][:, 2].max() > 0.31:
            continue
        c = (cen[i][0], cen[i][1])
        if min(dseg(c, a, b) for a, b in zip(ring, ring[1:] + ring[:1])) <= 0.5:
            curb_pts += [game_rel_to_utm((v[0], v[1])) for v in tris[i]]
            tv = [game_rel_to_utm((v[0], v[1])) for v in tris[i]]
            curb_segs += [(a, b) for a, b in zip(tv, tv[1:] + tv[:1])]
    if curb_segs:
        P_osm = osm_utm["sanchez_site"]
        a1 = max(abs(signed_dist(v, P_osm)) for v in curb_pts)
        a2 = max(polyline_dist(s, curb_segs) for s in boundary_samples(P_osm, 1.0))
        haus = max(a1, a2)
        ok = haus <= FOOTPRINT_TOL_M
        c2_ok &= ok
        max_fp = max(max_fp, haus)
        fp_rows.append(("sanchez_site_perimeter", osm_ids["sanchez_site"], a1, a2, haus, ok, "curb trace of relation outer ring"))
    else:
        c2_ok = False
        fp_rows.append(("sanchez_site_perimeter", osm_ids["sanchez_site"], float("nan"), float("nan"), float("nan"), False, "no curb found"))
    # rocket garden display footprints (vertical shell vs OSM monument footprint)
    for key, P_osm in displays.items():
        P = stored[key]
        c = centroid(P)
        pts = []
        for i in range(len(tris)):
            if nz[i] > 0.05:
                continue
            cc = (cen[i][0], cen[i][1])
            if math.hypot(cc[0] - c[0], cc[1] - c[1]) < 7.0 and tris[i][:, 2].max() > 2.0:
                pts += [game_rel_to_utm((v[0], v[1])) for v in tris[i]]
        if not pts:
            continue
        a1 = max(abs(signed_dist(v, P_osm)) for v in pts)
        fp_rows.append((f"rocket_garden_{key}", osm_ids[key], a1, float("nan"), a1, a1 <= FOOTPRINT_TOL_M,
                        "display footprint incl. stand; informational"))
    results.append(("C2", "Extruded footprints & Sanchez perimeter vs OSM outlines (built GLB, EPSG:32614)",
                    f"max {max_fp:.2f} m over {sum(1 for r in fp_rows if 'informational' not in r[6])} footprints",
                    "<= 3.0 m", c2_ok, "Symmetric boundary distance: model wall vertices -> OSM and OSM boundary samples -> model walls"))

    # ---------------- NAIP edge check (OSM outlines vs NAIP image edges)
    meta = json.loads((REPO / "unreal/StarshipLanding/Content/Data/Terrain/starbase_production.json").read_text(encoding="utf-8"))
    bx0, by0, bx1, by1 = meta["bbox_utm"]
    res = float(meta["pixel_m"])
    naip = Image.open(args.cache / "starbase_production_naip_4033.jpg").convert("RGB")
    gray = np.asarray(naip.convert("L"), dtype=np.float64)
    gy, gx = np.gradient(gray)
    gmag = np.hypot(gx, gy)

    def utm_to_px(p):
        ux, uy = p[0] + ox, oy - p[1]
        return ((ux - bx0) / res - 0.5, (by1 - uy) / res - 0.5)  # col, row

    naip_rows = []
    for key, P in [(k, osm_utm[k]) for k in ("starfactory", "megabay1", "megabay2", "gigabay")] + list(support.items()):
        errs = []
        for a, b in zip(P, P[1:] + P[:1]):
            ca, ra = utm_to_px(a)
            cb, rb = utm_to_px(b)
            L = math.hypot(rb - ra, cb - ca)
            if L < 8.0:
                continue
            n = max(1, int(L / 4.0))
            nr, nc = -(cb - ca) / L, (rb - ra) / L
            for k in range(n):
                t = (k + 0.5) / n
                rm, cm = ra + (rb - ra) * t, ca + (cb - ca) * t
                best = None
                for off in np.linspace(-6, 6, 25):
                    rr, cc = int(round(rm + off * nr)), int(round(cm + off * nc))
                    if 0 <= rr < gmag.shape[0] and 0 <= cc < gmag.shape[1]:
                        gv = gmag[rr, cc]
                        if best is None or gv > best[0]:
                            best = (gv, abs(off))
                if best is not None:
                    errs.append(best[1] * res)
        med = float(np.median(errs)) if errs else float("nan")
        naip_rows.append((key, osm_ids[key], med, len(errs)))

    # ---------------- Criterion 3: heights & height=100 audit
    height_rows = []
    c3_ok = True
    tag_of = {
        "megabay1": ways[984432804]["tags"].get("height"),
        "megabay2": ways[1174313744]["tags"].get("height"),
        "starfactory": rels[20322867]["tags"].get("height"),
        "gigabay": ways[1413320503]["tags"].get("height"),
        "raptor_nest": ways[1265276294]["tags"].get("height"),
        "inventory_tent": ways[1174316205]["tags"].get("height"),
    }
    dim_of = {"megabay1": "megabay1_height_m", "megabay2": "megabay2_height_m", "starfactory": "starfactory_height_m",
              "gigabay": "gigabay_height_m", "raptor_nest": "raptor_nest_height_m", "inventory_tent": "inventory_tent_height_m"}
    for key, tag in tag_of.items():
        e = ps[dim_of[key]]
        tag_num = float(str(tag).split()[0]) if tag else None
        match = tag_num is not None and abs(tag_num - float(e["value"])) < 1e-6
        prov_ok = bool(e.get("provenance")) and (e["provenance"].startswith("source: https://") or bool(e.get("method")))
        c3_ok &= match and prov_ok
        unit_note = "OSM tag, metres (OSM default)"
        if str(tag).strip() == "100":
            unit_note = "height=100 audit: no unit suffix; OSM default metres; 100 ft=30.48 m shorter than the vehicles stacked inside; treated as 100 m; value unverified=" + str(e["verified"])
        height_rows.append((key, osm_ids.get(key, ""), tag, e["value"], e["verified"], match and prov_ok, unit_note))
    for key, dk, note in (("ground_fabrication", "ground_fabrication_height_m", "no OSM height; building:levels=2; assumed, unverified"),
                          ("sanchez_building_1240886756", "sanchez_support_unmeasured_height_m", "no OSM height/levels; assumed, unverified"),
                          ("sanchez_warehouse_1201582207", "sanchez_support_unmeasured_height_m", "no OSM height/levels; assumed, unverified"),
                          ("sanchez_warehouse_1201582208", "sanchez_support_unmeasured_height_m", "no OSM height/levels; assumed, unverified"),
                          ("rocket_garden_s20", "rocket_garden_s20_height_m", "OSM height='50.3 m'"),
                          ("rocket_garden_b12", "rocket_garden_b12_height_m", "OSM height='69 m'")):
        e = ps[dk]
        ok = bool(e.get("provenance")) and bool(e.get("method"))
        c3_ok &= ok
        height_rows.append((key, osm_ids.get(key, ""), "-", e["value"], e["verified"], ok, note))
    h100 = [r for r in height_rows if str(r[2]).strip() == "100"]
    audit_ok = len(h100) == 2 and all("metres" in ps[dim_of[r[0]]]["method"] for r in h100)
    c3_ok &= audit_ok
    # GLB height check for the tall structures
    g_top = float(tris[:, :, 2].max())
    results.append(("C3", "Heights follow OSM tags or cited/flagged source; height=100 unit audit",
                    f"{sum(1 for r in height_rows if r[5])}/{len(height_rows)} heights sourced or flagged; height=100 tags found: {len(h100)} (units = metres, value unverified)",
                    "all sourced or flagged; unit audit recorded", c3_ok,
                    f"site GLB max Z {g_top:.1f} m (Gigabay 116 m)"))

    # ---------------- Criterion 4: demolished High Bay / Mid Bay not standing
    osm_names = [json.dumps(e.get("tags", {})).lower() for e in base + san]
    osm_hb = sum(1 for s in osm_names if "high bay" in s or "mid bay" in s or "highbay" in s or "midbay" in s)
    kit_src = (REPO / "tools/kit/build_kit.py").read_text(encoding="utf-8").lower()
    dims_txt = json.dumps(dims).lower()
    import re
    code_ids = " ".join(re.findall(r"(?:def|class)\s+(\w+)", kit_src) + re.findall(r'"(SM_\w+)"', kit_src)).lower()
    names_in_kit = [n for n in ("highbay", "high_bay", "midbay", "mid_bay") if n in code_ids]
    demolished_listed = " ".join(dims["production_site_layout"]["demolished_not_modelled"]).lower()
    c4_ok = osm_hb == 0 and not names_in_kit and "high bay" in demolished_listed and "mid bay" in demolished_listed
    results.append(("C4", "High Bay and Mid Bay not modelled as standing (demolished per Wikipedia)",
                    f"OSM features named High/Mid Bay: {osm_hb}; kit builders/parts named High/Mid Bay: {len(names_in_kit)}",
                    "0 and 0", c4_ok, "Wikipedia SpaceX_Starbase: Mid Bay demolished Aug 2023; High Bay demolition began Mar 2025 for Gigabay"))

    # ---------------- Criterion 5: provenance of every production-site dimension
    missing = []
    count = 0
    for sec in ("production_site",):
        for k, e in dims[sec].items():
            count += 1
            prov = e.get("provenance", "")
            if not (prov.startswith("source: https://") or prov in ("photo-measured", "game assumption")):
                missing.append(k)
            elif not prov.startswith("source: https://") and not e.get("method", "").strip():
                missing.append(k)
    c5_ok = not missing
    results.append(("C5", "Every production_site dimension carries a source or photo-measured/assumption flag",
                    f"{count - len(missing)}/{count} entries", "all", c5_ok,
                    "Facade detail limited to #41 reference-backed doors/pilasters/girts; rocket garden stands are game assumptions (unverified)" + (f"; missing {missing}" if missing else "")))

    # ---------------- Criterion 6: tile coverage & P2 alignment tolerances
    all_pts = []
    for P in list(osm_utm.values()) + list(support.values()) + list(displays.values()):
        all_pts += P
    margin = min(min(p[0] + ox - bx0, bx1 - (p[0] + ox), oy - p[1] - by0, by1 - (oy - p[1])) for p in all_pts)
    dem = np.load(args.cache / "starbase_production_3dep_4033.npy").astype(np.float64)
    u16 = np.fromfile(args.terrain_out / "starbase_production" / "heightmap.r16", dtype="<u2").reshape(4033, 4033)
    rows_513 = tm.build_sample_axis(4033, tm.DEFAULT_GRID_N, float(meta["ref_pixel"][0]), pad_refine=True)
    cols_513 = tm.build_sample_axis(4033, tm.DEFAULT_GRID_N, float(meta["ref_pixel"][1]), pad_refine=True)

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
    for key, P in [(k, osm_utm[k]) for k in ("starfactory", "megabay1", "megabay2", "gigabay", "sanchez_site")] + list(support.items()):
        c = centroid(P)
        col, row = utm_to_px(c)
        rr, cc = int(round(row)), int(round(col))
        raw = float(dem[rr, cc])
        mz = mesh_z(row, col)
        elev_rows.append((key, raw, mz, abs(mz - raw)))
    max_dz = max(r[3] for r in elev_rows)
    naip_med_max = max(r[2] for r in naip_rows if not math.isnan(r[2]))
    sites = json.loads((REPO / "unreal/StarshipLanding/Content/Data/Sites.json").read_text(encoding="utf-8"))
    sb = next(s for s in sites["sites"] if s["id"] == "starbase")
    game_anchor = sph_ll(sb["productionSite"]["lat"], sb["productionSite"]["lon"])
    utm_anchor = utm_ll(sb["productionSite"]["lat"], sb["productionSite"]["lon"])
    frame_off = math.hypot(game_anchor[0] - utm_anchor[0], game_anchor[1] - utm_anchor[1])
    # P2 (#18) alignment status from the committed #18 report (tools/verify/check_terrain_alignment.py)
    p2_rows = {}
    p2_csv = REPO / "docs/env-checks/starbase-terrain-alignment.csv"
    if p2_csv.exists():
        for row in csv.reader(p2_csv.read_text(encoding="utf-8").splitlines()):
            if row and row[0] in ("C4", "C6", "C7"):
                p2_rows[row[0]] = row
    p2_ok = len(p2_rows) == 3 and all(any(c.strip().upper() == "PASS" for c in row) for row in p2_rows.values())
    c6_data_ok = margin > 0 and max_dz <= 0.5 and p2_ok
    p2_txt = "; ".join(f"#18 {k} {'PASS' if any(c.strip().upper() == 'PASS' for c in row) else 'FAIL'}" for k, row in sorted(p2_rows.items()))
    results.append(("C6", "Production site covered by starbase_production tile; P2 elevation & NAIP tolerances",
                    f"min tile margin {margin:.0f} m; mesh-vs-3DEP max dZ {max_dz:.3f} m; {p2_txt}",
                    "margin > 0; dZ <= 0.5 m; #18 C4/C6/C7 PASS", c6_data_ok,
                    f"Data/tile alignment in EPSG:32614. NOTE: UE places AProductionSiteProp via spherical LatLonToLocalM, {frame_off:.1f} m from the UTM tile position (pre-existing frame difference shared with #41/#42/#43)"))

    results.append(("C6b", "UE runtime placement of the production site on the EPSG:32614 extension tile",
                    f"AProductionSiteProp spawn is {frame_off:.1f} m from the UTM tile position of the Gigabay anchor",
                    "<= 3.0 m", False,
                    "GAP: UE SiteData uses spherical LatLonToLocalM; the #42 rollout corridor and #43 camera path share that game frame, so fixing it needs a coordinated frame change"))

    # ---------------- Criterion 7: media & licensing
    tracked = subprocess.run(["git", "ls-files"], cwd=REPO, capture_output=True, text=True).stdout.split()
    bad = [f for f in tracked if f.lower().endswith((".mp4", ".mov", ".webm", ".r16", ".zip", ".glb", ".fbx", ".uasset", ".tif", ".tiff"))
           or "docs/env-checks/local/" in f]
    src_txt = json.dumps(meta.get("sources", {})).lower()
    c7_ok = not bad and "openstreetmap" in src_txt and "3dep" in src_txt and "naip" in src_txt
    results.append(("C7", "Free government data, OSM (ODbL), freely licensed media only; no media committed",
                    f"{len(bad)} forbidden tracked files", "0", c7_ok,
                    "USGS 3DEP, USGS/USDA NAIP Plus, OSM ODbL; SpaceX photos local reference only"))

    # ---------------- Overlays
    args.overlay_dir.mkdir(parents=True, exist_ok=True)
    args.mirror_overlay_dir.mkdir(parents=True, exist_ok=True)
    try:
        font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 16)
        font_s = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 13)
    except Exception:
        font = font_s = ImageFont.load_default()

    def draw_overlay(name, keys_poly, title, pad=60, scale=1):
        pts = []
        for P in keys_poly:
            pts += P
        cols_ = [utm_to_px(p)[0] for p in pts]
        rows_ = [utm_to_px(p)[1] for p in pts]
        c0, c1 = int(min(cols_) - pad), int(max(cols_) + pad)
        r0, r1 = int(min(rows_) - pad), int(max(rows_) + pad)
        crop = naip.crop((c0, r0, c1, r1))
        if scale != 1:
            crop = crop.resize((crop.width * scale, crop.height * scale), Image.Resampling.LANCZOS)
        d = ImageDraw.Draw(crop)

        def P_(p):
            cx, cy = utm_to_px(p)
            return ((cx - c0) * scale, (cy - r0) * scale)
        return crop, d, P_

    colors = {"starfactory": (255, 0, 255), "megabay1": (255, 255, 0), "megabay2": (0, 255, 255), "gigabay": (255, 60, 60)}
    allpoly = [osm_utm[k] for k in osm_utm] + list(support.values())
    crop, d, P_ = draw_overlay("all", allpoly, "all", pad=50)
    d.line([P_(p) for p in osm_utm["sanchez_site"]] + [P_(osm_utm["sanchez_site"][0])], fill=(255, 140, 0), width=3)
    for key in ("starfactory", "gigabay", "megabay1", "megabay2"):
        d.line([P_(p) for p in osm_utm[key]] + [P_(osm_utm[key][0])], fill=colors[key], width=2)
    for key, P in support.items():
        d.line([P_(p) for p in P] + [P_(P[0])], fill=(0, 255, 0), width=2)
    for key, P in displays.items():
        d.line([P_(p) for p in P] + [P_(P[0])], fill=(255, 255, 255), width=2)
    # model walls in UTM (cyan dashed look: thin white overlay)
    for key, segs in overlays_model.items():
        for a, b in segs:
            d.line([P_(a), P_(b)], fill=(255, 255, 255), width=1)
    for a, b in curb_segs:
        d.line([P_(a), P_(b)], fill=(255, 255, 255), width=1)
    legend = ["Issue #19 production site: OSM outlines (colour) + modelled walls from SM_ProductionSite_Starbase (white)",
              "Starfactory magenta | Gigabay red | Mega Bay 1 yellow | Mega Bay 2 cyan | support green | Sanchez perimeter orange",
              f"Max footprint deviation {max_fp:.2f} m (limit 3.0 m). NAIP Plus (USGS/USDA, public domain); OSM (c) OpenStreetMap contributors, ODbL"]
    d.rectangle([0, 0, crop.width, 62], fill=(0, 0, 0))
    for i, t in enumerate(legend):
        d.text((8, 4 + i * 19), t, fill=(255, 255, 255), font=font_s)
    for key in ("starfactory", "gigabay", "megabay1", "megabay2"):
        c = centroid(osm_utm[key])
        d.text(P_(c), key, fill=colors[key], font=font)
    for key, P in support.items():
        d.text(P_(centroid(P)), key, fill=(0, 255, 0), font=font_s)
    out1 = args.overlay_dir / "issue19_production_site_overlay.png"
    crop.save(out1)
    crop.save(args.mirror_overlay_dir / out1.name)

    # zoom overlays on Mega Bays + Gigabay and on Sanchez rocket garden
    for nm, keys in (("issue19_megabays_gigabay_zoom.png", [osm_utm[k] for k in ("gigabay", "megabay1", "megabay2")] + [support["raptor_nest"]]),
                     ("issue19_sanchez_rocket_garden_zoom.png", [osm_utm["sanchez_site"]])):
        crop, d, P_ = draw_overlay(nm, keys, nm, pad=40, scale=2)
        if "sanchez" in nm:
            d.line([P_(p) for p in osm_utm["sanchez_site"]] + [P_(osm_utm["sanchez_site"][0])], fill=(255, 140, 0), width=3)
            for a, b in curb_segs:
                d.line([P_(a), P_(b)], fill=(255, 255, 255), width=1)
            for key, P in support.items():
                d.line([P_(p) for p in P] + [P_(P[0])], fill=(0, 255, 0), width=2)
            for key, P in displays.items():
                d.line([P_(p) for p in P] + [P_(P[0])], fill=(255, 255, 255), width=2)
                d.text(P_(centroid(P)), key, fill=(255, 255, 255), font=font_s)
        else:
            for key in ("gigabay", "megabay1", "megabay2", "starfactory"):
                d.line([P_(p) for p in osm_utm[key]] + [P_(osm_utm[key][0])], fill=colors[key], width=2)
            for key, segs in overlays_model.items():
                for a, b in segs:
                    d.line([P_(a), P_(b)], fill=(255, 255, 255), width=1)
        d.rectangle([0, 0, crop.width, 24], fill=(0, 0, 0))
        d.text((6, 4), f"Issue #19 {nm}: OSM outlines coloured, modelled walls white; max footprint deviation {max_fp:.2f} m", fill=(255, 255, 255), font=font_s)
        crop.save(args.overlay_dir / nm)
        crop.save(args.mirror_overlay_dir / nm)

    # ---------------- Report
    csv_path = args.report.with_suffix(".csv")
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["criterion", "check", "measured", "limit", "status", "notes"])
        for r in results:
            w.writerow([r[0], r[1], r[2], r[3], "PASS" if r[4] else "FAIL", r[5]])
        w.writerow([])
        w.writerow(["feature", "osm", "wall_to_osm_max_m", "osm_to_wall_max_m", "max_deviation_m", "status", "notes"])
        for r in fp_rows:
            w.writerow([r[0], r[1]] + [f"{v:.2f}" if isinstance(v, float) else v for v in r[2:5]] + ["PASS" if r[5] else "FAIL", r[6]])

    L = []
    L.append("# Starbase Production Site Verification Report (Issue #19)\n")
    L.append(f"**CRS:** {BT}EPSG:32614{BT} (WGS 84 / UTM Zone 14N) local metres from Pad A · **Tile:** {BT}starbase_production{BT} 4033x4033 @ 1 m/px · **Model:** {BT}SM_ProductionSite_Starbase{BT} (built by {BT}tools/kit/build_kit.py{BT})\n")
    L.append("## Data Sources & Attribution\n")
    L.append("- **Elevation:** U.S. Geological Survey, 3D Elevation Program (3DEP) (Public domain).")
    L.append("- **Aerial Imagery:** USGS The National Map NAIP Plus / USDA FSA NAIP (Public domain).")
    L.append("- **Footprints:** © OpenStreetMap contributors, Open Database License (ODbL 1.0). Sanchez site relation/17099726 fetched from the Overpass API because it is not in the cached bbox extract.")
    L.append("- **Demolition status:** Wikipedia, SpaceX Starbase (High Bay / Mid Bay). SpaceX photos are local reference only and are not committed.\n")
    L.append("## Acceptance Criteria Summary\n")
    L.append("| # | Criterion | Measured | Limit | Status | Notes |")
    L.append("|---|---|---|---|---|---|")
    for r in results:
        L.append(f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} | **{'PASS' if r[4] else 'FAIL'}** | {r[5]} |")
    L.append("\n## C1 OSM Placement (EPSG:32614 local metres from Pad A)\n")
    L.append("| Feature | OSM | Found | OSM centroid (x, y) m | Centroid error m | Max vertex error m | Status |")
    L.append("|---|---|---|---|---|---|---|")
    for r in placement_rows:
        L.append(f"| {r[0]} | {BT}{r[1]}{BT} | {r[2]} | ({r[3][0]:.2f}, {r[3][1]:.2f}) | {r[4]:.3f} | {r[5]:.3f} | {'PASS' if r[6] else 'FAIL'} |")
    L.append("\n## C2 Footprint Accuracy (built GLB walls vs OSM outlines)\n")
    L.append("| Feature | OSM | Model -> OSM max m | OSM -> model max m | Max deviation m | Status | Notes |")
    L.append("|---|---|---|---|---|---|---|")
    for r in fp_rows:
        vals = ["-" if isinstance(v, float) and math.isnan(v) else f"{v:.2f}" for v in r[2:5]]
        L.append(f"| {r[0]} | {BT}{r[1]}{BT} | {vals[0]} | {vals[1]} | {vals[2]} | {'PASS' if r[5] else 'FAIL'} | {r[6]} |")
    L.append("\n## OSM Outlines vs NAIP Plus Edges (median perpendicular distance to strongest image gradient, sampled every 4 m, +-6 m search)\n")
    L.append("| Feature | OSM | Median offset m | Samples |")
    L.append("|---|---|---|---|")
    for r in naip_rows:
        L.append(f"| {r[0]} | {BT}{r[1]}{BT} | {r[2]:.2f} | {r[3]} |")
    L.append("\nNAIP edge detection is noisy where roofs cast shadows or buildings share walls (Gigabay/Starfactory/Mega Bay joins), so it is reported as supporting evidence; the footprint tolerance is measured against the OSM outlines, which #18 aligned to NAIP within 3.0 m (GCP-11/12).\n")
    L.append("## C3 Heights & OSM height=100 Unit Audit\n")
    L.append("| Feature | OSM | OSM height tag | Model height m | Verified | Provenance OK | Note |")
    L.append("|---|---|---|---|---|---|---|")
    for r in height_rows:
        L.append(f"| {r[0]} | {BT}{r[1]}{BT} | {r[2]} | {r[3]} | {r[4]} | {r[5]} | {r[6]} |")
    L.append("\n**height=100 audit:** OSM ways 984432804 (Mega Bay) and 1174313744 (Mega Bay 2) carry {BT}height=100{BT} with no unit suffix. "
             "[OSM Key:height](https://wiki.openstreetmap.org/wiki/Key:height) defaults to metres when no unit is given. "
             "A feet reading (100 ft = 30.48 m) is physically inconsistent: Mega Bay 1 stacks the 71 m Super Heavy booster and Mega Bay 2 stacks the ~52 m Starship upper stage ([SpaceX](https://www.spacex.com/vehicles/starship/), Wikipedia SpaceX Starbase). "
             "Pre-construction press estimated the \"wide bay\" at 90-100 m (~300-330 ft) tall ([Teslarati](https://www.teslarati.com/spacex-starbase-starts-wide-bay-assembly/)). "
             "Conclusion: the tags are **metres (100 m)**; the 100 m value itself has no independent survey, so {BT}verified=false{BT} in {BT}kit_dims.json{BT}.\n")
    L.append("## C6 Coverage & Elevation (513x513 pad-refined mesh vs raw 3DEP)\n")
    L.append("| Feature | Raw 3DEP m | Mesh Z m | abs dZ m |")
    L.append("|---|---|---|---|")
    for r in elev_rows:
        L.append(f"| {r[0]} | {r[1]:.3f} | {r[2]:.3f} | {r[3]:.3f} |")
    L.append("\n## Coordinate Frame Note\n")
    L.append(f"- Footprints are stored twice in {BT}kit_dims.json > production_site_osm19{BT}: {BT}polygon_rel_m{BT} (game frame, spherical Pad A local metres, matching the kit/rollout/aerial sequence frame) and {BT}polygon_utm_local_m{BT} (EPSG:32614).")
    L.append(f"- The Gigabay anchor is ({anchor_game[0]:.2f}, {anchor_game[1]:.2f}) in the game frame and ({utm_anchor[0]:.2f}, {utm_anchor[1]:.2f}) in EPSG:32614; offset {frame_off:.2f} m. "
             "UE spawns {BT}AProductionSiteProp{BT} at the game-frame position while {BT}build_levels.py{BT} places the {BT}starbase_production{BT} tile in EPSG:32614, so in UE the production site sits ~{frame_off:.0f} m from its NAIP position on the extension tile. "
             "This predates #19 and is shared with the #42 rollout corridor and #43 camera path (both authored in the game frame); moving only the production site would break the rollout hand-off, so it is reported here rather than changed.\n")
    L.append("## Overlays (local only, git-ignored)\n")
    for nm in ("issue19_production_site_overlay.png", "issue19_megabays_gigabay_zoom.png", "issue19_sanchez_rocket_garden_zoom.png"):
        L.append(f"- {BT}docs/env-checks/local/{nm}{BT} (mirror: {BT}/Volumes/backuphome/starship/refs/masks/issue19/{nm}{BT})")
    args.report.write_text("\n".join(L) + "\n", encoding="utf-8")

    for r in results:
        print(f"[{'PASS' if r[4] else 'FAIL'}] {r[0]} {r[1]}: {r[2]} (limit {r[3]})")
    for r in fp_rows:
        print("   footprint", r[0], [round(v, 2) if isinstance(v, float) else v for v in r[2:5]], "PASS" if r[5] else "FAIL", r[6])
    for r in naip_rows:
        print("   naip", r[0], round(r[2], 2), r[3])
    print(f"frame offset game vs UTM: {frame_off:.2f} m; tile margin {margin:.0f} m; max dZ {max_dz:.3f}")
    return 0 if all(r[4] for r in results if r[0] != "C6b") else 1


if __name__ == "__main__":
    raise SystemExit(main())
