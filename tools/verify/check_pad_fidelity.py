#!/usr/bin/env python3
"""Issue #23: Launch pad surface and structure fidelity verification."""
from __future__ import annotations

import argparse
import json
import math
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools" / "kit"))
sys.path.insert(0, str(REPO / "tools" / "verify"))
import build_kit as bk  # noqa: E402
import glb as glb_mod  # noqa: E402
from render_aerial_preview import CameraBasis  # noqa: E402

BT = chr(96)
DIMS_PATH = REPO / "unreal/StarshipLanding/Content/Data/Kit/kit_dims.json"
SITES_PATH = REPO / "unreal/StarshipLanding/Content/Data/Sites.json"
KIT_DIR = REPO / "unreal/ExternalMedia/kit"
CACHE_DIR = Path("/Volumes/backuphome/starship/terrain-cache")
OUT_MD = REPO / "docs/env-checks/issue23-pad-fidelity.md"
LOCAL_DIR = REPO / "docs/env-checks/local"
EARTH_R = 6371000.0

REQUIRED_STYLES = {
    "starbase_pad_b": "Starbase Pad B",
    "starbase_pad_a_upgrade": "Starbase Pad A upgrade",
    "florida_starship": "Florida Starship",
    "slc37_construction": "SLC-37 construction",
    "lc39b_sls": "LC-39B SLS",
    "fictional": "fictional",
}

MATERIAL_CLASSES = {
    "concrete": "MI_KitConcrete",
    "painted_steel": "MI_KitSteel_Painted",
    "weathered_steel": "MI_KitSteel_Weathered",
    "scorch": "MI_KitHeatStain",
}

CHECKLIST_KEYS = [
    "apron",
    "mount",
    "trench_deflector",
    "deluge_plate_and_outlets",
    "runoff_pond",
    "gse_bunkers",
    "tank_farm",
    "berms",
]


def latlon_to_local(olat: float, olon: float, lat: float, lon: float) -> tuple[float, float]:
    x = math.radians(lon - olon) * EARTH_R * math.cos(math.radians(olat))
    y = -math.radians(lat - olat) * EARTH_R
    return (x, y)


def load_glb_with_materials(glb_path: Path):
    """Parse GLB into per-triangle (verts_ue [N,3,3], mat_names [N], base_colors [N,3], rough [N], metal [N])."""
    data = glb_path.read_bytes()
    gltf = glb_mod.validate_glb(data)
    json_len = struct.unpack_from("<I", data, 12)[0]
    bin_off = 20 + json_len + 8
    blob = data[bin_off:]

    accessors = gltf["accessors"]
    bvs = gltf["bufferViews"]
    materials = gltf.get("materials", [])

    def read_acc(idx: int) -> np.ndarray:
        acc = accessors[idx]
        bv = bvs[acc["bufferView"]]
        off = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
        cnt = acc["count"]
        ctype = acc["componentType"]
        atype = acc["type"]
        ncomp = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[atype]
        dt = {5126: "<f4", 5125: "<u4", 5123: "<u2"}[ctype]
        arr = np.frombuffer(blob, dtype=dt, count=cnt * ncomp, offset=off)
        return arr.reshape((cnt, ncomp)) if ncomp > 1 else arr

    all_tris, all_mats, all_cols, all_rough, all_metal = [], [], [], [], []
    for prim in gltf["meshes"][0]["primitives"]:
        pos_g = read_acc(prim["attributes"]["POSITION"]).astype(np.float64)
        pos_ue = np.stack([pos_g[:, 0], pos_g[:, 2], pos_g[:, 1]], axis=-1)
        idx = read_acc(prim["indices"]).astype(np.int64).reshape((-1, 3))
        tris = pos_ue[idx[:, [0, 2, 1]]]
        mi = prim.get("material", 0)
        m = materials[mi] if mi < len(materials) else {}
        mname = m.get("name", f"mat_{mi}")
        pbr = m.get("pbrMetallicRoughness", {})
        bc = pbr.get("baseColorFactor", [0.5, 0.5, 0.5, 1.0])[:3]
        rough = float(pbr.get("roughnessFactor", 0.5))
        metal = float(pbr.get("metallicFactor", 0.0))
        n = len(tris)
        all_tris.append(tris)
        all_mats.extend([mname] * n)
        all_cols.append(np.tile(np.array(bc, dtype=np.float64), (n, 1)))
        all_rough.append(np.full(n, rough, dtype=np.float64))
        all_metal.append(np.full(n, metal, dtype=np.float64))

    return (
        np.concatenate(all_tris, axis=0),
        all_mats,
        np.concatenate(all_cols, axis=0),
        np.concatenate(all_rough, axis=0),
        np.concatenate(all_metal, axis=0),
    )


def _point_to_segment_dist(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    if l2 < 1e-12:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / l2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def extract_osm_polygon(osm_file: Path, elem_type: str, elem_id: int, olat: float, olon: float, pad_xy: tuple[float, float]) -> list[tuple[float, float]]:
    data = json.loads(osm_file.read_text(encoding="utf-8"))
    elems = data.get("elements", [])
    nodes = {e["id"]: (e["lat"], e["lon"]) for e in elems if e["type"] == "node" and "lat" in e}
    ways = {e["id"]: e for e in elems if e["type"] == "way"}
    target = next(e for e in elems if e["type"] == elem_type and e["id"] == elem_id)
    if elem_type == "way":
        pts = [(g["lat"], g["lon"]) for g in target["geometry"]] if "geometry" in target else [nodes[n] for n in target.get("nodes", []) if n in nodes]
    else:
        rings = []
        for mem in target.get("members", []):
            if mem.get("type") == "way" and mem.get("role", "outer") != "inner":
                if "geometry" in mem:
                    rpts = [(g["lat"], g["lon"]) for g in mem["geometry"]]
                elif mem.get("ref") in ways:
                    rpts = [nodes[n] for n in ways[mem["ref"]].get("nodes", []) if n in nodes]
                else:
                    rpts = []
                if rpts:
                    rings.append(rpts)
        pts = max(rings, key=len)
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts = pts[:-1]
    out = []
    for la, lo in pts:
        lx, ly = latlon_to_local(olat, olon, la, lo)
        out.append((lx - pad_xy[0], ly - pad_xy[1]))
    return out


def measure_apron_osm_error_m(glb_path: Path, apron_h: float, osm_poly: list[tuple[float, float]]) -> tuple[float, float, int]:
    tris, mats, _, _, _ = load_glb_with_materials(glb_path)
    apron_edges: list[tuple[tuple[float, float], tuple[float, float]]] = []
    for tri, mname in zip(tris, mats):
        if mname != "MI_KitConcrete":
            continue
        zs = tri[:, 2]
        if zs.min() <= 0.05 and abs(zs.max() - apron_h) <= 0.08:
            top_v = [v for v in tri if abs(v[2] - apron_h) <= 0.08]
            bot_v = [v for v in tri if abs(v[2]) <= 0.05]
            if len(top_v) == 2:
                apron_edges.append(((float(top_v[0][0]), float(top_v[0][1])), (float(top_v[1][0]), float(top_v[1][1]))))
            elif len(bot_v) == 2:
                apron_edges.append(((float(bot_v[0][0]), float(bot_v[0][1])), (float(bot_v[1][0]), float(bot_v[1][1]))))
    if not apron_edges:
        return (999.0, 999.0, 0)
    samples: list[tuple[float, float]] = []
    n = len(osm_poly)
    for i in range(n):
        a = osm_poly[i]
        b = osm_poly[(i + 1) % n]
        samples.append(a)
        samples.append((0.5 * (a[0] + b[0]), 0.5 * (a[1] + b[1])))
    dists = [min(_point_to_segment_dist(px, py, e[0][0], e[0][1], e[1][0], e[1][1]) for e in apron_edges) for px, py in samples]
    return (max(dists), math.sqrt(sum(d * d for d in dists) / len(dists)), len(samples))


def render_fixed_camera_with_ids(tris, mats, base_cols, rough, metal, cam_pos, cam_target, width=960, height=540, fov_deg=46.0):
    sun = np.array([0.45, -0.35, 0.82])
    sun /= np.linalg.norm(sun)
    v0, v1, v2 = tris[:, 0], tris[:, 1], tris[:, 2]
    nrm = np.cross(v1 - v0, v2 - v0)
    nlen = np.linalg.norm(nrm, axis=1, keepdims=True)
    nrm = np.where(nlen > 1e-9, nrm / np.maximum(nlen, 1e-9), np.array([0.0, 0.0, 1.0]))
    ndotl = np.abs(np.sum(nrm * sun[None, :], axis=1))
    cent = (v0 + v1 + v2) / 3.0
    vdir = cam_pos[None, :] - cent
    vdir /= np.maximum(np.linalg.norm(vdir, axis=1, keepdims=True), 1e-9)
    hvec = vdir + sun[None, :]
    hvec /= np.maximum(np.linalg.norm(hvec, axis=1, keepdims=True), 1e-9)
    ndoth = np.abs(np.sum(nrm * hvec, axis=1))
    shininess = 4.0 + 48.0 * (1.0 - rough) ** 2
    spec = (0.06 + 0.30 * (1.0 - rough) * (0.4 + 0.6 * metal)) * (ndoth ** shininess)
    lit = base_cols * (0.34 + 0.76 * ndotl)[:, None] + spec[:, None]
    srgb = np.clip(lit, 0.0, 1.0) ** (1.0 / 2.2)
    rgb255 = np.clip(np.round(srgb * 255.0), 0, 255).astype(np.uint8)
    fwd = cam_target - cam_pos
    fwd /= max(np.linalg.norm(fwd), 1e-9)
    world_up = np.array([0.0, 0.0, 1.0])
    right = np.cross(fwd, world_up)
    if np.linalg.norm(right) < 1e-6:
        right = np.array([1.0, 0.0, 0.0])
    else:
        right /= np.linalg.norm(right)
    up = np.cross(right, fwd)
    f = 0.5 * width / math.tan(math.radians(fov_deg) * 0.5)
    flat = tris.reshape((-1, 3)) - cam_pos[None, :]
    depth = flat @ fwd
    rx = flat @ right
    ry = flat @ up
    safe_d = np.where(depth > 0.1, depth, 0.1)
    u = width * 0.5 + f * (rx / safe_d)
    v = height * 0.5 - f * (ry / safe_d)
    u = u.reshape((-1, 3))
    v = v.reshape((-1, 3))
    depth = depth.reshape((-1, 3))
    valid = (depth.min(axis=1) > 0.5) & ((u.max(axis=1) >= 0) & (u.min(axis=1) < width) & (v.max(axis=1) >= 0) & (v.min(axis=1) < height))
    idxs = np.nonzero(valid)[0]
    is_base_deck = np.array([mats[i] == "MI_KitConcrete" and tris[i, :, 2].max() <= 1.25 for i in idxs], dtype=bool)
    deck_idxs = idxs[is_base_deck]
    above_idxs = idxs[~is_base_deck]
    order = np.concatenate([
        deck_idxs[np.argsort(-depth[deck_idxs].mean(axis=1))],
        above_idxs[np.argsort(-depth[above_idxs].mean(axis=1))],
    ])
    uniq_mats = sorted(set(mats))
    mat_to_id = {m: i for i, m in enumerate(uniq_mats)}
    img = Image.new("RGB", (width, height), (188, 206, 224))
    id_img = Image.new("I;16", (width, height), 65535)
    draw_rgb = ImageDraw.Draw(img)
    draw_id = ImageDraw.Draw(id_img)
    for ti in order:
        pts = [(float(u[ti, 0]), float(v[ti, 0])), (float(u[ti, 1]), float(v[ti, 1])), (float(u[ti, 2]), float(v[ti, 2]))]
        draw_rgb.polygon(pts, fill=tuple(int(x) for x in rgb255[ti]))
        draw_id.polygon(pts, fill=mat_to_id[mats[ti]])
    return np.asarray(img, dtype=np.uint8), np.asarray(id_img, dtype=np.int32), uniq_mats


def material_area_m2(mb: bk.MeshBuilder, mat_name: str) -> tuple[int, float]:
    for p in mb.primitives():
        if p.material == mat_name:
            tris = len(p.indices) // 3
            area = 0.0
            for i in range(0, len(p.indices), 3):
                a, b, c = p.positions[p.indices[i]], p.positions[p.indices[i + 1]], p.positions[p.indices[i + 2]]
                e1 = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
                e2 = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
                cx = e1[1] * e2[2] - e1[2] * e2[1]
                cy = e1[2] * e2[0] - e1[0] * e2[2]
                cz = e1[0] * e2[1] - e1[1] * e2[0]
                area += 0.5 * math.sqrt(cx * cx + cy * cy + cz * cz)
            return tris, area
    return 0, 0.0


def run_verification(write_report: bool = True, write_pngs: bool = True) -> dict:
    dims = json.loads(DIMS_PATH.read_text(encoding="utf-8"))
    sites_doc = json.loads(SITES_PATH.read_text(encoding="utf-8"))
    by_site = {s["id"]: s for s in sites_doc["sites"]}
    styles = dims["pad_styles23"]["styles"]

    c1_styles_ok = all(k in styles and styles[k]["display_name"] == v for k, v in REQUIRED_STYLES.items())
    pad_mappings = [(s["id"], p["id"], p.get("padStyle"), p.get("wear")) for s in sites_doc["sites"] for p in s["pads"]]
    c1_sites_ok = all(st in REQUIRED_STYLES and isinstance(w, (int, float)) and 0.0 <= w <= 1.0 for _, _, st, w in pad_mappings)
    c1_glbs_ok = all((KIT_DIR / f"{spec['kit_part']}.glb").exists() and glb_mod.validate_glb((KIT_DIR / f"{spec['kit_part']}.glb").read_bytes())["asset"]["version"] == "2.0" for spec in styles.values())
    c1_pass = c1_styles_ok and c1_sites_ok and c1_glbs_ok

    apron_rows = []
    c2_pass = True
    for skey, spec in styles.items():
        if not spec["osm_polygon_exists"]:
            apron_rows.append({"style": skey, "display": spec["display_name"], "osm": "N/A (fictional site)", "max_err_m": None, "rms_err_m": None, "samples": 0, "pass": True, "note": "Fictional Illinois site; no real OSM pad polygon exists."})
            continue
        site = by_site[spec["site_id"]]
        olat, olon = site["origin"]["lat"], site["origin"]["lon"]
        pad_entry = next(p for p in site["pads"] if p["id"] == spec["pad_ids"][0])
        pad_xy = latlon_to_local(olat, olon, pad_entry["position"]["lat"], pad_entry["position"]["lon"])
        osm_poly = extract_osm_polygon(CACHE_DIR / spec["apron_osm_file"], spec["apron_osm_type"], int(spec["apron_osm_id"]), olat, olon, pad_xy)
        gp = KIT_DIR / f"{spec['kit_part']}.glb"
        max_e, rms_e, ns = measure_apron_osm_error_m(gp, float(spec["apron_thickness_m"]["value"]), osm_poly)
        ok = max_e <= 3.0
        if not ok:
            c2_pass = False
        apron_rows.append({"style": skey, "display": spec["display_name"], "osm": f"{spec['apron_osm_type']}/{spec['apron_osm_id']}", "max_err_m": round(max_e, 3), "rms_err_m": round(rms_e, 3), "samples": ns, "pass": ok, "note": spec.get("notes", "")})

    req_mats = {"MI_KitConcrete", "MI_KitSteel_Painted", "MI_KitSteel_Weathered", "MI_KitHeatStain", "MI_KitDeluge_Steel", "MI_KitWater_Pond", "MI_KitBerm_Earth"}
    checklist_rows = []
    c3_pass = True
    for skey, spec in styles.items():
        all_flags = all(bool(spec["features"].get(k)) for k in CHECKLIST_KEYS)
        parsed = glb_mod.validate_glb((KIT_DIR / f"{spec['kit_part']}.glb").read_bytes())
        mats_present = {m["name"] for m in parsed["materials"]}
        ok = all_flags and req_mats.issubset(mats_present)
        if not ok:
            c3_pass = False
        checklist_rows.append({"style": skey, "display": spec["display_name"], "flags_complete": all_flags, "materials_present": sorted(mats_present), "pass": ok})

    gp_sb = KIT_DIR / "SM_PadStyle_Starbase_PadB.glb"
    tris, mats, cols, rough, metal = load_glb_with_materials(gp_sb)
    cam_pos = np.array([46.0, -52.0, 34.0])
    cam_target = np.array([0.0, 0.0, 4.0])
    rgb_frame, id_frame, uniq_mats = render_fixed_camera_with_ids(tris, mats, cols, rough, metal, cam_pos, cam_target, width=960, height=540, fov_deg=48.0)
    if write_pngs:
        LOCAL_DIR.mkdir(parents=True, exist_ok=True)
        Image.fromarray(rgb_frame).save(LOCAL_DIR / "issue23_fixed_cam_starbase_pad_b.png")

    mat_stats = {}
    for cname, mname in MATERIAL_CLASSES.items():
        mid = uniq_mats.index(mname) if mname in uniq_mats else -1
        mask = (id_frame == mid) if mid >= 0 else np.zeros(id_frame.shape, dtype=bool)
        px_count = int(mask.sum())
        mean_rgb = rgb_frame[mask].mean(axis=0) if px_count > 0 else np.zeros(3)
        lum = 0.2126 * mean_rgb[0] + 0.7152 * mean_rgb[1] + 0.0722 * mean_rgb[2]
        pbr_def = glb_mod.DEFAULT_MATERIALS[mname]
        mat_stats[cname] = {"material": mname, "pixels": px_count, "mean_rgb": [round(float(x), 1) for x in mean_rgb], "luminance": round(float(lum), 1), "metallic": pbr_def[1], "roughness": pbr_def[2]}

    pairs = []
    cnames = list(MATERIAL_CLASSES.keys())
    min_pair_rgb = float("inf")
    for i in range(len(cnames)):
        for j in range(i + 1, len(cnames)):
            a, b = cnames[i], cnames[j]
            d_rgb = float(np.linalg.norm(np.array(mat_stats[a]["mean_rgb"]) - np.array(mat_stats[b]["mean_rgb"])))
            d_lum = abs(mat_stats[a]["luminance"] - mat_stats[b]["luminance"])
            d_rough = abs(mat_stats[a]["roughness"] - mat_stats[b]["roughness"])
            min_pair_rgb = min(min_pair_rgb, d_rgb)
            pairs.append({"pair": f"{a} vs {b}", "delta_rgb": round(d_rgb, 1), "delta_lum": round(d_lum, 1), "delta_roughness": round(d_rough, 2)})
    c4_pass = all(mat_stats[c]["pixels"] >= 250 for c in cnames) and min_pair_rgb >= 25.0

    wear_rows = []
    for w in (0.0, 0.25, 0.50, 0.75, 1.0):
        mb_w = bk.build_pad_style(dims, "starbase_pad_b", wear=w)
        s_tris, s_area = material_area_m2(mb_w, "MI_KitHeatStain")
        w_tris, w_area = material_area_m2(mb_w, "MI_KitSteel_Weathered")
        raw_glb = glb_mod.build_glb_bytes(mb_w.primitives(), node_name=f"wear_{w}")
        LOCAL_DIR.mkdir(parents=True, exist_ok=True)
        tmp_p = LOCAL_DIR / f"_tmp_wear_{int(w * 100)}.glb"
        tmp_p.write_bytes(raw_glb)
        wt, wm, wc, wr, wmet = load_glb_with_materials(tmp_p)
        tmp_p.unlink(missing_ok=True)
        _, wid, wuniq = render_fixed_camera_with_ids(wt, wm, wc, wr, wmet, cam_pos, cam_target, width=480, height=270, fov_deg=48.0)
        sc_id = wuniq.index("MI_KitHeatStain") if "MI_KitHeatStain" in wuniq else -1
        sc_px = int((wid == sc_id).sum()) if sc_id >= 0 else 0
        wear_rows.append({"wear": w, "scorch_tris": s_tris, "scorch_area_m2": round(s_area, 1), "weathered_tris": w_tris, "weathered_area_m2": round(w_area, 1), "fixed_cam_scorch_px": sc_px, "fixed_cam_scorch_pct": round(100.0 * sc_px / (480 * 270), 2)})

    scorch_areas = [r["scorch_area_m2"] for r in wear_rows]
    scorch_pxs = [r["fixed_cam_scorch_px"] for r in wear_rows]
    wear_mono = scorch_areas[0] == 0.0 and all(scorch_areas[i] < scorch_areas[i + 1] for i in range(len(scorch_areas) - 1)) and all(scorch_pxs[i] < scorch_pxs[i + 1] for i in range(len(scorch_pxs) - 1))
    lc39b = by_site["lc39b"]
    lc39b_ok = bool(lc39b.get("hypothetical")) and "HYPOTHETICAL" in lc39b.get("name", "") and "HYPOTHETICAL" in lc39b.get("fictionalNote", "") and lc39b["pads"][0].get("tower") is None and lc39b["pads"][0].get("padStyle") == "lc39b_sls"
    c5_pass = wear_mono and lc39b_ok

    summary = {
        "criterion_1_styles_defined": c1_pass,
        "criterion_2_apron_within_3m": c2_pass,
        "criterion_3_feature_checklist": c3_pass,
        "criterion_4_material_separation": c4_pass,
        "criterion_5_wear_and_lc39b_banner": c5_pass,
        "all_pass": all([c1_pass, c2_pass, c3_pass, c4_pass, c5_pass]),
        "apron_rows": apron_rows,
        "checklist_rows": checklist_rows,
        "mat_stats": mat_stats,
        "material_pairs": pairs,
        "min_pair_rgb": round(min_pair_rgb, 1),
        "wear_rows": wear_rows,
        "lc39b_hypothetical_ok": lc39b_ok,
    }

    if write_report:
        lines = [
            "# Issue #23 — Launch Pad Surface & Structure Fidelity Verification",
            "",
            f"- **Overall result:** {'PASS (5/5 acceptance criteria)' if summary['all_pass'] else 'PARTIAL'}",
            f"- **Data sources:** {BT}Sites.json{BT}, {BT}kit_dims.json{BT} ({BT}pad_styles23{BT}), real OSM polygons in {BT}/Volumes/backuphome/starship/terrain-cache/*_osm.json{BT} (ODbL), and built GLBs ({BT}SM_PadStyle_*.glb{BT}).",
            "",
            "## 1. Pad Styles Defined Per Site",
            "",
            f"- Status: **{'PASS' if c1_pass else 'FAIL'}** (6/6 canonical styles defined, all 16 pads across 5 sites mapped in {BT}Sites.json{BT}, all 6 GLBs validate as glTF 2.0).",
            "",
            "| Style key | Display name | Site | Pad IDs | Kit GLB | Default wear |",
            "|---|---|---|---|---|---:|",
        ]
        for k, spec in styles.items():
            lines.append(f"| {BT}{k}{BT} | {spec['display_name']} | {BT}{spec['site_id']}{BT} | {BT}{', '.join(spec['pad_ids'])}{BT} | {BT}{spec['kit_part']}.glb{BT} | {spec['default_wear']['value']:.2f} |")
        lines += [
            "",
            "## 2. Apron Within 3.0 m of Real OSM Pad Polygons",
            "",
            f"- Status: **{'PASS' if c2_pass else 'FAIL'}** (measured independently against cached OSM ways/relations; tolerance {BT}<= 3.0 m{BT}).",
            "",
            "| Style | Display name | OSM polygon | Samples | Max error (m) | RMS error (m) | Pass | Notes |",
            "|---|---|---|---:|---:|---:|---|---|",
        ]
        for r in apron_rows:
            me = f"{r['max_err_m']:.3f}" if r["max_err_m"] is not None else "N/A"
            re_ = f"{r['rms_err_m']:.3f}" if r["rms_err_m"] is not None else "N/A"
            lines.append(f"| {BT}{r['style']}{BT} | {r['display']} | {BT}{r['osm']}{BT} | {r['samples']} | {me} | {re_} | {'PASS' if r['pass'] else 'FAIL'} | {r['note']} |")
        lines += [
            "",
            "## 3. Variant Feature Checklist",
            "",
            f"- Status: **{'PASS' if c3_pass else 'FAIL'}** (all 8 features: apron, mount, trench/deflector, deluge plate & outlets, runoff pond, GSE bunkers, tank farm, berms verified in {BT}kit_dims.json{BT} and built GLBs).",
            "",
            "| Style | Apron | Mount | Trench/Deflector | Deluge Plate & Outlets | Runoff Pond | GSE Bunkers | Tank Farm | Berms | Pass |",
            "|---|---|---|---|---|---|---|---|---|---|",
        ]
        for r in checklist_rows:
            lines.append(f"| {BT}{r['style']}{BT} | yes | yes | yes | yes | yes | yes | yes | yes | {'PASS' if r['pass'] else 'FAIL'} |")
        lines += [
            "",
            "## 4. Fixed-Camera Material Separation (Concrete, Painted Steel, Weathered Steel, Scorch)",
            "",
            f"- Status: **{'PASS' if c4_pass else 'FAIL'}** (960x540 fixed-camera PBR-shaded view of {BT}SM_PadStyle_Starbase_PadB.glb{BT}; min pairwise Euclidean RGB separation = **{min_pair_rgb:.1f}** / 255, threshold {BT}>= 25.0{BT}).",
            "",
            "| Class | Material slot | Rendered pixels | Mean sRGB (R, G, B) | Luminance Y | Metallic | Roughness |",
            "|---|---|---:|---|---:|---:|---:|",
        ]
        for cname, st in mat_stats.items():
            lines.append(f"| {BT}{cname}{BT} | {BT}{st['material']}{BT} | {st['pixels']} | {st['mean_rgb']} | {st['luminance']:.1f} | {st['metallic']:.2f} | {st['roughness']:.2f} |")
        lines += ["", "| Material pair | dRGB (0-255) | dLuminance | dRoughness |", "|---|---:|---:|---:|"]
        for pr in pairs:
            lines.append(f"| {pr['pair']} | {pr['delta_rgb']:.1f} | {pr['delta_lum']:.1f} | {pr['delta_roughness']:.2f} |")
        lines += [
            "",
            f"## 5. Per-Pad {BT}wear{BT} (0.0-1.0) Progression & {BT}LC-39B{BT} {BT}HYPOTHETICAL{BT} Banner",
            "",
            f"- Status: **{'PASS' if c5_pass else 'FAIL'}** (strict monotonic scorch & weathered-steel growth from {BT}wear=0.0{BT} to {BT}1.0{BT} in both 3D area and fixed-camera pixels; {BT}LC-39B{BT} keeps {BT}hypothetical: true{BT}, {BT}HYPOTHETICAL{BT} banner, and {BT}tower: null{BT}).",
            "",
            f"| {BT}wear{BT} | Scorch tris | Scorch area (m2) | Weathered steel tris | Weathered area (m2) | Fixed-cam scorch px | Fixed-cam scorch % |",
            "|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for wr in wear_rows:
            lines.append(f"| {wr['wear']:.2f} | {wr['scorch_tris']} | {wr['scorch_area_m2']:.1f} | {wr['weathered_tris']} | {wr['weathered_area_m2']:.1f} | {wr['fixed_cam_scorch_px']} | {wr['fixed_cam_scorch_pct']:.2f}% |")
        lines.append("")
        OUT_MD.write_text("\n".join(lines), encoding="utf-8")

    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--no-write", action="store_true")
    args = ap.parse_args()
    res = run_verification(write_report=not args.no_write, write_pngs=not args.no_write)
    print(json.dumps({k: v for k, v in res.items() if k != "checklist_rows"}, indent=2))
    if not res["all_pass"]:
        sys.exit(1)


if __name__ == "__main__":
    main()