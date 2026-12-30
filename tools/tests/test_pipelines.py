"""Offline tests for the terrain and media pipelines and the Unreal site data. No network, no Unreal.

Run: python -m unittest discover -s tools/tests -v
"""
from __future__ import annotations

import json
import math
import re
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools" / "media"))
sys.path.insert(0, str(REPO / "tools" / "terrain"))

import fetch_media  # noqa: E402

SITES = json.loads((REPO / "unreal/StarshipLanding/Content/Data/Sites.json").read_text(encoding="utf-8"))
TERRAIN = json.loads((REPO / "tools/terrain/terrain_sites.json").read_text(encoding="utf-8"))
MEDIA = json.loads((REPO / "tools/media/media_sources.json").read_text(encoding="utf-8"))
MANIFEST = json.loads((REPO / "unreal/StarshipLanding/Content/Data/MediaManifest.json").read_text(encoding="utf-8"))
CPP_TEST = (REPO / "unreal/tests/flightcore/test_flightcore.cpp").read_text(encoding="utf-8")
EARTH_R = 6371000.0
UE_SIZES = {127, 253, 505, 1009, 2017, 4033, 8129}


def to_local(origin: dict, p: dict) -> tuple[float, float]:
    if "lat" not in p:
        return p["x"], p["z"]
    rad = math.pi / 180
    x = (p["lon"] - origin["lon"]) * rad * math.cos(origin["lat"] * rad) * EARTH_R
    north = (p["lat"] - origin["lat"]) * rad * EARTH_R
    return x, -north


def site(sid: str) -> dict:
    return next(s for s in SITES["sites"] if s["id"] == sid)


class SiteData(unittest.TestCase):
    def test_ids_unique_and_levels_named(self):
        ids = [s["id"] for s in SITES["sites"]]
        self.assertEqual(len(ids), len(set(ids)))
        for s in SITES["sites"]:
            self.assertTrue(s["level"].startswith("L_"), s["id"])
            self.assertEqual(len({p["id"] for p in s["pads"]}), len(s["pads"]), s["id"])

    def test_real_positions_cite_a_source(self):
        for s in SITES["sites"]:
            for p in [s["origin"]] + [p["position"] for p in s["pads"]]:
                if p is None:
                    self.assertTrue(s["fictional"], s["id"])
                elif "lat" in p:
                    self.assertTrue(p["source"].startswith("https://"), s["id"])
                else:
                    self.assertTrue(p.get("note"), s["id"])

    def test_only_starbase_pad_b_catches_ships(self):
        catchers = [(s["id"], p["id"]) for s in SITES["sites"] for p in s["pads"] if p.get("shipCatchSource")]
        self.assertEqual(catchers, [("starbase", "B")])

    def test_illinois_fictional(self):
        il = site("illinois")
        self.assertTrue(il["fictional"])
        self.assertFalse(il["hypothetical"])

    def test_lc39b_labelled_hypothetical_nasa_sls_pad(self):
        b = site("lc39b")
        self.assertFalse(b["fictional"])
        self.assertTrue(b["hypothetical"])
        self.assertIn("HYPOTHETICAL", b["name"])
        self.assertIn("SLS", b["fictionalNote"])
        self.assertIn("No public source", b["fictionalNote"])
        self.assertEqual(len(b["pads"]), 1)
        self.assertIsNone(b["pads"][0]["tower"])
        self.assertEqual(b["pads"][0]["shipCatchSource"], "")
        self.assertIn("wikipedia.org/wiki/Kennedy_Space_Center_Launch_Complex_39B", b["origin"]["source"])

    def test_every_other_site_not_hypothetical(self):
        self.assertEqual([s["id"] for s in SITES["sites"] if s["hypothetical"]], ["lc39b"])

    def test_starbase_tower_spacing(self):
        sb = site("starbase")
        a, b = (to_local(sb["origin"], p["tower"]["position"]) for p in sb["pads"])
        self.assertAlmostEqual(math.dist(a, b), 360, delta=25)

    def test_cpp_autopilot_matrix_covers_sites_json(self):
        cases = {m.group(1): (float(m.group(2)), float(m.group(3)), m.group(4) == "true", m.group(5) == "true")
                 for m in re.finditer(r'\{ "([a-z0-9]+/[A-Za-z0-9]+)", ([-\d.]+), ([-\d.]+), (true|false), (true|false) \}', CPP_TEST)}
        for s in SITES["sites"]:
            for p in s["pads"]:
                x, z = to_local(s["origin"], p["position"])
                key = f"{s['id']}/{p['id']}"
                if s["id"] in ("illinois", "louisiana"):
                    continue  # ten schematic pads each; the matrices sample one (see test_louisiana_pad_in_mission_matrix)
                self.assertIn(key, cases, f"{key} missing from test_flightcore.cpp")
                cx, cz, tower, catch = cases[key]
                self.assertAlmostEqual(cx, x, delta=1.0, msg=key)
                self.assertAlmostEqual(cz, z, delta=1.0, msg=key)
                self.assertEqual(tower, p["tower"] is not None, key)
                self.assertEqual(catch, bool(p.get("shipCatchSource")), key)
        self.assertIn("illinois/P3A", cases)


class Terrain(unittest.TestCase):
    def test_tiles_cover_every_site_and_destination(self):
        tiles = {t["id"]: t for t in TERRAIN["tiles"]}
        for s in SITES["sites"]:
            if not s["fictional"]:
                self.assertIn(s["terrainId"], tiles, s["id"])
        for d in SITES["destinations"]:
            if d.get("terrainId"):
                self.assertIn(d["terrainId"], tiles)

    def test_sizes_valid_for_ue_landscape(self):
        for t in TERRAIN["tiles"]:
            self.assertIn(t["size_px"], UE_SIZES, t["id"])

    def test_earth_tiles_1m_and_cited(self):
        for t in TERRAIN["tiles"]:
            if t["kind"] == "earth":
                self.assertEqual(t["resolution_m"], 1.0, t["id"])
                self.assertIn("https://", t["ref"]["note"], t["id"])

    def test_lc39b_tile(self):
        t = next(t for t in TERRAIN["tiles"] if t["id"] == "lc39b")
        self.assertEqual(t["size_px"], 4033)
        self.assertEqual((t["ref"]["lat"], t["ref"]["lon"]), (site("lc39b")["origin"]["lat"], site("lc39b")["origin"]["lon"]))

    def test_heightmap_encoding_round_trip(self):
        try:
            import numpy as np
            import build_terrain as bt
        except ImportError as exc:  # numpy/pillow not installed
            self.skipTest(str(exc))
        elev = np.linspace(-3.0, 25.0, 127 * 127).reshape(127, 127)
        u16, meta = bt.to_heightmap(elev, ref_elev_m=2.0, pixel_m=1.0)
        self.assertEqual(u16.dtype, np.uint16)
        back = bt.decode_height(u16, meta)
        self.assertLess(float(np.abs(back - (elev - 2.0)).max()), 0.01)  # decode is relative to the ref point
        self.assertEqual(bt.check_ue_size(2017), 2017)
        with self.assertRaises(ValueError):
            bt.check_ue_size(2000)

    def test_committed_landscape_json_sane(self):
        for f in sorted((REPO / "unreal/StarshipLanding/Content/Data/Terrain").glob("*.json")):
            m = json.loads(f.read_text(encoding="utf-8"))
            self.assertIn(m["size_px"], UE_SIZES, f.name)
            self.assertLessEqual(m["elev_min_m"], m["ref_elev_m"], f.name)
            self.assertLessEqual(m["ref_elev_m"], m["elev_max_m"], f.name)
            self.assertGreater(m["ue_import"]["scale_z_percent"], 0, f.name)

    def test_starbase_dual_4033_tile_extension_and_pad_refined_mesh(self):
        import terrain_mesh as tm
        sb = site("starbase")
        self.assertEqual(sb.get("productionTerrainId"), "starbase_production")
        self.assertEqual(sb.get("terrainTileStrategy"), "dual_4033px_epsg32614")
        tiles = {t["id"]: t for t in TERRAIN["tiles"]}
        self.assertIn("starbase_production", tiles)
        self.assertEqual(tiles["starbase_production"]["size_px"], 4033)
        prod_json = REPO / "unreal/StarshipLanding/Content/Data/Terrain/starbase_production.json"
        self.assertTrue(prod_json.exists())
        pm = json.loads(prod_json.read_text(encoding="utf-8"))
        self.assertEqual(pm["crs"], "EPSG:32614")
        # Verify mesh sampling raised from 257x257 near pads and Mac Scalability High VRAM safe
        self.assertGreater(tm.DEFAULT_GRID_N, 257)
        ax = tm.build_sample_axis(4033, tm.DEFAULT_GRID_N, 2199.0, pad_refine=True)
        self.assertEqual(len(ax), tm.DEFAULT_GRID_N)
        self.assertEqual(ax[0], 0)
        self.assertEqual(ax[-1], 4032)
        self.assertTrue(all(ax[i] < ax[i + 1] for i in range(len(ax) - 1)))
        near_pad_max = max(ax[i + 1] - ax[i] for i in range(len(ax) - 1) if abs(ax[i] - 2199) <= 400)
        self.assertLessEqual(near_pad_max, 6)
        mem = tm.estimate_mesh_memory_mb(tm.DEFAULT_GRID_N, num_tiles=2)
        self.assertLess(mem["total_vram_mb"], 256.0)
        # Verify alignment report & OSM ODbL credit exist
        self.assertTrue((REPO / "docs/env-checks/starbase-terrain-alignment.md").exists())
        self.assertTrue((REPO / "docs/env-checks/starbase-terrain-alignment.csv").exists())
        readme = (REPO / "README.md").read_text(encoding="utf-8").lower()
        self.assertIn("openstreetmap", readme)
        self.assertIn("odbl", readme)


class Media(unittest.TestCase):
    def test_sources_pass_static_checks(self):
        for it in MEDIA["items"]:
            self.assertEqual(fetch_media.check_item(it, MEDIA["allowed_licenses"]), [], it["id"])

    def test_videos_link_only_and_spacex_flagged(self):
        for it in MEDIA["items"]:
            if it["kind"] == "video":
                self.assertEqual(it["fetch"], "link_only", it["id"])
                self.assertIsNone(it["download_url"], it["id"])
            if "SpaceX" in it["credit"] and it["kind"] in ("image", "video"):
                self.assertTrue(it["noncommercial"], it["id"])

    def test_licence_families(self):
        f = fetch_media.license_family
        self.assertEqual(f("CC BY-NC 2.0"), "CC BY-NC")
        self.assertEqual(f("CC BY 4.0 (Sketchfab 'CC Attribution')"), "CC BY")
        self.assertEqual(f("CC Attribution"), "CC BY")
        self.assertEqual(f("CC BY-NC 2.0"), f(fetch_media.FLICKR_LICENSES["2"]))
        self.assertIsNone(f("All Rights Reserved"))
        self.assertIsNone(f("CC BY-NC-ND 2.0"))
        self.assertEqual(f("CC0 (public domain)"), "CC0")
        self.assertTrue(fetch_media.is_noncommercial("CC BY-NC-SA 2.0"))
        self.assertFalse(fetch_media.is_noncommercial("Public domain"))

    def test_rejects_downloading_a_video(self):
        bad = dict(id="x", kind="video", title="t", page_url="https://example.org", license="CC BY 4.0", credit="c",
                   fetch="download", download_url="https://example.org/v.mp4", noncommercial=False)
        self.assertTrue(any("link-only" in p for p in fetch_media.check_item(bad, MEDIA["allowed_licenses"])))

    def test_committed_manifest_in_sync(self):
        fresh = fetch_media.build_manifest(MEDIA)
        self.assertEqual([e["id"] for e in MANIFEST["items"]], [e["id"] for e in fresh["items"]])
        for a, b in zip(MANIFEST["items"], fresh["items"]):
            for k in ("license", "credit", "noncommercial", "page_url"):
                self.assertEqual(a[k], b[k], (a["id"], k))

    def test_has_cc_by_models(self):
        models = [it for it in MEDIA["items"] if it["kind"] == "model"]
        sketchfab = [m for m in models if m["fetch"] == "sketchfab"]
        self.assertGreaterEqual(len(sketchfab), 2)
        for m in sketchfab:
            self.assertEqual(fetch_media.license_family(m["license"]), "CC BY")
            self.assertRegex(m["sketchfab_uid"], r"^[0-9a-f]{32}$")

    def test_github_models_pinned_and_open(self):
        """Models fetched from GitHub (NASA 3D Resources, MIT Starlink V3) are pinned to a commit and openly licensed."""
        gh = [m for m in MEDIA["items"] if m["kind"] == "model" and m["fetch"] == "download"]
        self.assertGreaterEqual(len(gh), 4)
        for m in gh:
            self.assertRegex(m["download_url"], r"^https://raw\.githubusercontent\.com/[^/]+/[^/]+/[0-9a-f]{40}/", m["id"])
            self.assertIn(fetch_media.license_family(m["license"]), MEDIA["allowed_licenses"], m["id"])
            self.assertFalse(m["noncommercial"], m["id"])
        self.assertEqual(fetch_media.license_family("MIT"), "MIT")
        self.assertIsNone(fetch_media.license_family("permitted for personal use only"))
        ids = {m["id"] for m in gh}
        self.assertIn("github-starlink-v3-wjacobs20301", ids)
        self.assertIn("nasa3d-james-webb-space-telescope-a", ids)




class Kit(unittest.TestCase):
    def test_kit_dims_provenance_and_variants(self):
        dims_path = REPO / "unreal/StarshipLanding/Content/Data/Kit/kit_dims.json"
        dims = json.loads(dims_path.read_text(encoding="utf-8"))
        valid_prov = ("photo-measured", "game assumption")

        def check_entry(path: str, entry: dict):
            self.assertIn("value", entry, path)
            self.assertIn("unit", entry, path)
            self.assertIn("provenance", entry, path)
            self.assertIn("verified", entry, path)
            prov = entry["provenance"]
            is_url = prov.startswith("source: https://")
            self.assertTrue(is_url or prov in valid_prov, f"{path}: bad provenance {prov!r}")
            if not is_url:
                self.assertTrue(entry.get("method", "").strip(), f"{path}: method required for {prov}")

        for sec in ("axis_probe", "shared", "tank_farm", "deluge", "pad1_olm", "pad1_structures", "pad2_olm", "pad2_structures", "production_site"):
            for k, v in dims[sec].items():
                check_entry(f"{sec}.{k}", v)

        t1 = dims["variants"]["starbase_t1_upgrade"]
        t2 = dims["variants"]["starbase_t2_asbuilt"]
        for name, var in (("starbase_t1_upgrade", t1), ("starbase_t2_asbuilt", t2)):
            for k in ("tower_height_m", "pad_offset_m", "chopstick_length_m"):
                check_entry(f"variants.{name}.{k}", var[k])

        self.assertEqual(t1["tower_height_m"]["value"], 143.0)
        self.assertEqual(t2["tower_height_m"]["value"], 144.5)
        self.assertTrue(t1["statusDate"])
        self.assertFalse(t1["chopstick_length_m"]["verified"])
        self.assertFalse(t1["ship_catch_capable"])
        self.assertTrue(t2["ship_catch_capable"])


    def test_starbase_pad_variants_in_sites_json(self):
        sb = site("starbase")
        pads = {p["id"]: p for p in sb["pads"]}
        self.assertEqual(pads["A"].get("towerVariant"), "starbase_t1_upgrade")
        self.assertEqual(pads["A"].get("mountVariant"), "starbase_olm1_upgrade")
        self.assertIn("Dec 2026", pads["A"].get("status", ""))
        self.assertEqual(pads["B"].get("towerVariant"), "starbase_t2_asbuilt")
        self.assertEqual(pads["B"].get("mountVariant"), "starbase_olm2_asbuilt")


    def test_tower_kit_parts_and_dimension_tolerances(self):
        import tempfile
        sys.path.insert(0, str(REPO / "tools" / "kit"))
        sys.path.insert(0, str(REPO / "tools" / "verify"))
        import build_kit  # noqa: E402
        import check_dims  # noqa: E402

        with tempfile.TemporaryDirectory() as d:
            rep = build_kit.build_all(out_dir=Path(d))
            for part in ("SM_TrussSection", "SM_TowerCrown", "SM_CarriageRails", "SM_ElevatorShaft",
                         "SM_ElevatorCar", "SM_Carriage", "SM_Chopstick_T1_L", "SM_Chopstick_T1_R",
                         "SM_Chopstick_T2_L", "SM_Chopstick_T2_R", "SM_ShipQD_T1", "SM_ShipQD_T2", "SM_OLM_PadA", "SM_OLM_PadB"):
                self.assertIn(part, rep["parts"], part)
                self.assertGreater(rep["parts"][part]["triangles"], 0, part)
            # Pad B chopsticks must be shorter than Pad A placeholder (Wikipedia)
            # Pad 1 chopsticks were shortened in Nov 2025 to match Pad 2's shorter design (NASASpaceFlight Jan 2026)
            self.assertAlmostEqual(
                rep["parts"]["SM_Chopstick_T2_L"]["bounds_max_m"][0],
                rep["parts"]["SM_Chopstick_T1_L"]["bounds_max_m"][0],
                places=2,
            )
            self.assertLessEqual(rep["scene_instanced_triangles"], 1_500_000)
            rows = check_dims.run_checks(report_path=Path(d) / "kit_report.json", write_csv=False)
            for r in rows:
                self.assertTrue(r["pass"], f"failed dim check: {r}")


    def test_silhouette_overlay_iou(self):
        import numpy as np
        sys.path.insert(0, str(REPO / "tools" / "verify"))
        import overlay  # noqa: E402

        m = np.zeros((128, 128), dtype=bool)
        m[10:118, 44:84] = True
        m[30:90, 56:72] = False  # interior lattice hole; fill_holes should fill it
        iou_same, _ = overlay.compute_silhouette_iou(m, m)
        self.assertAlmostEqual(iou_same, 1.0, places=3)

        m_wide = np.zeros((128, 128), dtype=bool)
        m_wide[10:118, 10:118] = True
        iou_diff, _ = overlay.compute_silhouette_iou(m, m_wide)
        self.assertLess(iou_diff, 0.5)

    def test_glb_build_valid_and_deterministic(self):
        import tempfile
        sys.path.insert(0, str(REPO / "tools" / "kit"))
        import build_kit  # noqa: E402
        import glb  # noqa: E402

        with tempfile.TemporaryDirectory() as d1, tempfile.TemporaryDirectory() as d2:
            r1 = build_kit.build_all(out_dir=Path(d1))
            r2 = build_kit.build_all(out_dir=Path(d2))
            self.assertEqual(r1, r2)
            p = r1["parts"]["SM_AxisProbe"]
            self.assertEqual(p["bounds_min_m"], [0.0, 0.0, 0.0])
            self.assertEqual(p["bounds_max_m"], [10.0, 6.0, 14.0])
            raw = (Path(d1) / "SM_AxisProbe.glb").read_bytes()
            parsed = glb.validate_glb(raw)
            self.assertEqual(parsed["asset"]["version"], "2.0")
            self.assertEqual(parsed["nodes"][0]["name"], "SM_AxisProbe")



    def test_tank_farm_kit_parts_provenance_and_materials(self):
        import tempfile
        sys.path.insert(0, str(REPO / "tools" / "kit"))
        import build_kit  # noqa: E402
        import glb  # noqa: E402

        dims_path = REPO / "unreal/StarshipLanding/Content/Data/Kit/kit_dims.json"
        dims = json.loads(dims_path.read_text(encoding="utf-8"))
        layout = dims["tank_farm_layout"]
        self.assertTrue(layout["anchor_source"].startswith("https://www.openstreetmap.org/way/"))
        self.assertGreaterEqual(len(layout["tanks"]), 26)
        commodities = {t["commodity"] for t in layout["tanks"]}
        self.assertIn("lox", commodities)
        self.assertIn("ch4", commodities)
        self.assertIn("ln2", commodities)
        self.assertIn("vertical_vent", commodities)
        for t in layout["tanks"]:
            self.assertTrue(t["osm_way"].startswith("https://www.openstreetmap.org/way/"), t)

        with tempfile.TemporaryDirectory() as d:
            rep = build_kit.build_all(out_dir=Path(d))
            for part in ("SM_TankFarm_LOX", "SM_TankFarm_CH4", "SM_TankFarm_Vertical", "SM_TankFarm_Starbase"):
                self.assertIn(part, rep["parts"], part)
                self.assertGreater(rep["parts"][part]["triangles"], 0, part)
            # Verify LOX and CH4 tanks use distinct cladding materials
            lox_gltf = glb.validate_glb((Path(d) / "SM_TankFarm_LOX.glb").read_bytes())
            ch4_gltf = glb.validate_glb((Path(d) / "SM_TankFarm_CH4.glb").read_bytes())
            sb_gltf = glb.validate_glb((Path(d) / "SM_TankFarm_Starbase.glb").read_bytes())
            lox_mats = {m["name"] for m in lox_gltf["materials"]}
            ch4_mats = {m["name"] for m in ch4_gltf["materials"]}
            sb_mats = {m["name"] for m in sb_gltf["materials"]}
            self.assertIn("MI_KitCryo_LOX", lox_mats)
            self.assertNotIn("MI_KitCryo_CH4", lox_mats)
            self.assertIn("MI_KitCryo_CH4", ch4_mats)
            self.assertNotIn("MI_KitCryo_LOX", ch4_mats)
            self.assertTrue({"MI_KitCryo_LOX", "MI_KitCryo_CH4", "MI_KitConcrete", "MI_KitSteel_Dark"}.issubset(sb_mats))




    def test_deluge_deflector_and_farm_kit_parts(self):
        import tempfile
        sys.path.insert(0, str(REPO / "tools" / "kit"))
        import build_kit  # noqa: E402
        import glb  # noqa: E402

        dims_path = REPO / "unreal/StarshipLanding/Content/Data/Kit/kit_dims.json"
        dims = json.loads(dims_path.read_text(encoding="utf-8"))
        self.assertIn("not visible in references", dims["variants"]["starbase_t1_upgrade"].get("deluge_status", ""))
        self.assertIn("split water-cooled", dims["variants"]["starbase_t2_asbuilt"].get("deluge_status", ""))

        layout = dims["deluge_farm_layout"]
        self.assertTrue(layout["anchor_source"].startswith("https://www.openstreetmap.org/way/"))
        self.assertEqual(len(layout["tanks"]), int(dims["deluge"]["deluge_water_tank_count"]["value"]))
        for t in layout["tanks"]:
            self.assertTrue(t["osm_way"].startswith("https://www.openstreetmap.org/way/"), t)

        with tempfile.TemporaryDirectory() as d:
            rep = build_kit.build_all(out_dir=Path(d))
            for part in ("SM_DelugeDeflector_PadB", "SM_DelugeFarm_Starbase", "SM_OLM_PadA", "SM_OLM_PadB"):
                self.assertIn(part, rep["parts"], part)
                self.assertGreater(rep["parts"][part]["triangles"], 0, part)
                parsed = glb.validate_glb((Path(d) / f"{part}.glb").read_bytes())
                self.assertEqual(parsed["asset"]["version"], "2.0")
            def_mats = {m["name"] for m in glb.validate_glb((Path(d) / "SM_DelugeDeflector_PadB.glb").read_bytes())["materials"]}
            farm_mats = {m["name"] for m in glb.validate_glb((Path(d) / "SM_DelugeFarm_Starbase.glb").read_bytes())["materials"]}
            self.assertIn("MI_KitDeluge_Steel", def_mats)
            self.assertIn("MI_KitDeluge_WaterTank", def_mats)
            self.assertIn("MI_KitDeluge_WaterTank", farm_mats)
            self.assertLessEqual(rep["scene_instanced_triangles"], 1_500_000)


    def test_pad1_launch_mount_and_structures(self):
        import tempfile
        sys.path.insert(0, str(REPO / "tools" / "kit"))
        import build_kit  # noqa: E402
        import glb  # noqa: E402

        dims_path = REPO / "unreal/StarshipLanding/Content/Data/Kit/kit_dims.json"
        dims = json.loads(dims_path.read_text(encoding="utf-8"))
        self.assertIn("not visible in references", dims["pad1_structures_notes"]["not_visible_in_references"])

        p1 = dims["pad1_olm"]
        sh = dims["shared"]
        t1 = dims["variants"]["starbase_t1_upgrade"]
        # Launch-sequence geometric clearance checks (Steps 2, 3, 4 on Pad 1):
        self.assertGreaterEqual(6.4 + t1["chopstick_length_m"]["value"], t1["pad_offset_m"]["value"])
        self.assertGreater(2.0 * p1["deck_inner_radius_m"]["value"], sh["vehicle_diameter_m"]["value"])
        booster_pin_z = p1["deck_top_height_m"]["value"] + 66.0
        self.assertGreaterEqual(booster_pin_z, sh["carriage_rail_min_z_m"]["value"])
        self.assertLessEqual(booster_pin_z, sh["carriage_rail_max_z_m"]["value"])
        ship_stack_z = p1["deck_top_height_m"]["value"] + p1["booster_height_m"]["value"] + 38.0
        self.assertLessEqual(ship_stack_z, sh["carriage_rail_max_z_m"]["value"])

        with tempfile.TemporaryDirectory() as d:
            rep = build_kit.build_all(out_dir=Path(d))
            for part in ("SM_OLM_PadA", "SM_Pad1_Structures"):
                self.assertIn(part, rep["parts"], part)
                self.assertGreater(rep["parts"][part]["triangles"], 0, part)
                parsed = glb.validate_glb((Path(d) / f"{part}.glb").read_bytes())
                self.assertEqual(parsed["asset"]["version"], "2.0")
            olm1_mats = {m["name"] for m in glb.validate_glb((Path(d) / "SM_OLM_PadA.glb").read_bytes())["materials"]}
            p1s_mats = {m["name"] for m in glb.validate_glb((Path(d) / "SM_Pad1_Structures.glb").read_bytes())["materials"]}
            for req in ("MI_KitConcrete", "MI_KitSteel_Dark", "MI_KitSteel_Painted", "MI_KitHeatStain", "MI_KitDeluge_Steel", "MI_KitCryo_LOX", "MI_KitCryo_CH4"):
                self.assertIn(req, olm1_mats)
            for req in ("MI_KitConcrete", "MI_KitSteel_Dark", "MI_KitSteel_Painted", "MI_KitEmissive_White"):
                self.assertIn(req, p1s_mats)
            self.assertLessEqual(rep["scene_instanced_triangles"], 1_500_000)


    def test_pad2_launch_mount_and_structures(self):
        import tempfile
        sys.path.insert(0, str(REPO / "tools" / "kit"))
        import build_kit  # noqa: E402
        import glb  # noqa: E402

        dims_path = REPO / "unreal/StarshipLanding/Content/Data/Kit/kit_dims.json"
        dims = json.loads(dims_path.read_text(encoding="utf-8"))
        self.assertIn("not visible in references", dims["pad2_structures_notes"]["not_visible_in_references"])

        p2 = dims["pad2_olm"]
        sh = dims["shared"]
        t2 = dims["variants"]["starbase_t2_asbuilt"]
        # Launch-sequence geometric clearance checks (Steps 2, 3, 4, 7 on Pad 2):
        self.assertAlmostEqual(6.4 + t2["chopstick_length_m"]["value"], t2["pad_offset_m"]["value"], delta=0.5)
        self.assertGreater(2.0 * p2["deck_inner_radius_m"]["value"], sh["vehicle_diameter_m"]["value"])
        booster_pin_z = p2["deck_top_height_m"]["value"] + 66.0
        self.assertGreaterEqual(booster_pin_z, sh["carriage_rail_min_z_m"]["value"])
        self.assertLessEqual(booster_pin_z, sh["carriage_rail_max_z_m"]["value"])
        ship_stack_z = p2["deck_top_height_m"]["value"] + 71.0 + 38.0
        self.assertLessEqual(ship_stack_z, sh["carriage_rail_max_z_m"]["value"])
        self.assertTrue(t2["ship_catch_capable"])
        catch_z = sh["chopstick_catch_altitude_m"]["value"]
        self.assertGreaterEqual(catch_z, sh["carriage_rail_min_z_m"]["value"])
        self.assertLessEqual(catch_z, sh["carriage_rail_max_z_m"]["value"])

        with tempfile.TemporaryDirectory() as d:
            rep = build_kit.build_all(out_dir=Path(d))
            for part in ("SM_OLM_PadB", "SM_Pad2_Structures"):
                self.assertIn(part, rep["parts"], part)
                self.assertGreater(rep["parts"][part]["triangles"], 0, part)
                parsed = glb.validate_glb((Path(d) / f"{part}.glb").read_bytes())
                self.assertEqual(parsed["asset"]["version"], "2.0")
            olm2_mats = {m["name"] for m in glb.validate_glb((Path(d) / "SM_OLM_PadB.glb").read_bytes())["materials"]}
            p2s_mats = {m["name"] for m in glb.validate_glb((Path(d) / "SM_Pad2_Structures.glb").read_bytes())["materials"]}
            for req in ("MI_KitConcrete", "MI_KitSteel_Dark", "MI_KitSteel_Painted", "MI_KitHeatStain", "MI_KitDeluge_Steel", "MI_KitDeluge_WaterTank", "MI_KitCryo_LOX", "MI_KitCryo_CH4"):
                self.assertIn(req, olm2_mats)
            for req in ("MI_KitConcrete", "MI_KitSteel_Dark", "MI_KitSteel_Painted", "MI_KitHeatStain", "MI_KitDeluge_Steel", "MI_KitDeluge_WaterTank", "MI_KitCryo_LOX", "MI_KitCryo_CH4", "MI_KitEmissive_White"):
                self.assertIn(req, p2s_mats)
            self.assertLessEqual(rep["scene_instanced_triangles"], 1_500_000)


    def test_production_site_and_gigabay(self):
        import tempfile
        sys.path.insert(0, str(REPO / "tools" / "kit"))
        import build_kit  # noqa: E402
        import glb  # noqa: E402

        sb = site("starbase")
        self.assertIn("productionSite", sb)
        self.assertTrue(sb["productionSite"]["source"].startswith("https://www.openstreetmap.org/way/1413320503"))

        dims_path = REPO / "unreal/StarshipLanding/Content/Data/Kit/kit_dims.json"
        dims = json.loads(dims_path.read_text(encoding="utf-8"))
        ps = dims["production_site"]
        layout = dims["production_site_layout"]
        sh = dims["shared"]

        # Dated construction status & demolished bays check (#19, #20, #41)
        self.assertRegex(layout["status_checked_date"], r"^\d{4}-\d{2}-\d{2}$")
        self.assertIn("Under construction", layout["gigabay_status"])
        demolished_text = " ".join(layout["demolished_not_modelled"])
        self.assertIn("High Bay", demolished_text)
        self.assertIn("Mid Bay", demolished_text)
        self.assertIn("not visible in public exterior references", dims["production_site_notes"]["not_visible_in_references"])

        # OSM references for all required buildings & rollout road
        bldgs = layout["buildings"]
        self.assertIn("1413320503", bldgs["gigabay"]["osm_url"])
        self.assertIn("984432804", bldgs["megabay1"]["osm_url"])
        self.assertIn("1174313744", bldgs["megabay2"]["osm_url"])
        self.assertIn("20322867", bldgs["starfactory"]["osm_url"])
        self.assertIn("17099726", bldgs["sanchez_site"]["osm_url"])
        self.assertIn("140641138", layout["rollout_anchors"]["highway4_source"])

        # Rollout door clearances for 9 m vehicle & 71 m Super Heavy booster (sequence step 1)
        veh_d = float(sh["vehicle_diameter_m"]["value"])
        booster_h = float(ps["staged_booster_height_m"]["value"])
        self.assertGreater(float(ps["gigabay_door_width_m"]["value"]), veh_d + 4.0)
        self.assertGreater(float(ps["gigabay_door_height_m"]["value"]), booster_h + 5.0)
        self.assertGreater(float(ps["megabay_door_width_m"]["value"]), veh_d + 3.0)
        self.assertGreater(float(ps["megabay_door_height_m"]["value"]), booster_h + 3.0)

        with tempfile.TemporaryDirectory() as d:
            rep = build_kit.build_all(out_dir=Path(d))
            for part in ("SM_Gigabay", "SM_MegaBay", "SM_Starfactory", "SM_ProductionSite_Starbase"):
                self.assertIn(part, rep["parts"], part)
                self.assertGreater(rep["parts"][part]["triangles"], 0, part)
                parsed = glb.validate_glb((Path(d) / f"{part}.glb").read_bytes())
                self.assertEqual(parsed["asset"]["version"], "2.0")
            ps_mats = {m["name"] for m in glb.validate_glb((Path(d) / "SM_ProductionSite_Starbase.glb").read_bytes())["materials"]}
            for req in ("MI_KitConcrete", "MI_KitSteel_Dark", "MI_KitSteel_Painted", "MI_KitHeatStain", "MI_KitCryo_LOX", "MI_KitDeluge_Steel", "MI_KitEmissive_Red", "MI_KitEmissive_White"):
                self.assertIn(req, ps_mats)
            self.assertLessEqual(rep["scene_instanced_triangles"], 1_500_000)


    def test_starbase_rollout_transport_kit(self):
        """Issue #42: OSM TX 4 rollout corridor, Booster/Ship SPMT + stands, speed/timing provenance, and lift-zone handoff."""
        import math, tempfile
        sys.path.insert(0, str(REPO / "tools" / "kit"))
        import build_kit, glb

        dims = json.loads((REPO / "unreal" / "StarshipLanding" / "Content" / "Data" / "Kit" / "kit_dims.json").read_text())
        self.assertIn("rollout_transport", dims)
        self.assertIn("rollout_corridor_layout", dims)
        rt = dims["rollout_transport"]
        lay = dims["rollout_corridor_layout"]
        sh = dims["shared"]

        # Every rollout_transport entry must carry value, unit, provenance, and source/method
        for k, entry in rt.items():
            self.assertIn("value", entry, k)
            self.assertIn("unit", entry, k)
            self.assertIn("provenance", entry, k)
            self.assertTrue("source" in entry or "method" in entry, k)

        # Speed & timing provenance explicitly distinguished between observed real-world and game_assumption
        self.assertEqual(rt["real_rollout_speed_mps"]["provenance"], "observed")
        self.assertEqual(rt["cinematic_time_compression_factor"]["provenance"], "game_assumption")
        self.assertEqual(rt["cinematic_rollout_duration_s"]["provenance"], "game_assumption")

        # Required OSM ways for Remedios Ave, TX 4, and Launch Site turn-ins
        osm = lay["osm_sources"]
        for key, wid in (
            ("remedios_ave", "1240886760"),
            ("tx4_west", "140641138"),
            ("tx4_east", "697324661"),
            ("launch_site_entry", "1286526317"),
            ("pad_b_approach", "904006526"),
            ("pad_a_approach", "853374480"),
        ):
            self.assertIn(wid, osm[key], key)

        # Delivery lift zones must sit within the 29.0 m chopstick arm reach
        arm_reach = float(dims["variants"]["starbase_t2_asbuilt"]["chopstick_length_m"]["value"])
        self.assertLess(float(rt["pad_b_lift_zone_tower_dist_m"]["value"]), arm_reach)
        self.assertLess(float(rt["pad_a_lift_zone_tower_dist_m"]["value"]), arm_reach)

        # Route starts match Production Site staging anchors
        ps_anchor = dims["production_site_layout"]["anchor_local_m"]
        ps_ra = dims["production_site_layout"]["rollout_anchors"]
        self.assertAlmostEqual(lay["booster_start_m"][0], ps_anchor[0] + ps_ra["booster_stage_rel_m"][0], places=1)
        self.assertAlmostEqual(lay["ship_start_m"][0], ps_anchor[0] + ps_ra["ship_stage_rel_m"][0], places=1)

        # Build and validate the 3 new rollout kit GLBs
        with tempfile.TemporaryDirectory() as d:
            rep = build_kit.build_all(out_dir=Path(d))
            for part in ("SM_SPMT_Booster", "SM_SPMT_Ship", "SM_RolloutCorridor_Starbase"):
                self.assertIn(part, rep["parts"], part)
                self.assertGreater(rep["parts"][part]["triangles"], 0, part)
                parsed = glb.validate_glb((Path(d) / f"{part}.glb").read_bytes())
                self.assertEqual(parsed["asset"]["version"], "2.0")
            # Check exact cradle heights (SPMT + BTS = 5.7 m, SPMT + STS = 5.3 m)
            b_bounds = rep["parts"]["SM_SPMT_Booster"]
            s_bounds = rep["parts"]["SM_SPMT_Ship"]
            self.assertAlmostEqual(b_bounds["bounds_max_m"][2] - b_bounds["bounds_min_m"][2], 5.7, places=2)
            self.assertAlmostEqual(s_bounds["bounds_max_m"][2] - s_bounds["bounds_min_m"][2], 5.3, places=2)
            self.assertLessEqual(rep["scene_instanced_triangles"], 1_500_000)


    def test_aerial_launch_to_landing_sequence(self):
        """Issue #43: continuous 7-step aerial launch-to-landing sequence, provenance, and zero-cut spline."""
        seq_path = REPO / "unreal/StarshipLanding/Content/Data/AerialSequence_Starbase.json"
        self.assertTrue(seq_path.exists(), "AerialSequence_Starbase.json missing")
        seq = json.loads(seq_path.read_text(encoding="utf-8"))
        dims = json.loads((REPO / "unreal/StarshipLanding/Content/Data/Kit/kit_dims.json").read_text(encoding="utf-8"))

        self.assertIn("aerial_sequence", dims)
        self.assertEqual(seq["continuous_camera_cuts"], 0)
        self.assertEqual(seq["target_pad"], "B")
        self.assertEqual(seq["target_tower_variant"], "starbase_t2_asbuilt")

        # All 7 steps present in exact required order with contiguous monotonic timestamps and provenance
        expected_ids = [
            "rollout_transport",
            "booster_lift",
            "booster_static_fire",
            "ship_stacking",
            "full_stack_launch",
            "booster_ocean_splashdown",
            "ship_plasma_reentry_and_catch",
        ]
        steps = seq["steps"]
        self.assertEqual([s["id"] for s in steps], expected_ids)
        self.assertEqual([s["index"] for s in steps], [1, 2, 3, 4, 5, 6, 7])
        self.assertAlmostEqual(steps[0]["start_s"], 0.0, places=3)
        self.assertAlmostEqual(steps[-1]["end_s"], float(seq["total_duration_s"]), places=3)
        for i in range(len(steps)):
            self.assertLess(steps[i]["start_s"], steps[i]["end_s"])
            self.assertIn(steps[i]["time_compression"]["provenance"], ("observed", "game_assumption"))
            if i > 0:
                self.assertAlmostEqual(steps[i]["start_s"], steps[i - 1]["end_s"], places=4)

        # Pad stages & deluge flags match steps 2-5 and 7
        self.assertEqual(steps[1]["pad_operation_stage"], "BoosterLift")
        self.assertEqual(steps[2]["pad_operation_stage"], "StaticFire")
        self.assertTrue(steps[2]["deluge_override"])
        self.assertEqual(steps[3]["pad_operation_stage"], "ShipStacking")
        self.assertEqual(steps[4]["pad_operation_stage"], "Launch")
        self.assertTrue(steps[4]["deluge_override"])
        self.assertEqual(steps[6]["pad_operation_stage"], "ShipCatch")

        # Step 6 splashdown is offshore east of Boca Chica shoreline; Step 7 plasma sheath grounded in #26 refs
        self.assertGreater(seq["anchors_m"]["booster_ocean_splashdown"][0], seq["anchors_m"]["gulf_shoreline_x_m"] + 200.0)
        vfx = seq["vfx_references"]
        self.assertEqual(vfx["raptor_launch_plume"]["raptor_count"], 33)
        self.assertEqual(vfx["raptor_launch_plume"]["provenance"], "observed")
        self.assertEqual(vfx["ship_reentry_plasma_sheath"]["provenance"], "observed")
        self.assertGreater(vfx["ship_reentry_plasma_sheath"]["envelope_length_m"], 50.0)
        self.assertEqual(vfx["booster_ocean_splashdown"]["provenance"], "observed")

        # Monotonic camera keyframes & zero-cut smooth spline continuity at 30 fps
        kfs = seq["camera_keyframes"]
        self.assertGreaterEqual(len(kfs), 15)
        for i in range(1, len(kfs)):
            self.assertGreater(kfs[i]["t_s"], kfs[i - 1]["t_s"])
        from tools.unreal.capture_aerial_sequence import SCALABILITY_HIGH_CVARS, sample_camera_path
        self.assertGreaterEqual(len(SCALABILITY_HIGH_CVARS), 8)
        self.assertTrue(all(c.endswith(" 3") for c in SCALABILITY_HIGH_CVARS))
        fps = int(seq["fps"])
        total_frames = int(round(float(seq["total_duration_s"]) * fps))
        prev = sample_camera_path(seq, 0.0)["pos_m"]
        for fr in range(1, total_frames + 1):
            cur = sample_camera_path(seq, fr / float(fps))["pos_m"]
            dist = math.sqrt(sum((cur[j] - prev[j]) ** 2 for j in range(3)))
            self.assertLess(dist, 35.0, f"Camera discontinuity at frame {fr}: {dist:.2f} m")
            prev = cur

        # Verify C++ AerialLaunchDirector & GameMode wiring exist
        director_h = (REPO / "unreal/StarshipLanding/Source/StarshipLanding/Public/AerialLaunchDirector.h").read_text(encoding="utf-8")
        director_cpp = (REPO / "unreal/StarshipLanding/Source/StarshipLanding/Private/AerialLaunchDirector.cpp").read_text(encoding="utf-8")
        gm_cpp = (REPO / "unreal/StarshipLanding/Source/StarshipLanding/Private/StarshipGameMode.cpp").read_text(encoding="utf-8")
        for sym in ("EAerialSequenceStep", "EPlasmaSheathState", "FPlasmaSheathParams", "FOceanSplashdownParams", "AAerialLaunchDirector"):
            self.assertIn(sym, director_h)
        self.assertIn("EPadOperationStage::ShipCatch", director_cpp)
        self.assertIn("SetDelugeOverride", director_cpp)
        self.assertIn("AerialLaunchDirector", gm_cpp)

class ProductionSiteIssue19(unittest.TestCase):
    """Issue #19: Starbase production site OSM footprints, heights, demolished bays, provenance."""

    @classmethod
    def setUpClass(cls):
        cls.dims = json.loads((REPO / "unreal/StarshipLanding/Content/Data/Kit/kit_dims.json").read_text(encoding="utf-8"))
        cls.x = cls.dims["production_site_osm19"]

    def test_required_osm_ids_present(self):
        b = self.x["buildings"]
        self.assertTrue(b["starfactory"]["osm_url"].endswith("/relation/20322867"))
        self.assertTrue(b["megabay1"]["osm_url"].endswith("/way/984432804"))
        self.assertTrue(b["megabay2"]["osm_url"].endswith("/way/1174313744"))
        self.assertTrue(self.x["sanchez_site"]["osm_url"].endswith("/relation/17099726"))
        self.assertGreaterEqual(len(self.x["sanchez_site"]["polygon_rel_m"]), 20)
        self.assertGreaterEqual(len(self.x["support_buildings"]), 4)
        self.assertIn("s20", self.x["rocket_garden_displays"])
        self.assertIn("b12", self.x["rocket_garden_displays"])

    def test_utm_and_game_frames_recorded(self):
        for grp in ("buildings", "support_buildings", "rocket_garden_displays"):
            for k, v in self.x[grp].items():
                self.assertEqual(len(v["polygon_rel_m"]), len(v["polygon_utm_local_m"]), k)
        off = self.x["game_to_utm_offset_m"]
        self.assertAlmostEqual(math.hypot(*off), 43.22, delta=0.1)

    def test_height_100_unit_audit(self):
        ps = self.dims["production_site"]
        for k in ("megabay1_height_m", "megabay2_height_m"):
            self.assertEqual(float(ps[k]["value"]), 100.0)
            self.assertIn("metres", ps[k]["method"])
            self.assertIn("Unit audit", ps[k]["method"])
            self.assertFalse(ps[k]["verified"])

    def test_every_production_dimension_has_provenance(self):
        for k, e in self.dims["production_site"].items():
            prov = e.get("provenance", "")
            self.assertTrue(prov.startswith("source: https://") or prov in ("photo-measured", "game assumption"), k)
            if not prov.startswith("source: https://"):
                self.assertTrue(e.get("method", "").strip(), k)

    def test_high_bay_and_mid_bay_not_modelled(self):
        import re as _re
        src = (REPO / "tools/kit/build_kit.py").read_text(encoding="utf-8").lower()
        ids = " ".join(_re.findall(r"(?:def|class)\s+(\w+)", src) + _re.findall(r'"(sm_\w+)"', src))
        for bad in ("highbay", "high_bay", "midbay", "mid_bay"):
            self.assertNotIn(bad, ids)
        demolished = " ".join(self.dims["production_site_layout"]["demolished_not_modelled"])
        self.assertIn("High Bay", demolished)
        self.assertIn("Mid Bay", demolished)
        names = json.dumps(self.x).lower()
        self.assertNotIn("high bay", names)
        self.assertNotIn("mid bay", names)

    def test_built_production_site_contains_sanchez_extent(self):
        import tempfile
        sys.path.insert(0, str(REPO / "tools" / "kit"))
        import build_kit  # noqa: E402
        with tempfile.TemporaryDirectory() as d:
            rep = build_kit.build_all(out_dir=Path(d), only="SM_ProductionSite_Starbase")
            b = rep["parts"]["SM_ProductionSite_Starbase"]
            ys = [p[1] for p in self.x["sanchez_site"]["polygon_rel_m"]]
            # Sanchez perimeter reaches south of the Gigabay; the assembled site must extend to it.
            self.assertGreaterEqual(b["bounds_max_m"][1], max(ys) - 1.0)
            xs = [p[0] for p in self.x["sanchez_site"]["polygon_rel_m"]]
            self.assertLessEqual(b["bounds_min_m"][0], min(xs) + 1.0)
            self.assertAlmostEqual(b["bounds_max_m"][2], 116.0, delta=0.5)

    def test_verification_report_committed(self):
        md = REPO / "docs/env-checks/issue19-production-site.md"
        self.assertTrue(md.exists())
        txt = md.read_text(encoding="utf-8")
        for c in ("C1", "C2", "C3", "C4", "C5", "C6", "C7"):
            self.assertIn(c, txt)
        self.assertIn("OpenStreetMap", txt)


class GigabayIssue20(unittest.TestCase):
    """Issue #20: Gigabay OSM footprint shell, dated status, doors, Starfactory join, no interior detail."""

    @classmethod
    def setUpClass(cls):
        cls.dims = json.loads((REPO / "unreal/StarshipLanding/Content/Data/Kit/kit_dims.json").read_text(encoding="utf-8"))

    def test_status_dated_and_sourced(self):
        layout = self.dims["production_site_layout"]
        g20 = self.dims["gigabay20"]
        self.assertEqual(layout["status_checked_date"], "2026-12-18")
        self.assertEqual(g20["status_checked_date"], "2026-12-18")
        self.assertEqual(layout["gigabay_status_label"]["checked_date"], "2026-12-18")
        self.assertIn("2026-12-18", layout["gigabay_status_label"]["label"])
        srcs = " ".join(s["source"] for s in g20["status_sources"])
        for key in ("openstreetmap.org/way/1413320503", "tdlr.texas.gov", "starshipdesk.com"):
            self.assertIn(key, srcs)

    def test_gigabay20_provenance(self):
        n = 0
        for k, e in self.dims["gigabay20"].items():
            if isinstance(e, dict) and "value" in e:
                n += 1
                prov = e.get("provenance", "")
                self.assertTrue(prov.startswith("source: https://") or prov in ("photo-measured", "game assumption"), k)
                if not prov.startswith("source: https://"):
                    self.assertTrue(e.get("method", "").strip(), k)
        self.assertGreaterEqual(n, 8)
        self.assertEqual(len(self.dims["gigabay20"]["doors"]), 4)
        self.assertEqual(int(self.dims["gigabay20"]["exterior_cranes_modelled"]["value"]), 0)
        self.assertEqual(int(self.dims["gigabay20"]["interior_detail_modelled"]["value"]), 0)

    def test_standalone_gigabay_matches_site_gigabay_footprint(self):
        import tempfile
        sys.path.insert(0, str(REPO / "tools" / "kit"))
        import build_kit  # noqa: E402
        G = [tuple(p) for p in self.dims["production_site_osm19"]["buildings"]["gigabay"]["polygon_rel_m"]]
        with tempfile.TemporaryDirectory() as d:
            rep = build_kit.build_all(out_dir=Path(d), only="SM_Gigabay")
            b = rep["parts"]["SM_Gigabay"]
            # game-frame OSM polygon extents (plus <= 1 m facade projections), not the old axis-aligned box
            self.assertLessEqual(b["bounds_min_m"][0], min(p[0] for p in G) + 0.01)
            self.assertGreaterEqual(b["bounds_min_m"][0], min(p[0] for p in G) - 1.0)
            self.assertGreaterEqual(b["bounds_max_m"][1], max(p[1] for p in G) - 0.01)
            self.assertLessEqual(b["bounds_max_m"][1], max(p[1] for p in G) + 1.0)
            self.assertAlmostEqual(b["bounds_max_m"][2], 116.0, delta=0.01)
            sys.path.insert(0, str(REPO / "tools" / "verify"))
            from check_production_site import load_glb  # noqa: E402
            _, mats = load_glb(Path(d) / "SM_Gigabay.glb")
            self.assertIn("MI_KitHeatStain", set(mats))
            self.assertIn("MI_KitCryo_LOX", set(mats))

    def test_verification_script_and_report(self):
        self.assertTrue((REPO / "tools/verify/check_gigabay.py").exists())
        md = REPO / "docs/env-checks/issue20-gigabay.md"
        self.assertTrue(md.exists())
        txt = md.read_text(encoding="utf-8")
        for c in ("C1", "C2", "C3", "C4", "C5", "C6"):
            self.assertIn(c, txt)
        self.assertIn("2026-12-18", txt)




class TestIssue21FloridaPads(unittest.TestCase):
    """Issue #21: Florida Starship pads (LC-39A, SLC-37, LC-39B) & 4033px terrain."""

    def test_florida_terrain_tiles_widened_to_4033(self):
        cfg = json.loads((REPO / "tools/terrain/terrain_sites.json").read_text(encoding="utf-8"))
        by_id = {t["id"]: t for t in cfg["tiles"]}
        for sid in ("lc39a", "slc37", "lc39b"):
            self.assertEqual(by_id[sid]["size_px"], 4033, f"{sid} must be 4033 px")
            summary = json.loads((REPO / f"unreal/StarshipLanding/Content/Data/Terrain/{sid}.json").read_text(encoding="utf-8"))
            self.assertEqual(summary["size_px"], 4033)
            self.assertEqual(summary["crs"], "EPSG:32617")
            self.assertGreater(summary.get("shoreline_conditioned_rows", 0), 1000)
            src_str = json.dumps(summary["sources"]).lower()
            self.assertNotIn("google", src_str)
            self.assertNotIn("cesium", src_str)
            self.assertIn("noaa", src_str)

    def test_florida_sites_json_provenance_and_hypothetical_banner(self):
        doc = json.loads((REPO / "unreal/StarshipLanding/Content/Data/Sites.json").read_text(encoding="utf-8"))
        by_id = {s["id"]: s for s in doc["sites"]}
        # LC-39A
        lc39a = by_id["lc39a"]
        self.assertEqual(lc39a["pads"][0]["tower"]["heightM"], 144.5)
        self.assertEqual(lc39a["pads"][0]["towerVariant"], "lc39a_t1")
        self.assertIn("way/1445875982", lc39a["pads"][0]["flameTrench"]["source"])
        self.assertIn("way/1496277651", lc39a["tankFarm"]["source"])
        self.assertIn("way/568771622", lc39a["surroundingStructures"]["falconPad"]["source"])
        self.assertIn("way/1293327549", lc39a["surroundingStructures"]["landingZone"]["source"])
        # SLC-37
        slc37 = by_id["slc37"]
        self.assertIn("way/1533416750", slc37["pads"][0]["position"]["source"])
        self.assertEqual(slc37["pads"][0]["tower"]["heightM"], 144.5)
        self.assertIn("assumption", slc37["pads"][1]["position"]["note"].lower())
        self.assertIn("Dec 18, 2026", slc37["pads"][0]["status"])
        # LC-39B stays NASA SLS pad with HYPOTHETICAL banner and NO Starship tower
        lc39b = by_id["lc39b"]
        self.assertTrue(lc39b["hypothetical"])
        self.assertIn("HYPOTHETICAL", lc39b["name"])
        self.assertIn("HYPOTHETICAL", lc39b["fictionalNote"])
        self.assertIsNone(lc39b["pads"][0]["tower"])
        self.assertEqual(len(lc39b["slsStructures"]["lightningTowers"]), 3)

    def test_florida_kit_dims_and_builders(self):
        dims = json.loads((REPO / "unreal/StarshipLanding/Content/Data/Kit/kit_dims.json").read_text(encoding="utf-8"))
        self.assertEqual(dims["variants"]["lc39a_t1"]["base_variant"], "starbase_t2_asbuilt")
        self.assertEqual(dims["variants"]["lc39a_t1"]["tower_height_m"]["value"], 144.5)
        self.assertEqual(dims["variants"]["slc37a_t1"]["tower_height_m"]["value"], 144.5)
        self.assertEqual(dims["variants"]["slc37a_t1"]["construction_state"], "construction")
        self.assertEqual(dims["florida_pads21"]["slc37"]["slc37b_placement"]["provenance"], "assumption")
        self.assertFalse(dims["florida_pads21"]["lc39b"]["has_starship_tower"])
        sys.path.insert(0, str(REPO / "tools/kit"))
        import build_kit as bk
        for part, min_z in [
            ("SM_Tower_LC39A", 157.0),
            ("SM_Tower_SLC37A", 157.0),
            ("SM_Pad_LC39A_Starship", 99.0),
            ("SM_Pad_SLC37_Starship", 8.0),
            ("SM_Pad_LC39B_SLS", 182.5),
        ]:
            mb = bk.BUILDERS[part](dims)
            self.assertGreater(mb.triangle_count(), 50)
            _, mx = mb.bounds()
            self.assertGreaterEqual(mx[2], min_z, f"{part} max Z {mx[2]} < {min_z}")


class TestIssue22IllinoisPads(unittest.TestCase):
    """Issue #22: Illinois fictional landing pads (Fictional - inspired by SpaceX's Louisiana concept)."""

    LABEL = "Fictional \u2014 inspired by SpaceX's Louisiana concept"
    PROV = "fictional_concept_inspired_by_louisiana_renders"

    def test_label_exact_everywhere(self):
        il = site("illinois")
        self.assertTrue(il["fictional"])
        self.assertEqual(il["fictionalLabel"], self.LABEL)
        self.assertIn(self.LABEL, il["name"])
        self.assertTrue(il["fictionalNote"].startswith(self.LABEL))
        self.assertIn(self.LABEL, (REPO / "README.md").read_text(encoding="utf-8"))
        self.assertIn("does not imply any SpaceX endorsement", (REPO / "README.md").read_text(encoding="utf-8"))
        hud = (REPO / "unreal/StarshipLanding/Source/StarshipLanding/Private/StarshipHUD.cpp").read_text(encoding="utf-8")
        self.assertIn("Site->Note.Left(150)", hud)
        self.assertIn(self.LABEL, ("FICTIONAL SITE: " + il["fictionalNote"])[:160])

    def test_ten_pads_five_pairs_with_tank_farms(self):
        il = site("illinois")
        self.assertEqual([p["id"] for p in il["pads"]], [f"P{i}{s}" for i in range(1, 6) for s in "AB"])
        self.assertEqual(len(il["padPairs"]), 5)
        for i, q in enumerate(il["padPairs"], start=1):
            self.assertEqual(q["pads"], [f"P{i}A", f"P{i}B"])
            self.assertEqual(q["tankFarm"]["id"], f"TF{i}")
            self.assertEqual(q["tankFarm"]["provenance"], self.PROV)
        for p in il["pads"]:
            self.assertEqual(p["towerVariant"], "starbase_t2_asbuilt")
            self.assertEqual(p["mountVariant"], "starbase_olm2_asbuilt")
            self.assertEqual(p["provenance"], self.PROV)
            self.assertEqual(p["shipCatchSource"], "")
        self.assertEqual(il["layoutProvenance"], self.PROV)

    def test_illinois_terrain_tile_and_level(self):
        il = site("illinois")
        self.assertEqual(il["terrainId"], "illinois")
        self.assertEqual((il["origin"]["lat"], il["origin"]["lon"]), (40.05, -88.45))
        tiles = {t["id"]: t for t in TERRAIN["tiles"]}
        self.assertEqual(tiles["illinois"]["size_px"], 4033)
        summ = json.loads((REPO / "unreal/StarshipLanding/Content/Data/Terrain/illinois.json").read_text(encoding="utf-8"))
        self.assertEqual(summ["size_px"], 4033)
        self.assertEqual(summ["crs"], "EPSG:32616")
        self.assertEqual(summ.get("shoreline_conditioned_rows", 0), 0)
        self.assertIn('("illinois", "L_Illinois_Fictional", "earth", False)',
                      (REPO / "tools/unreal/build_levels.py").read_text(encoding="utf-8"))

    def test_illinois_kit_builders(self):
        dims = json.loads((REPO / "unreal/StarshipLanding/Content/Data/Kit/kit_dims.json").read_text(encoding="utf-8"))
        self.assertEqual(dims["illinois_pads22"]["provenance"], self.PROV)
        sys.path.insert(0, str(REPO / "tools/kit"))
        import build_kit as bk
        pair = bk.BUILDERS["SM_Illinois_PadPair"](dims)
        arr = bk.BUILDERS["SM_Illinois_PadArray"](dims)
        self.assertGreater(pair.triangle_count(), 10000)
        self.assertLess(arr.triangle_count(), 1500000)
        self.assertGreaterEqual(arr.bounds()[1][2], 150.0)




class TestIssue23PadSurfaceFidelity(unittest.TestCase):
    """Issue #23: Launch pad surface and structure fidelity across 6 data-driven pad styles."""

    REQUIRED_STYLES = {
        "starbase_pad_b": "Starbase Pad B",
        "starbase_pad_a_upgrade": "Starbase Pad A upgrade",
        "florida_starship": "Florida Starship",
        "slc37_construction": "SLC-37 construction",
        "lc39b_sls": "LC-39B SLS",
        "fictional": "fictional",
    }
    CHECKLIST = (
        "apron", "mount", "trench_deflector", "deluge_plate_and_outlets",
        "runoff_pond", "gse_bunkers", "tank_farm", "berms",
    )

    def test_six_pad_styles_and_sites_json_mapping(self):
        dims = json.loads((REPO / "unreal/StarshipLanding/Content/Data/Kit/kit_dims.json").read_text(encoding="utf-8"))
        ps = dims["pad_styles23"]
        styles = ps["styles"]
        self.assertEqual(set(styles.keys()), set(self.REQUIRED_STYLES.keys()))
        for k, disp in self.REQUIRED_STYLES.items():
            self.assertEqual(styles[k]["display_name"], disp)
            for feat in self.CHECKLIST:
                self.assertTrue(styles[k]["features"][feat], f"{k} missing checklist feature {feat}")
        sites_doc = json.loads((REPO / "unreal/StarshipLanding/Content/Data/Sites.json").read_text(encoding="utf-8"))
        for s in sites_doc["sites"]:
            for p in s["pads"]:
                self.assertIn(p.get("padStyle"), self.REQUIRED_STYLES, f"{s['id']}/{p['id']} padStyle")
                self.assertIsInstance(p.get("wear"), (int, float))
                self.assertGreaterEqual(p["wear"], 0.0)
                self.assertLessEqual(p["wear"], 1.0)
        lc39b = next(s for s in sites_doc["sites"] if s["id"] == "lc39b")
        self.assertTrue(lc39b["hypothetical"])
        self.assertIn("HYPOTHETICAL", lc39b["name"])
        self.assertIn("HYPOTHETICAL", lc39b["fictionalNote"])
        self.assertIsNone(lc39b["pads"][0]["tower"])

    def test_pad_style_builders_materials_and_wear_monotonicity(self):
        dims = json.loads((REPO / "unreal/StarshipLanding/Content/Data/Kit/kit_dims.json").read_text(encoding="utf-8"))
        sys.path.insert(0, str(REPO / "tools/kit"))
        import build_kit as bk
        import glb as glb_mod

        req_mats = {
            "MI_KitConcrete", "MI_KitSteel_Painted", "MI_KitSteel_Weathered",
            "MI_KitHeatStain", "MI_KitDeluge_Steel", "MI_KitWater_Pond", "MI_KitBerm_Earth",
        }
        for skey, spec in dims["pad_styles23"]["styles"].items():
            part = spec["kit_part"]
            self.assertIn(part, bk.BUILDERS)
            mb = bk.BUILDERS[part](dims)
            self.assertGreater(mb.triangle_count(), 500, part)
            mats = {p.material for p in mb.primitives()}
            self.assertTrue(req_mats.issubset(mats), f"{part} missing materials: {req_mats - mats}")
            raw = glb_mod.build_glb_bytes(mb.primitives(), node_name=part)
            self.assertEqual(glb_mod.validate_glb(raw)["asset"]["version"], "2.0")

        # Monotonic wear progression (0.0 -> 0.5 -> 1.0)
        scorch_counts = []
        for w in (0.0, 0.5, 1.0):
            mb_w = bk.build_pad_style(dims, "starbase_pad_b", wear=w)
            sc = next((len(p.indices) // 3 for p in mb_w.primitives() if p.material == "MI_KitHeatStain"), 0)
            scorch_counts.append(sc)
        self.assertEqual(scorch_counts[0], 0)
        self.assertLess(scorch_counts[0], scorch_counts[1])
        self.assertLess(scorch_counts[1], scorch_counts[2])

    def test_verification_report_and_cpp_fields(self):
        self.assertTrue((REPO / "tools/verify/check_pad_fidelity.py").exists())
        rep = (REPO / "docs/env-checks/issue23-pad-fidelity.md").read_text(encoding="utf-8")
        self.assertIn("PASS (5/5 acceptance criteria)", rep)
        self.assertIn("HYPOTHETICAL", rep)
        h_txt = (REPO / "unreal/StarshipLanding/Source/StarshipLanding/Public/SiteData.h").read_text(encoding="utf-8")
        self.assertIn("PadStyle", h_txt)
        self.assertIn("Wear", h_txt)




class TestIssue24TowerOlmFidelity(unittest.TestCase):
    """Issue #24: parameterised Florida & generic tower/OLM kit, flame trench/deluge, LOD0-LOD2 & catch clearance."""

    def test_parameterised_tower_variants_and_custom_override(self):
        dims = json.loads((REPO / "unreal/StarshipLanding/Content/Data/Kit/kit_dims.json").read_text(encoding="utf-8"))
        self.assertIn("tower_olm_kit24", dims)
        sys.path.insert(0, str(REPO / "tools/kit"))
        import build_kit as bk
        for vk in ("lc39a_t1", "slc37a_t1", "slc37b_assumption", "generic_launch_tower", "generic_catch_only"):
            mb = bk.build_parameterised_tower(dims, vk, lod=0)
            _, mx = mb.bounds()
            h = float(dims["variants"][vk]["tower_height_m"]["value"])
            arm_l = float(dims["variants"][vk]["chopstick_length_m"]["value"])
            self.assertGreaterEqual(mx[2], h + 12.0, vk)
            self.assertAlmostEqual(mx[0], 6.4 + arm_l + 0.3, delta=0.5, msg=vk)
        mb_c = bk.build_parameterised_tower(
            dims, "generic_launch_tower",
            height_m=128.0, section_count=8, arm_length_m=31.0, qd_layout="ship_qd_only", lod=0,
        )
        _, cmx = mb_c.bounds()
        self.assertAlmostEqual(cmx[2], 128.0 + 12.925, delta=0.5)
        self.assertAlmostEqual(cmx[0], 6.4 + 31.0 + 0.3, delta=0.5)

    def test_lod_ratios_and_per_mount_trench_deluge(self):
        dims = json.loads((REPO / "unreal/StarshipLanding/Content/Data/Kit/kit_dims.json").read_text(encoding="utf-8"))
        sys.path.insert(0, str(REPO / "tools/kit"))
        import build_kit as bk
        for base in (
            "SM_Tower_LC39A", "SM_Tower_SLC37A", "SM_Tower_Generic", "SM_Tower_CatchOnly",
            "SM_OLM_LC39A", "SM_OLM_SLC37A", "SM_OLM_Generic", "SM_Pad_CatchOnly",
        ):
            t0 = bk.BUILDERS[f"{base}_LOD0"](dims).triangle_count()
            t1 = bk.BUILDERS[f"{base}_LOD1"](dims).triangle_count()
            t2 = bk.BUILDERS[f"{base}_LOD2"](dims).triangle_count()
            self.assertGreater(t0, t1, base)
            self.assertGreater(t1, t2, base)
            self.assertLessEqual(t1 / t0, 0.45, base)
            self.assertLessEqual(t2 / t0, 0.15, base)
        for vk in ("lc39a_t1", "slc37a_t1", "generic_launch_tower", "generic_catch_only"):
            mb = bk.build_parameterised_olm(dims, vk, lod=0)
            mats = {pr.material for pr in mb.primitives()}
            self.assertIn("MI_KitConcrete", mats, vk)
            self.assertIn("MI_KitDeluge_Manifold", mats, vk)

    def test_catch_clearance_and_verification_report(self):
        dims = json.loads((REPO / "unreal/StarshipLanding/Content/Data/Kit/kit_dims.json").read_text(encoding="utf-8"))
        cl = dims["tower_olm_kit24"]["catch_animation_clearance"]
        self.assertGreaterEqual(2.0 * float(cl["arm_pivot_y_m"]["value"]) - float(cl["vehicle_diameter_m"]["value"]), 2.0)
        for vk in ("lc39a_t1", "slc37a_t1", "slc37b_assumption", "generic_launch_tower", "generic_catch_only"):
            h = float(dims["variants"][vk]["tower_height_m"]["value"])
            self.assertLessEqual(float(cl["catch_altitude_m"]["value"]), h - float(cl["rail_top_margin_m"]["value"]), vk)
        report_md = REPO / "docs/env-checks/issue24-tower-olm-fidelity.md"
        self.assertTrue(report_md.exists(), "issue24 verification report missing")
        cpp = (REPO / "unreal/StarshipLanding/Source/StarshipLanding/Private/TowerKitActor.cpp").read_text(encoding="utf-8")
        self.assertIn("SetForcedLodLevel", cpp)
        self.assertIn("SM_Chopstick_CatchOnly_L", cpp)



class TestIssue25TelemetryOverlay(unittest.TestCase):
    """Issue #25: UMG telemetry overlay, Canvas fallback toggle, FlightCore per-engine bitmask & parity."""

    def test_engine_layouts_and_bitmask(self):
        sys.path.insert(0, str(REPO / "tools/verify"))
        import check_telemetry_overlay as chk
        booster = chk.get_engine_layout("booster")
        ship = chk.get_engine_layout("ship")
        self.assertEqual(len(booster), 33)
        self.assertEqual(sum(1 for s in booster if s["ring"] == "center"), 3)
        self.assertEqual(sum(1 for s in booster if s["ring"] == "middle"), 10)
        self.assertEqual(sum(1 for s in booster if s["ring"] == "outer"), 20)
        self.assertEqual(len(ship), 6)
        self.assertEqual(sum(1 for s in ship if s["ring"] == "sl_center"), 3)
        self.assertEqual(sum(1 for s in ship if s["ring"] == "vac_outer"), 3)
        for n in range(34):
            m = chk.compute_engine_bitmask("booster", n, 0.8)
            self.assertEqual(bin(m).count("1"), n)
        for n in range(7):
            m = chk.compute_engine_bitmask("ship", n, 0.8)
            self.assertEqual(bin(m).count("1"), n)
        self.assertEqual(chk.compute_engine_bitmask("booster", 13, 0.0), 0)
        m13 = chk.compute_engine_bitmask("booster", 13, 1.0)
        self.assertLess(chk.engine_brightness(m13, 0, 0.4), chk.engine_brightness(m13, 0, 1.0))
        self.assertEqual(chk.engine_brightness(m13, 25, 1.0), 0.0)

    def test_umg_build_cs_canvas_fallback_and_branding_compliance(self):
        build_cs = (REPO / "unreal/StarshipLanding/Source/StarshipLanding/StarshipLanding.Build.cs").read_text(encoding="utf-8")
        self.assertIn('"UMG"', build_cs)
        fc_h = (REPO / "unreal/StarshipLanding/Source/StarshipLanding/Public/FlightCore/FlightCore.h").read_text(encoding="utf-8")
        self.assertIn("ComputeEngineBitmask", fc_h)
        self.assertIn("BuildTelemetrySnapshot", fc_h)
        self.assertNotIn("CoreMinimal.h", fc_h)
        umg_cpp = (REPO / "unreal/StarshipLanding/Source/StarshipLanding/Private/TelemetryOverlayWidget.cpp").read_text(encoding="utf-8")
        hud_cpp = (REPO / "unreal/StarshipLanding/Source/StarshipLanding/Private/StarshipHUD.cpp").read_text(encoding="utf-8")
        self.assertIn("ToggleHudMode", hud_cpp)
        self.assertIn("DrawFlightCanvasFallback", hud_cpp)
        for word in ("SpaceX", "SPACEX", "spacex"):
            self.assertNotIn(word, umg_cpp)
            self.assertNotIn(word, hud_cpp)
        report_md = REPO / "docs/env-checks/issue25-telemetry-overlay.md"
        self.assertTrue(report_md.exists(), "issue25 verification report missing")

    def test_live_flightcore_telemetry_parity(self):
        sys.path.insert(0, str(REPO / "tools/verify"))
        import check_telemetry_overlay as chk
        res = chk.verify_all(write_artifacts=False)
        self.assertGreater(res["total_frames"], 1000)
        self.assertEqual(res["lit_mismatches"], 0)
        self.assertEqual(res["display_mismatches"], 0)


    def test_issue26_raptor_plumes_verification(self):
        sys.path.insert(0, str(REPO / "tools/verify"))
        import check_raptor_plumes as rp
        res = rp.verify_all(write_report=False)
        self.assertTrue(res["all_pass"], f"Issue #26 criteria failed: {res['criteria']}")
        self.assertGreater(res["total_frames"], 1000)
        self.assertEqual(res["total_mismatches"], 0)
        self.assertLessEqual(res["ld"]["single_ld_err_pct"], 20.0)
        self.assertLessEqual(res["ld"]["cluster_ld_err_pct"], 20.0)
        spec = json.loads((REPO / "unreal/StarshipLanding/Content/Data/RaptorPlumeSpec.json").read_text(encoding="utf-8"))
        self.assertEqual(spec["vehicles"]["booster"]["total_engines"], 33)
        self.assertEqual(spec["vehicles"]["ship"]["total_engines"], 6)
        self.assertEqual(spec["vehicles"]["ship"]["sea_level"], 3)
        self.assertEqual(spec["vehicles"]["ship"]["rvac"], 3)
        self.assertTrue(spec["emissive_mesh_fallback"]["enabled_for_mac_memory"])
        report_md = REPO / "docs/env-checks/issue26-raptor-plumes.md"
        self.assertTrue(report_md.exists(), "issue26 verification report missing")



    def test_issue27_ship_full_flight_verification(self):
        sys.path.insert(0, str(REPO / "tools/verify"))
        import check_ship_full_flight as sf
        res = sf.verify_all(write_report=False)
        self.assertTrue(res["all_pass"], f"Issue #27 criteria failed: {res['criteria']}")
        self.assertEqual(res["suite"]["autopilot_runs"], 42)
        self.assertEqual(res["suite"]["failures"], 0)
        self.assertEqual(res["total_mismatches"], 0)
        self.assertGreater(res["total_frames"], 10000)
        for run_id, expected_outcome in (("pad_landing", "Landed"), ("tower_catch", "Caught")):
            r = res["runs"][run_id]
            self.assertEqual(r["outcome"], expected_outcome)
            self.assertEqual(r["engine_seq"], [6, 0, 3, 2, 1, 0])
            self.assertLessEqual(abs(r["belly_mean_tilt_deg"] - 60.0), 5.0)
            self.assertLessEqual(abs(r["belly_mean_aoa_deg"] - 60.0), 5.0)
        report_md = REPO / "docs/env-checks/issue27-ship-full-flight.md"
        self.assertTrue(report_md.exists(), "issue27 verification report missing")
        self.assertIn("game assumption", report_md.read_text(encoding="utf-8"))



    def test_issue28_booster_full_flight_verification(self):
        sys.path.insert(0, str(REPO / "tools/verify"))
        import check_booster_full_flight as bf
        res = bf.verify_all(write_report=False)
        self.assertTrue(res["all_pass"], f"Issue #28 criteria failed: {res['criteria']}")
        self.assertEqual(res["suite"]["autopilot_runs"], 42)
        self.assertEqual(res["suite"]["failures"], 0)
        self.assertEqual(res["total_mismatches"], 0)
        self.assertLessEqual(res["max_timing_delta_s"], 2.0)
        self.assertGreater(res["total_frames"], 80000)
        for run_id in ("starbase_pad_a", "offset_tower_pad"):
            r = res["runs"][run_id]
            self.assertEqual(r["outcome"], "Caught")
            self.assertEqual(r["engine_seq"], [33, 3, 13, 0, 13, 5, 3, 0])
            self.assertTrue(r["clamp_released"])
            self.assertTrue(r["qd_swung_away"])
            self.assertTrue(r["deluge_liftoff"])
            self.assertTrue(r["arms_closed"])
        report_md = REPO / "docs/env-checks/issue28-booster-full-flight.md"
        self.assertTrue(report_md.exists(), "issue28 verification report missing")
        self.assertIn("game assumption", report_md.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()


MISSIONS = json.loads((REPO / "unreal/StarshipLanding/Content/Data/Missions.json").read_text(encoding="utf-8"))
MISSION_CPP = (REPO / "unreal/StarshipLanding/Source/StarshipLanding/Private/FlightCore/MissionCore.cpp").read_text(encoding="utf-8")
MISSION_TEST = (REPO / "unreal/tests/flightcore/test_missioncore.cpp").read_text(encoding="utf-8")


class TestMissionCatalogue(unittest.TestCase):
    """Missions.json (display and sources) and MissionCore.cpp (numbers) describe the same missions."""

    CPP_ROW = re.compile(
        r'\{ "([a-z0-9_]+)", "([^"]+)", EMissionType::(\w+), EShipVariant::(\w+), EMissionStatus::(\w+),\s*'
        r'([\d.]+), (\d+), ([\d.]+), ([\d.]+), (\d+), EBody::(\w+),')

    def cpp_rows(self):
        return {m.group(1): m.groups() for m in self.CPP_ROW.finditer(MISSION_CPP)}

    def test_json_and_cpp_agree(self):
        rows = self.cpp_rows()
        ids = [m["id"] for m in MISSIONS["missions"]]
        self.assertEqual(ids, list(rows.keys()))
        for m in MISSIONS["missions"]:
            _, name, mtype, variant, status, mass, units, interval, alt, crew, body = rows[m["id"]]
            self.assertEqual(m["name"], name, m["id"])
            self.assertEqual(m["type"], mtype, m["id"])
            self.assertEqual(m["variant"], variant, m["id"])
            self.assertEqual(m["status"], status.lower(), m["id"])
            self.assertAlmostEqual(m["payloadMassKg"], float(mass), msg=m["id"])
            self.assertEqual(m["payloadUnits"], int(units), m["id"])
            self.assertAlmostEqual(m["deployIntervalS"], float(interval), msg=m["id"])
            self.assertAlmostEqual(m["orbitAltitudeKm"], float(alt), msg=m["id"])
            self.assertEqual(m["crew"], int(crew), m["id"])
            self.assertEqual(m["destination"], body.lower(), m["id"])

    def test_every_mission_sourced_and_honest(self):
        site_ids = {s["id"] for s in SITES["sites"]}
        media_ids = {it["id"] for it in MEDIA["items"]}
        for m in MISSIONS["missions"]:
            self.assertIn(m["status"], ("flown", "planned", "conceptual"), m["id"])
            self.assertTrue(m["sources"] and all(u.startswith("https://") for u in m["sources"]), m["id"])
            self.assertTrue(m["facts"], m["id"])
            self.assertTrue(m["assumptions"], m["id"])  # every mission carries game assumptions; say which
            self.assertTrue(set(m["preferredSites"]) <= site_ids, m["id"])
            if m["payloadAsset"]:
                self.assertIn(m["payloadAsset"], media_ids, m["id"])

    def test_required_mission_types_present(self):
        types = {m["type"] for m in MISSIONS["missions"]}
        for t in ("StarlinkDeploy", "RideshareDeploy", "StationDeploy", "ObservatoryDeploy", "TankerToDepot",
                  "DepotToHlsTransfer", "LunarCrewLanding", "LunarCargoLanding", "MarsCrewLanding"):
            self.assertIn(t, types)
        flown = [m["id"] for m in MISSIONS["missions"] if m["status"] == "flown"]
        self.assertEqual(flown, ["starlink_v3"])  # only Starlink V3 deployment has actually flown on Starship
        self.assertIn("Flight 14", " ".join(next(m for m in MISSIONS["missions"] if m["id"] == "starlink_v3")["facts"]))

    def test_cmake_builds_mission_tests(self):
        cm = (REPO / "unreal/tests/flightcore/CMakeLists.txt").read_text(encoding="utf-8")
        self.assertIn("MissionCore.cpp", cm)
        self.assertIn("add_test(NAME missioncore", cm)


class TestLouisianaAndGigabays(unittest.TestCase):
    """Starbase, Louisiana (planned) with 10 pads and a Gigabay; Florida Gigabay; SLC-37 future pads."""

    def test_louisiana_planned_ten_pads_five_complexes(self):
        la = site("louisiana")
        self.assertTrue(la["planned"])
        self.assertFalse(la["fictional"])
        self.assertFalse(la["hypothetical"])
        self.assertIn("PLANNED", la["name"])
        self.assertTrue(la["fictionalNote"].startswith("PLANNED SITE:"))
        self.assertIn("schematic", la["fictionalNote"])
        self.assertIn("wikipedia.org/wiki/SpaceX_Starbase,_Louisiana", la["origin"]["source"])
        self.assertEqual([p["id"] for p in la["pads"]], [f"C{i}{s}" for i in range(1, 6) for s in "AB"])
        for p in la["pads"]:
            self.assertEqual(p["opsStatus"], "planned")
            self.assertEqual(p["shipCatchSource"], "")
            self.assertIn("assumption", p["position"]["note"].lower())
            self.assertIn("tankFarm", p)  # each pad has its own propellant farm
        xs = sorted(p["position"]["x"] for p in la["pads"])
        self.assertLessEqual(max(abs(x) for x in xs) + 100, 4033 / 2)  # every pad, with its apron, fits the 4 km tile

    def test_louisiana_gigabay_marked_assumption(self):
        la = site("louisiana")
        self.assertEqual(len(la["gigabays"]), 1)
        gb = la["gigabays"][0]
        self.assertTrue(gb["onTile"])
        self.assertIn("assumption", gb["status"].lower())
        self.assertAlmostEqual(gb["heightM"], 116.0)

    def test_florida_gigabay_listed_off_tile(self):
        gb = site("lc39a")["gigabays"][0]
        self.assertFalse(gb["onTile"])
        self.assertIsNone(gb["position"])
        self.assertTrue(gb["statusSource"].startswith("https://"))
        self.assertEqual(gb["workCells"], 24)

    def test_slc37_future_pads_and_ops_status(self):
        for p in site("slc37")["pads"]:
            self.assertTrue(p["futurePad"])
            self.assertEqual(p["opsStatus"], "future")
        allowed = {"active", "ready", "upgrade", "future", "planned", "hypothetical", "fictional"}
        for s in SITES["sites"]:
            for p in s["pads"]:
                self.assertIn(p["opsStatus"], allowed, f"{s['id']}/{p['id']}")
        self.assertEqual(site("starbase")["pads"][1]["opsStatus"], "active")

    def test_louisiana_terrain_tile_and_level(self):
        tiles = {t["id"]: t for t in TERRAIN["tiles"]}
        t = tiles["louisiana"]
        self.assertEqual(t["size_px"], 4033)
        self.assertEqual((t["ref"]["lat"], t["ref"]["lon"]), (site("louisiana")["origin"]["lat"], site("louisiana")["origin"]["lon"]))
        self.assertIn('("louisiana", "L_StarbaseLouisiana", "earth", True)',
                      (REPO / "tools/unreal/build_levels.py").read_text(encoding="utf-8"))
        self.assertEqual(site("louisiana")["level"], "L_StarbaseLouisiana")

    def test_louisiana_pad_in_mission_matrix(self):
        la = site("louisiana")
        pad = next(p for p in la["pads"] if p["id"] == "C3A")
        m = re.search(r'\{ "louisiana/C3A", ([-\d.]+), ([-\d.]+), (true|false), (true|false) \}', MISSION_TEST)
        self.assertIsNotNone(m)
        self.assertAlmostEqual(float(m.group(1)), pad["position"]["x"], delta=1.0)
        self.assertAlmostEqual(float(m.group(2)), pad["position"]["z"], delta=1.0)
        self.assertEqual(m.group(3) == "true", pad["tower"] is not None)
        self.assertEqual(m.group(4) == "true", bool(pad["shipCatchSource"]))

    def test_illinois_kept_and_still_fictional(self):
        # Louisiana is added beside the fictional Illinois array, not in place of it.
        self.assertTrue(site("illinois")["fictional"])
        ids = [s["id"] for s in SITES["sites"]]
        self.assertLess(ids.index("louisiana"), ids.index("illinois"))


RENDER = json.loads((REPO / "unreal/StarshipLanding/Content/Data/RenderScenarios.json").read_text(encoding="utf-8"))
SRC = REPO / "unreal/StarshipLanding/Source/StarshipLanding"


class TestRenderScenarios(unittest.TestCase):
    """RenderScenarios.json, the Movie Render Queue runner and the game hooks it relies on."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(REPO / "tools/unreal"))
        sys.path.insert(0, str(REPO / "tools/verify"))
        import render_scenarios as rs
        import scenario_previz as sp
        cls.rs, cls.sp = rs, sp

    def test_scenarios_use_real_sites_missions_and_levels(self):
        mission_ids = {m["id"] for m in MISSIONS["missions"]} | {"full", "descent"}
        ids = [s["id"] for s in RENDER["scenarios"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertGreaterEqual(len(ids), 6)
        for sc in RENDER["scenarios"]:
            opts = sc["options"]
            st = site(opts["Site"])
            pad = next((p for p in st["pads"] if p["id"] == opts["Pad"]), None)
            self.assertIsNotNone(pad, sc["id"])
            self.assertIn(opts["Mission"], mission_ids, sc["id"])
            self.assertIn(sc["status"], ("flown", "planned", "conceptual"))
            self.assertEqual(sc["level"], self.rs.expected_level(sc, SITES), sc["id"])
            if opts["Vehicle"] == "ship" and opts.get("Dest", "earth") == "earth":
                self.assertTrue(pad.get("shipCatchSource"), f"{sc['id']}: ship catch only at a pad sourced as able to catch")
            shot_ids = [s["id"] for s in sc["shots"]]
            self.assertEqual(len(shot_ids), len(set(shot_ids)))
            for shot in sc["shots"]:
                self.assertIn(shot["shot"], self.rs.SHOT_PRESETS)
                self.assertGreater(shot["durationS"], 0)
                self.assertGreaterEqual(shot["startAtS"], 0)
                self.assertTrue(0 < shot["fill"] <= 1)
                self.assertEqual(len(shot["cameraOffsetM"]), 3)
        for preset in RENDER["presets"].values():
            self.assertEqual(len(preset["resolution"]), 2)
            self.assertGreaterEqual(preset["temporalSamples"], 1)

    def test_render_commands_match_the_game_options(self):
        game_mode = (SRC / "Private/StarshipGameMode.cpp").read_text(encoding="utf-8")
        pawn = (SRC / "Private/StarshipPawn.cpp").read_text(encoding="utf-8")
        self.assertIn(f'TEXT("{self.rs.SEQUENCE_PREFIX}")', pawn)
        self.assertIn('TEXT("StarshipOptions=")', game_mode)
        for sc in RENDER["scenarios"]:
            for shot in sc["shots"]:
                cmd = self.rs.render_command(RENDER, sc, shot, "preview")
                self.assertIn("-game", cmd)
                self.assertIn(f"-LevelSequence={self.rs.RENDER_PKG}/LS_Render_{sc['id']}__{shot['id']}", cmd)
                self.assertIn(f"-MoviePipelineConfig={self.rs.RENDER_PKG}/MRQ_Starship_preview", cmd)
                opts = self.rs.shot_options(RENDER, sc, shot, "preview")
                self.assertIn(f"-StarshipOptions={opts}", cmd)
                for needed in ("?Cam=cine", "?Hud=0", "?Sync=seq", f"?Shot={shot['shot']}", "?CamOffset="):
                    self.assertIn(needed, opts)
                for key in re.findall(r"\?(\w+)=", opts):
                    self.assertTrue(f'TEXT("{key}")' in game_mode, f"AStarshipGameMode does not read ?{key}")
                self.assertTrue(cmd[2].startswith(self.rs.MAPS_FOLDER + sc["level"] + "?"))
                # Unbuilt levels fall back to flat ground, as the game's Fly() does.
                self.assertTrue(self.rs.level_url(RENDER, sc, shot, "preview", set()).startswith(self.rs.FALLBACK_MAP + "?"))

    def test_unreal_hooks_and_setup_script(self):
        build_cs = (SRC / "StarshipLanding.Build.cs").read_text(encoding="utf-8")
        for mod in ('"LevelSequence"', '"MovieScene"'):
            self.assertIn(mod, build_cs)
        pawn_h = (SRC / "Public/StarshipPawn.h").read_text(encoding="utf-8")
        self.assertIn("void FastForward(double Seconds);", pawn_h)
        self.assertIn("void SyncToRenderSequence();", pawn_h)
        cam = (SRC / "Private/StarshipCinematicCamera.cpp").read_text(encoding="utf-8")
        self.assertIn("SensorHeight = 14.00f", cam)
        self.assertAlmostEqual(self.sp.SENSOR_H_MM, 14.00)
        setup = (REPO / "tools/unreal/setup_render_scenarios.py").read_text(encoding="utf-8")
        self.assertIn("MoviePipelinePrimaryConfigFactory()", setup)
        self.assertIn('"game_mode_override", None', setup)
        self.assertIn('"{sequence_name}/{sequence_name}.{frame_number}"', setup)
        self.assertIn("Saved/MovieRenders", setup)
        self.assertTrue((REPO / "tools/mac/render_scenarios.sh").exists())

    def test_every_shot_inside_its_flight_and_framed(self):
        traces = self.sp.fly_all(RENDER)
        fps = int(RENDER["fps"])
        for sc in RENDER["scenarios"]:
            tr = traces[sc["id"]]
            end = self.sp.flight_end_s(tr)
            self.assertIn(tr[-1]["outcome"], ("Caught", "Landed"), sc["id"])
            for shot in sc["shots"]:
                self.assertLess(shot["startAtS"], end, f"{sc['id']}/{shot['id']} starts after the flight ends")
                flight_s = shot["durationS"] * float(shot.get("slowmo", 1.0))
                self.assertLessEqual(shot["startAtS"] + flight_s, end + 3.5,
                                     f"{sc['id']}/{shot['id']} holds more than 3.5 s after the flight ends")
                track = self.sp.camera_track(shot, tr, fps)
                self.assertEqual(len(track), self.rs.frame_count(RENDER, shot))
                if shot.get("focalMm"):
                    # A fixed lens close to the vehicle (Ram's references): the vehicle may overfill the frame, but
                    # the point the camera aims at stays in it.
                    for rec, cam in track:
                        p = cam.project(self.sp.aim_point(shot, rec), 1920, 1080)
                        self.assertTrue(p and 0 <= p[0] <= 1920 and 0 <= p[1] <= 1080, f"{sc['id']}/{shot['id']}")
                    continue
                fracs = []
                for rec, cam in track:
                    frac, inside = self.sp.vehicle_screen_fraction(rec, cam)
                    self.assertTrue(inside, f"{sc['id']}/{shot['id']} at T+{rec['t']:.1f}: vehicle leaves the frame")
                    fracs.append(frac)
                # Headroom: the vehicle never fills more than 60% of the frame height (at 24 mm the lens cannot widen further).
                self.assertLessEqual(max(fracs), 0.6, f"{sc['id']}/{shot['id']} too tight")
                self.assertGreaterEqual(sum(fracs) / len(fracs), shot["fill"] * 0.4, f"{sc['id']}/{shot['id']} too wide")


LOOK = json.loads((REPO / "unreal/StarshipLanding/Content/Data/SiteLook.json").read_text(encoding="utf-8"))


class TestSiteLook(unittest.TestCase):
    """SiteLook.json (Ram's Louisiana reference), its layout in Python and C++, and the materials it uses."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(REPO / "tools/verify"))
        import site_look as sl
        cls.sl = sl
        cls.cpp = (SRC / "Private/SpaceportLook.cpp").read_text(encoding="utf-8")

    def test_look_data_and_reference(self):
        self.assertIn(LOOK["default"], LOOK["looks"])
        self.assertIn("The_Serge_Ekofo", LOOK["reference"]["author"])
        self.assertIn("game assumption", LOOK["$comment"])
        for look in LOOK["looks"].values():
            for section in ("sun", "sky", "post", "ground", "stacks", "towerLights", "avenue", "serviceVehicles", "transporter"):
                self.assertIn(section, look)
        look = {"all": LOOK["looks"]}

        def walk(obj):
            for k, v in obj.items():
                if isinstance(v, dict):
                    yield from walk(v)
                else:
                    yield k, v
        previz_only = {"zenith", "horizon", "spaceport_dusk", "launch_golden"}  # sky colours for the previz; Unreal's sky atmosphere makes its own
        for key, value in walk(look):
            # Every other value the file sets is read by FSpaceportLook::Load.
            if key not in previz_only and not key.startswith("$"):
                self.assertTrue(f'TEXT("{key}")' in self.cpp, f"SpaceportLook.cpp does not read '{key}'")
            if key.lower().endswith("color") or key in ("zenith", "horizon", "fogInscattering", "volumetricAlbedo"):
                self.assertEqual(len(value), 3)
                self.assertTrue(all(0.0 <= c <= 1.0 for c in value), key)

    def test_every_site_dressed_and_avenue_clear_of_pads(self):
        look = self.sl.load_look()
        for st in SITES["sites"]:
            lay = self.sl.build_layout(st, look)
            self.assertEqual(len(lay.stacks), len(st["pads"]), f"{st['id']}: a stack at every pad")
            towers = [p for p in lay.pads if p.tower]
            self.assertGreaterEqual(len(lay.beacons), len(towers))
            for p in lay.pads:
                d = self.sl.point_segment_distance(p.pos, lay.avenue_a, lay.avenue_b)
                self.assertGreaterEqual(d, look["avenue"]["offsetM"] - 1e-6, f"{st['id']}/{p.id}: avenue too close")
                # The avenue runs past every pad along the row.
                along = (p.pos[0] - lay.avenue_a[0]) * lay.axis[0] + (p.pos[1] - lay.avenue_a[1]) * lay.axis[1]
                length = math.hypot(lay.avenue_b[0] - lay.avenue_a[0], lay.avenue_b[1] - lay.avenue_a[1])
                self.assertTrue(0 < along < length, f"{st['id']}/{p.id}")
            self.assertGreater(len(lay.edge_lights), 10)
        lou = self.sl.build_layout(site("louisiana"), look, "C3A")
        self.assertEqual(len(lou.stacks), 9, "the pad you fly from gets no display stack")
        self.assertEqual(len(lou.pads), 10, "Louisiana keeps the 10 pads of the announced plan")

    def test_cpp_mirrors_python_layout_and_game_wiring(self):
        for needle in ("0.5 * FMath::Atan2(2.0 * Cxy, Cxx - Cyy)", "MaxAcross + Look.AvenueOffsetM",
                       "0.5 * AvenueLengthCm + TransporterTimeS", "Look.bSkipFlownPad && P.Id == FlownPadId"):
            self.assertIn(needle, self.cpp)
        py = (REPO / "tools/verify/site_look.py").read_text(encoding="utf-8")
        for needle in ("0.5 * math.atan2(2 * cxy, cxx - cyy)", "max(across) + float(av[\"offsetM\"])", "(0.5 * length + t * speed)"):
            self.assertIn(needle, py)
        gm = (SRC / "Private/StarshipGameMode.cpp").read_text(encoding="utf-8")
        self.assertIn('TEXT("Look")', gm)
        self.assertIn("ASpaceportLookActor::ApplyLighting", gm)
        self.assertIn("LookActor->Build(*LookSite, Selection.PadId, Look)", gm)
        mats = (REPO / "tools/unreal/build_look_materials.py").read_text(encoding="utf-8")
        for name in ("M_LookEmissive", "M_LookWetGround", "M_LookVapor"):
            self.assertIn(name, mats)
            self.assertIn(name, self.cpp)
        for param in ('"Color"', '"Intensity"', '"Roughness"', '"Opacity"'):
            self.assertIn(param, mats)
        self.assertIn("build_look_materials.build(unreal)", (REPO / "tools/unreal/setup_render_scenarios.py").read_text(encoding="utf-8"))

    def test_louisiana_render_scenario_uses_the_look(self):
        sc = next(s for s in RENDER["scenarios"] if s["id"] == "louisiana_row_liftoff")
        self.assertEqual(sc["options"]["Site"], "louisiana")
        self.assertEqual(sc["status"], "planned")
        for s_ in RENDER["scenarios"]:
            if s_["options"].get("Dest", "earth") == "earth":
                # Starbase launches and catches in daylight like Ram's references; Louisiana and LC-39A at dusk.
                want = "golden" if s_["id"] in ("liftoff_starbase_pad_b", "booster_catch_starbase_pad_b", "ship_catch_starbase_pad_b") else "dusk"
                self.assertEqual(s_["options"].get("Look"), want, s_["id"])


class TestLaunchReferences(unittest.TestCase):
    """Launch and catch shots matched to Ram's two reference videos (Dec 21, 2026)."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(REPO / "tools/unreal"))
        sys.path.insert(0, str(REPO / "tools/verify"))
        import render_scenarios as rs
        import scenario_previz as sp
        cls.rs, cls.sp = rs, sp
        cls.gm = (SRC / "Private/StarshipGameMode.cpp").read_text(encoding="utf-8")
        cls.cam = (SRC / "Private/StarshipCinematicCamera.cpp").read_text(encoding="utf-8")
        cls.look_cpp = (SRC / "Private/SpaceportLook.cpp").read_text(encoding="utf-8")

    def test_liftoff_follows_the_launch_reference(self):
        sc = next(s for s in RENDER["scenarios"] if s["id"] == "liftoff_starbase_pad_b")
        self.assertEqual([s["id"] for s in sc["shots"]], ["engines", "ignition", "rise", "clear_tower", "climb"])
        self.assertEqual(sc["options"]["Look"], "golden")
        self.assertIn("launch_golden", LOOK["looks"])
        self.assertTrue(LOOK["looks"]["launch_golden"]["launchSteam"]["enabled"])
        self.assertFalse(LOOK["looks"]["launch_golden"]["avenue"]["enabled"])
        slow = [s for s in sc["shots"] if float(s.get("slowmo", 1)) < 1]
        self.assertGreaterEqual(len(slow), 3, "liftoff in slow motion")
        opts = self.rs.shot_options(RENDER, sc, sc["shots"][0], "preview")
        for key in ("Aim=base", "Focal=24", "Dolly=", "FStop=2.8", "Slowmo=0.25"):
            self.assertIn(key, opts)

    def test_catches_follow_the_catch_reference(self):
        for sid in ("booster_catch_starbase_pad_b", "ship_catch_starbase_pad_b"):
            sc = next(s for s in RENDER["scenarios"] if s["id"] == sid)
            self.assertTrue(all(s.get("clock") for s in sc["shots"]), sid)
            self.assertTrue(any(s["cameraOffsetM"][2] >= 145 for s in sc["shots"]), f"{sid}: a shot from atop the tower")

    def test_game_reads_every_shot_option(self):
        for key in ("Aim", "Focal", "Dolly", "Shake", "FStop", "Slowmo", "Clock"):
            self.assertIn(f'TEXT("{key}")', self.gm)
        self.assertIn("SetSyncTimeScale(Slowmo)", self.gm)
        self.assertIn('LookName == TEXT("golden")', self.gm)
        for needle in ("FixedFocalMm", "DollyCmPerS", "ShakeAmount", "AimAlong"):
            self.assertIn(needle, self.cam)
        self.assertIn("SyncTimeScale * FMath::Max(0.0, Player->GetCurrentTime().AsSeconds())",
                      (SRC / "Private/StarshipPawn.cpp").read_text(encoding="utf-8"))
        self.assertIn("Pad.DelugeStartTimeS", self.look_cpp)
        self.assertIn("ShowsClock()", (SRC / "Private/StarshipHUD.cpp").read_text(encoding="utf-8"))

    def test_slow_motion_and_dolly_in_the_previz_camera(self):
        tr = self.sp.fly_all(RENDER)["liftoff_starbase_pad_b"]
        shot = {"id": "t", "shot": "ground", "startAtS": 1.0, "durationS": 2.0, "cameraOffsetM": [10, 0, 2], "fill": 0.4,
                "slowmo": 0.5, "dollyMs": [1.0, 0.0, 0.0], "focalMm": 35}
        track = self.sp.camera_track(shot, tr, 30)
        self.assertAlmostEqual(track[-1][0]["t"], 1.0 + 59 / 30 * 0.5, places=2)
        self.assertAlmostEqual(track[-1][1].pos[0] - track[0][1].pos[0], 59 / 30, places=3)
        self.assertEqual(track[10][1].focal_mm, 35)


class TestPhotorealLook(unittest.TestCase):
    """The photoreal layer of the site look: CC0 textures, PBR materials, volumetrics and the film preset."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(REPO / "tools/media"))
        import fetch_look_textures as flt
        cls.flt = flt
        cls.spec = flt.load_spec()
        cls.cpp = (SRC / "Private/SpaceportLook.cpp").read_text(encoding="utf-8")
        cls.mats = (REPO / "tools/unreal/build_look_materials.py").read_text(encoding="utf-8")

    def test_textures_are_cc0_and_never_committed(self):
        self.assertEqual(self.spec["source"]["license"], "CC0 1.0")
        self.assertIn("polyhaven.com", self.spec["source"]["api"])
        for slot, info in self.spec["slots"].items():
            self.assertTrue(info["candidates"], slot)
            self.assertGreater(info["tileM"], 0)
            for path in self.flt.local_paths(slot).values():
                self.assertIn("ExternalMedia", str(path), "textures stay out of git")
        ignore = (REPO / "unreal/.gitignore").read_text(encoding="utf-8")
        self.assertIn("ExternalMedia", ignore)

    def test_pick_urls_reads_a_poly_haven_answer(self):
        files = {"Diffuse": {"2k": {"jpg": {"url": "https://dl.polyhaven.org/d.jpg"}}},
                 "Rough": {"2k": {"jpg": {"url": "https://dl.polyhaven.org/r.jpg"}}},
                 "nor_dx": {"2k": {"jpg": {"url": "https://dl.polyhaven.org/n.jpg"}}}}
        urls = self.flt.pick_urls(files, self.spec)
        self.assertEqual(set(urls), {"diffuse", "roughness", "normal"})
        del files["nor_dx"]
        self.assertIsNone(self.flt.pick_urls(files, self.spec), "a set without a DirectX normal map is skipped")

    def test_every_material_is_built_and_used(self):
        import re as _re
        slots = set(_re.findall(r'"slot": "(\w+)"', self.mats))
        self.assertEqual(slots, set(self.spec["slots"]), "every texture slot has a material")
        for name in ("M_LookWetGround", "M_LookWetAsphalt", "M_LookStainless", "M_LookTowerSteel", "M_LookEmissive"):
            self.assertIn(f'"{name}"', self.mats)
            self.assertIn(f'TEXT("{name}")', self.cpp, f"{name} is not used by the look actor")
        for param in ('"Wetness"', '"PuddleAmount"', '"TileM"', '"Metallic"', "MP_NORMAL"):
            self.assertIn(param, self.mats)
            if param in ('"Wetness"', '"PuddleAmount"'):
                self.assertIn(f"TEXT({param})", self.cpp)

    def test_volumetrics_and_lens_in_the_actor(self):
        for needle in ("/Script/Engine.LocalFogVolumeComponent", "SetVolumetricFog(Look.bVolumetricFog)",
                       "SetAtmosphereSunLight(true)", "SetVolumetricScatteringIntensity", "bCastVolumetricShadow",
                       "/Game/Vehicles/SM_SuperHeavy.SM_SuperHeavy", "/Game/Vehicles/SM_Starship.SM_Starship",
                       "FilmGrainIntensity", "LocalExposureHighlightContrastScale"):
            self.assertIn(needle, self.cpp)

    def test_film_preset(self):
        film = RENDER["presets"]["film"]
        self.assertGreaterEqual(film["spatialSamples"] * film["temporalSamples"], 64)
        self.assertEqual(film["resolution"], [1920, 1080])
        setup = (REPO / "tools/unreal/setup_render_scenarios.py").read_text(encoding="utf-8")
        self.assertIn('"film": {', setup)
        self.assertIn('"r.VolumetricFog.GridPixelSize": 2', setup)
        self.assertIn("fetch_look_textures.py", (REPO / "tools/mac/render_scenarios.sh").read_text(encoding="utf-8"))


class TestRaptorEngines(unittest.TestCase):
    """The engines show: bells hang below the skirt in Unreal's procedural vehicles and in the Blender model."""

    BUILDER = (REPO / "unreal/StarshipLanding/Source/StarshipLanding/Private/VehicleMeshBuilder.cpp").read_text(encoding="utf-8")
    BLENDER = (REPO / "tools/blender/starship_scene.py").read_text(encoding="utf-8")

    def _blender_funcs(self) -> dict:
        import ast
        tree = ast.parse(self.BLENDER)
        names = ("booster_layout", "ship_layout", "liftoff_height")
        keep = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
        keep += [n for n in tree.body if isinstance(n, ast.Assign)
                 and any(getattr(t, "id", "") in ("LIFTOFF_S", "LIFTOFF_ACCEL", "FILM_SHOTS") for t in n.targets)]
        ns: dict = {"math": math}
        exec(compile(ast.Module(body=keep, type_ignores=[]), "starship_scene", "exec"), ns)
        return ns

    def test_unreal_bells_hang_below_the_skirt(self):
        self.assertNotIn("AddNozzle", self.BUILDER)
        skirts = re.findall(r"constexpr double SkirtZ = ([0-9.]+);", self.BUILDER)
        self.assertEqual(len(skirts), 2)
        self.assertTrue(all(float(z) >= 80.0 for z in skirts))
        self.assertEqual(len(re.findall(r"BuildLatheHull\([^;]*SkirtZ\);", self.BUILDER)), 2)
        self.assertIn("Hardware.Commit(Mesh, 3);", self.BUILDER)

    def test_unreal_engine_counts(self):
        rings = [int(c) for c in re.findall(r"Ring\((\d+), [0-9.]+, [0-9.]+\);", self.BUILDER)]
        self.assertEqual(sum(rings), 33)
        self.assertEqual(len(re.findall(r"AddRaptor\(Bells, Hardware, [^;]*, (?:false|true), \d+\);", self.BUILDER)), 3)
        self.assertIn("true, 32);", self.BUILDER)   # vacuum bells on the ship

    def test_blender_layouts_match_the_vehicles(self):
        ns = self._blender_funcs()
        booster = ns["booster_layout"]()
        self.assertEqual(len(booster), 33)
        self.assertEqual(sorted({c for (_, _, c) in booster}), [3, 10, 20])
        ship = ns["ship_layout"]()
        self.assertEqual(sum(1 for e in ship if e[2]), 3)
        self.assertEqual(sum(1 for e in ship if not e[2]), 3)
        # Bells fit inside the 9 m hull: outer booster ring 3.85 m + 0.65 m exit radius.
        self.assertLessEqual(max(math.hypot(x, y) for (x, y, _) in booster) + 0.65, 4.55)

    def test_vehicle_details_match_the_photos(self):
        """Sizes read off the 2026 photos of Boosters 23 and 24 and Ships 39 and 43 (round 6)."""
        import ast
        ns: dict = {"math": math}
        names = ("GRID_FIN", "BOOSTER_CHINES", "BOOSTER_FIN_ANGLES", "TRUSS_H", "BLACK_STRIP", "FWD_FLAP_Z", "SHIP_PIN_Z", "VEHICLE")
        keep = [n for n in ast.parse(self.BLENDER).body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") in names]
        exec(compile(ast.Module(body=keep, type_ignores=[]), "starship_scene", "exec"), ns)
        fin = ns["GRID_FIN"]
        self.assertLessEqual(fin["w"], fin["span"])                      # as wide as it is long, not wider
        self.assertLess(fin["rim"], fin["depth"])                        # a solid rim, scallops only below it
        # The four chines keep clear of the fins above them and of the cable tray opposite the middle fin.
        for deg, top in ns["BOOSTER_CHINES"]:
            self.assertLess(top, ns["VEHICLE"]["booster_h"] / 2)
            self.assertTrue(all(abs((deg - o + 180) % 360 - 180) > 25 for o in (*ns["BOOSTER_FIN_ANGLES"], 270.0)))
        self.assertGreater(ns["FWD_FLAP_Z"][0], ns["SHIP_PIN_Z"] + 2.0)
        self.assertLess(ns["BLACK_STRIP"][0], 90.0)                      # the strip tucks under the tiles' edge
        vac = [e for e in self._blender_funcs()["ship_layout"]() if e[2]]
        self.assertLess(max(math.hypot(x, y) for x, y, _ in vac) + ns["VEHICLE"]["rvac_exit_r"], 4.5)

    def test_ship_disconnect_draws_back_before_it_swings(self):
        import ast
        src = (REPO / "tools/blender/flight16_site.py").read_text(encoding="utf-8")
        keep = [n for n in ast.parse(src).body if (isinstance(n, ast.FunctionDef) and n.name == "qd_motion")
                or (isinstance(n, ast.Assign) and "QD_DRAW" in ast.unparse(n.targets[0]))]
        ns: dict = {}
        exec(compile(ast.Module(body=keep, type_ignores=[]), "site", "exec"), ns)
        move = [ns["qd_motion"](1.0 - k / 200) for k in range(201)]
        self.assertEqual(move[0], (0.0, 0.0))
        self.assertEqual(move[-1], (1.0, 1.0))
        self.assertEqual(move, sorted(move))
        self.assertTrue(all(back > 0.6 for back, swung in move if swung > 0.0))    # clear of the hull before it swings

    def test_blender_shots_and_export(self):
        for shot in ("engines", "booster_aft", "ship_engines", "ignition", "rise", "clear_tower", "booster_catch", "ship_catch"):
            self.assertIn(f'"{shot}": shot_{shot}', self.BLENDER)
        self.assertIn("export_yup=True", self.BLENDER)
        importer = (REPO / "tools/unreal/import_vehicles.py").read_text(encoding="utf-8")
        self.assertIn('"ExternalMedia" / "blender"', importer)
        self.assertIn("source_for(src, target)", importer)

    def test_liftoff_film(self):
        ns = self._blender_funcs()
        h = ns["liftoff_height"]
        self.assertEqual(h(1.0), 0.0)
        clear_s = next(t / 10 for t in range(0, 200) if h(t / 10) >= 145.0)
        self.assertTrue(8.0 <= clear_s - ns["LIFTOFF_S"] <= 9.0)    # clears the tower about 8 s after liftoff
        shots = ns["FILM_SHOTS"]
        sys.path.insert(0, str(REPO / "tools" / "blender"))
        import finish_stills
        self.assertEqual(tuple(s[0] for s in shots), finish_stills.FILM_ORDER)
        for (_, t0, t1, *_rest) in shots:
            self.assertLess(t0, t1)

    def test_finish_grade(self):
        sys.path.insert(0, str(REPO / "tools" / "blender"))
        try:
            import numpy as np
        except ImportError:
            self.skipTest("numpy not installed")
        import finish_stills
        grey = np.full((2, 2, 3), 128, np.uint8)
        self.assertTrue(np.all(np.abs(finish_stills.grade(grey, 1.2, 1.3).astype(int) - 128) <= 1))
        red = np.zeros((1, 1, 3), np.uint8)
        red[..., 0] = 200
        out = finish_stills.grade(red, 1.0, 1.5)
        self.assertGreaterEqual(int(out[0, 0, 0]), 200)


class TestFlight16Film(unittest.TestCase):
    """The Blender film of Flight 16: engine counts through the flight, telemetry, the overlay."""

    SRC = (REPO / "tools/blender/flight16_film.py").read_text(encoding="utf-8")

    def _ns(self) -> dict:
        import ast
        tree = ast.parse(self.SRC)
        names = {"lerp_keys", "booster_engines_lit", "ship_engines_lit", "liftoff_height", "fin_spots",
                 "catch_base_z", "ship_catch_base_z", "arm_closure", "plasma_heat", "flip_tilt_deg", "glide",
                 "rail_sink", "settle", "fin_twist", "flap_fold"}
        keep = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
        keep = [n for n in tree.body if isinstance(n, ast.Assign) and any(
            getattr(t, "id", "").isupper() and getattr(t, "id", "") not in ("MOUNT_H", "TOWER", "BOOSTER_H", "SHOT_BUILDERS", "EXPOSURE", "SHOTS_T0")
            for t in n.targets)] + keep
        ns: dict = {"math": math, "MOUNT_H": 20.0, "BOOSTER_H": 72.0, "TOWER": {"h": 145.0, "w": 12.2, "pos": (0.0, 28.0)}}
        exec(compile(ast.Module(body=keep, type_ignores=[]), "flight16_film", "exec"), ns)
        return ns

    def test_engine_counts_through_the_flight(self):
        ns = self._ns()
        b, s = ns["booster_engines_lit"], ns["ship_engines_lit"]
        self.assertEqual(b(ns["T_DELUGE"]), [])
        self.assertEqual(len(b(10.0)), 33)
        self.assertEqual(len(b(ns["T_STAGE_SEP"] + 1.0)), 3)          # hot staging on the centre engines
        self.assertEqual(len(b(ns["T_BOOSTBACK"][0] + 5.0)), 13)
        self.assertEqual(len(b(ns["T_LANDING_13"] + 1.0)), 13)       # landing burn: 13, then 5
        self.assertEqual(len(b(ns["T_LANDING_5"] + 1.0)), 5)
        self.assertEqual(b(ns["T_CATCH"] + 1.0), [])
        self.assertEqual(s(100.0), [])
        self.assertEqual(len(s(ns["T_STAGE_SEP"] + 2.0)), 6)
        self.assertEqual(s(ns["T_SECO"] + 1.0), [])
        self.assertEqual(s(ns["T_ORBIT_BURN"][0] + 1.0), [0])         # one sea-level Raptor pushes it into orbit
        self.assertEqual(s(ns["T_DOOR"]), [])                         # coasting in orbit, engines off
        self.assertEqual(len(s(ns["T_SHIP_LANDING_3"] + 1.0)), 3)
        self.assertEqual(len(s(ns["T_SHIP_LANDING_2"] + 1.0)), 2)
        self.assertEqual(s(ns["T_SHIP_CATCH"] + 1.0), [])

    def test_raptor_nozzles_are_bells_not_cones(self):
        import ast
        tree = ast.parse((REPO / "tools/blender/starship_scene.py").read_text(encoding="utf-8"))
        keep = [n for n in tree.body if (isinstance(n, ast.FunctionDef) and n.name == "bell_radius_at")
                or (isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "").startswith("BELL_"))]
        ns: dict = {}
        exec(compile(ast.Module(body=keep, type_ignores=[]), "bells", "exec"), ns)
        for vac in (False, True):
            rad = [ns["bell_radius_at"](k / 20, vac) for k in range(21)]
            self.assertEqual(rad[-1], 1.0)
            self.assertEqual(rad, sorted(rad))
            for k in range(3, 20):                                    # outside the straight line of a cone all the way down
                self.assertGreater(rad[k], rad[0] + (1.0 - rad[0]) * k / 20 + 0.01, (vac, k))
            self.assertLess(rad[20] - rad[17], 0.4 * (rad[5] - rad[2]))   # nearly straight walls at the exit

    def test_catch_lands_the_grid_fins_on_the_sleds(self):
        ns = self._ns()
        spots = ns["fin_spots"]()
        self.assertEqual(len(spots), 3)                                     # a V3 booster has three grid fins
        rail_x = ns["ARM_X"] - ns["ARM_HALF"]                               # the rails run on the inner chords
        for side in (-1, 1):
            # one fin on each side spans its arm's rail, so it lands on that arm's sled
            self.assertTrue(any(lo <= side * rail_x <= hi for (_, _, lo, hi) in spots), side)
            self.assertGreater(rail_x, ns["HULL_R"])                        # the arms clear the hull
        base = ns["catch_base_z"]()
        self.assertAlmostEqual(base + ns["FIN_LOW"], ns["ARM_Z"] + ns["RAIL_TOP"])  # fins rest on the sled tops
        self.assertGreater(base, ns["MOUNT_H"])                             # held clear above the mount
        t_catch = ns["T_CATCH"]
        self.assertEqual(ns["arm_closure"](t_catch - 6.0, t_catch), 0.0)
        self.assertEqual(ns["arm_closure"](t_catch - 2.5, t_catch), 1.0)  # shut before the fins arrive
        self.assertEqual(ns["arm_closure"](t_catch, t_catch), 1.0)

    def test_telemetry_and_shots(self):
        ns = self._ns()
        lk = ns["lerp_keys"]
        self.assertEqual(lk(ns["STACK_SPEED"], 18), 252)                # as on the broadcast at T+18
        self.assertAlmostEqual(lk(ns["STACK_ALT"], 18), 0.5)
        self.assertEqual(lk(ns["BOOSTER_SPEED"], ns["T_CATCH"]), 0)
        shots = ns["SHOTS"]
        names = [x[0] for x in shots]
        # The site from a drone, the pad from the flats, the water from above and below, then the clamps letting go.
        self.assertEqual(names[:14], ["site_road", "fuel_site", "fuel_frost", "fuel_topping", "pad_drone", "pad_wide", "deluge_top", "deluge",
                                      "liftoff_wide", "ship_qd", "release", "rise_below", "arm_away", "clear_tower"])
        self.assertEqual(names[names.index("hot_staging") + 1], "ship_ascent")
        # Ram (Dec 25): the booster slides down through the atmosphere before its landing burn.
        self.assertEqual(names[names.index("boostback") + 1:names.index("catch")],
                         ["booster_fall", "fin_steer", "fin_air", "booster_glide", "landing_burn"])
        # Ram (Dec 26): after the booster catch the ship burns into orbit, then opens its door and deploys.
        self.assertEqual(names[names.index("catch") + 1:names.index("deorbit_burn")], ["booster_rails", "stand_lower", "stand_touch", "stand_away", "return_road",
                                                                                          "return_home", "orbit_burn", "ship_orbit", "pez_deploy", "sat_unfold"])
        # After the deploy the ship comes home: deorbit burn, re-entry, the flip, landing burn, catch.
        ret = ["deorbit_burn", "reentry", "reentry_flapcam", "flap_steer", "ship_flip", "ship_landing", "ship_catch", "ship_rails"]
        self.assertEqual(names[-len(ret):], ret)
        self.assertLess(names.index("pez_deploy"), names.index("deorbit_burn"))
        self.assertEqual(names[-1], "ship_rails")
        starts = [a for (_, a, _) in shots]
        self.assertEqual(starts, sorted(starts))                        # the shots follow mission time
        for (_, a, b) in shots:
            self.assertLess(a, b)
        for name, _, _ in shots:
            self.assertIn(f'"{name}": shot_{name}', self.SRC)
        self.assertIn("build_ship_plume", self.SRC)
        self.assertNotIn("ss.build_plume((0, 0, 0), eng, ship_len", self.SRC)

    def test_v4_notes_pins_plumes_and_moving_earth(self):
        """Ram's v4 notes (Dec 24, 2026): small catch pins, wide plumes in thin air, a background that moves."""
        import importlib.util
        ns = self._ns()
        scene = (REPO / "tools/blender/starship_scene.py").read_text(encoding="utf-8")
        out, high = (float(v) for v in re.search(r"^PIN_OUT, PIN_H, PIN_W = ([\d.]+), ([\d.]+)", scene, re.M).groups())
        self.assertLess(out, 0.45)                                      # nubs, not beams
        self.assertLess(high, 0.6)
        inner = ns["SHIP_ARM_X"] - ns["ARM_HALF"] - 0.55                # inner face of the 1.1 m wide catch sled
        self.assertGreaterEqual(inner, ns["HULL_R"])                    # clear of the hull
        self.assertGreater(ns["HULL_R"] + out - inner, 0.15)            # and still under the pin
        spec = importlib.util.spec_from_file_location("ex", REPO / "tools/blender/flight16_exhaust.py")
        ex = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ex)
        self.assertLess(ex.column_radius(60.0), 1.5 * ns["HULL_R"])     # at sea level: about the hull's width
        self.assertGreater(ex.bell_radius(60.0, 4.6, ns["BELL"]["booster"][0]), 6 * ns["HULL_R"])   # in thin air: huge
        self.assertGreater(ex.bell_radius(60.0, 4.6, ns["BELL"]["ship"][0]), 5 * ns["HULL_R"])
        for shot in ("ascent", "hot_staging", "ship_ascent", "boostback"):
            body = self.SRC[self.SRC.index(f"def shot_{shot}("):]
            self.assertIn("sky.fly_over(", body[:body.index("return pose")])
        self.assertEqual(ns["T_STAGE_SEP"], 140.0)                      # as on the broadcast's clock

    def test_fuel_loading_matches_the_webcast_panel(self):
        """Ram's notes (Dec 25, 2026): the tanks fill before the deluge, with the percentages on the left."""
        import importlib.util
        spec = importlib.util.spec_from_file_location("fuel", REPO / "tools/blender/flight16_fuel.py")
        fuel = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(fuel)
        read = {-948: (0.745, 0.775, 0.577, 0.585), -318: (0.982, 0.989, 0.919, 0.923), -203: (0.983, 0.989, 0.977, 0.980)}
        for t, want in read.items():                                    # read off SpaceX's screen
            got = fuel.fill(t)
            for tank, v in zip(("ship_ch4", "ship_lox", "booster_ch4", "booster_lox"), want):
                self.assertAlmostEqual(got[tank], v, places=3)
        self.assertEqual(set(fuel.fill(-3000).values()), {0.0})
        for tank, (outer, _) in fuel.TANKS.items():
            hs = [fuel.level(tank, k / 20) for k in range(21)]
            self.assertEqual(hs, sorted(hs))                            # a fuller tank stands higher
            self.assertLessEqual(hs[-1], outer[-1][1] + 1e-6)
        ns = self._ns()
        self.assertEqual([s[0] for s in ns["SHOTS"][1:4]], ["fuel_site", "fuel_frost", "fuel_topping"])
        self.assertLess(ns["SHOTS"][3][2], ns["T_DELUGE"])              # loaded before the water starts
        self.assertNotIn("see_through", self.SRC)                       # the vehicles stay solid: the panel shows the fill
        for name in ns["FUEL_SHOTS"]:
            self.assertGreater(ns["PACE"][name], 10.0)                  # half an hour of loading, sped up
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("pillow not installed")
        sys.path.insert(0, str(REPO / "tools" / "blender"))
        import flight16_finish as ff
        frame = Image.new("RGB", (960, 540), (120, 120, 120))
        out = ff.overlay(frame, {"t": -900.0, "fuel": fuel.fill(-900)})
        self.assertNotEqual(out.getpixel((40, 300)), (120, 120, 120))   # the panel stands on the left
        self.assertEqual(out.getpixel((700, 500)), (120, 120, 120))     # and leaves the rest of the picture alone

    def test_far_side_of_highway_4(self):
        """Ram's notes (Dec 30, 2026): the road, Starhopper, the air separation unit and the walls, off RGV's plan."""
        import ast
        import math as mt
        src = (REPO / "tools/blender/flight16_highway.py").read_text(encoding="utf-8")
        ns = {"math": mt}
        for node in ast.parse(src).body:
            if isinstance(node, ast.Assign) or (isinstance(node, ast.FunctionDef) and node.name == "along"):
                exec(compile(ast.Module([node], []), "highway", "exec"), ns)
        along, wall, road = ns["along"], ns["WALL"], ns["ROAD"]
        for x in range(-90, 430, 20):                                   # the wall stays clear of the asphalt
            self.assertGreater(along(road, x) - along(wall, x), ns["ROAD_HALF"] + 2.0)
        hx, hy = ns["HOPPER"]
        self.assertGreater(hy - along(road, hx), ns["ROAD_HALF"] + 9.0)  # Starhopper is across the road
        self.assertGreater(ns["ASU_AT"][1], along(road, ns["ASU_AT"][0]) + 20.0)
        self.assertAlmostEqual(ns["COLD_BOX_H"], 159 * 0.3048, delta=0.3)
        film = self.SRC
        self.assertIn("highway.build(APRON_Z, TOWER, CROWN_H)", film)
        # The coast's pattern is taken at one height, so the raised ground by the pad has no seam against the wide sheet.
        sky = (REPO / "tools/blender/flight16_sky.py").read_text(encoding="utf-8")
        coast = sky[sky.index("def mat_coast("):]
        self.assertIn("ShaderNodeCombineXYZ\", X=x, Y=y, Z=z)", coast[:coast.index("return m")])
        self.assertIn("taper=420.0", (REPO / "tools/blender/flight16_highway.py").read_text(encoding="utf-8"))

    def test_trench_steam_goes_wide_before_it_climbs(self):
        """Ram's note (Dec 30, 2026): fire and steam race out wide from the trench first, and only then rise, slowly."""
        import importlib.util
        spec = importlib.util.spec_from_file_location("ex", REPO / "tools/blender/flight16_exhaust.py")
        ex = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ex)
        bank = ex.Billows(lambda p: p, 0.0)

        def size(t):
            puffs = bank.at(t)
            return max(abs(p[0]) + p[3] for p in puffs), max(p[2] + p[5] for p in puffs)

        wide, high = size(-1.0)
        self.assertGreater(wide, 100.0)
        self.assertLess(high, 0.45 * wide)
        later_wide, later_high = size(6.0)
        self.assertGreater(later_high, 2.0 * high)                      # it climbs
        self.assertGreater(later_wide, later_high)                      # and stays wider than it is tall

    def test_fueling_fog_and_catch_fittings(self):
        """Ram's notes (Dec 30, 2026): the fog covers the site, and the ship's catch points are tiled ramps over a groove."""
        self.assertEqual(self.SRC.count("loading_fog("), 4)             # its definition and the three loading shots
        cloud = (REPO / "tools/blender/flight16_cloud.py").read_text(encoding="utf-8")
        for part in ("class FogBank", "def fog_shape", "def light(self, dens)", "crease"):
            self.assertIn(part, cloud)
        # Ram (Dec 30): it stays close to the land, well below the booster's 72 m, all over the site.
        tall, more = (float(q) for q in re.search(r"tall = ([\d.]+) \+ ([\d.]+) \* np\.exp", cloud).groups())
        low, swell = (float(q) for q in re.search(r"h = h \* \(([\d.]+) \+ ([\d.]+) \* big\)", cloud).groups())
        self.assertLess((tall + more) * (low + swell), 25.0)
        scene = (REPO / "tools/blender/starship_scene.py").read_text(encoding="utf-8")
        for part in ("def catch_fitting(", "def _curved_tile("):
            self.assertIn(part, scene)

    def test_air_rushes_through_the_grid_fin(self):
        """Ram's note (Dec 30, 2026): close up, the air comes through the fin's holes and swings aside as the fin turns."""
        try:
            import numpy as np
        except ImportError:
            self.skipTest("numpy not installed")
        import importlib.util
        import sys
        folder = str(REPO / "tools/blender")
        sys.path.insert(0, folder)
        try:
            spec = importlib.util.spec_from_file_location("fin_air", REPO / "tools/blender/flight16_air.py")
            air = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(air)
        finally:
            sys.path.remove(folder)
        scene = (REPO / "tools/blender/starship_scene.py").read_text(encoding="utf-8")
        fin = eval(re.search(r"^GRID_FIN = (dict\(.*?\)|\{.*?\})", scene, re.M | re.S).group(1))
        u, v = np.meshgrid(np.arange(-0.4, fin["span"] + 1.2, 0.05), np.arange(-fin["w"] / 2 - 2.0, fin["w"] / 2 + 2.0, 0.05), indexing="ij")

        def layer(h, deg):
            return sum(air.air(u, v, np.full_like(u, h), s, deg, fin) for s in np.arange(0.0, 2.0, 0.1))

        near = layer(0.6, 0.0)
        pitch, mid = fin["cell"] / math.sqrt(2.0), (0.30 + fin["span"]) / 2
        a, b = (u - v - mid) / pitch, (u + v - mid) / pitch
        off = np.maximum(np.abs(a - np.floor(a) - 0.5), np.abs(b - np.floor(b) - 0.5))
        lattice = (u > 1.0) & (u < fin["span"] - 1.0) & (np.abs(v) < fin["w"] / 4)
        self.assertGreater(near[lattice & (off < 0.15)].mean(), 4 * near[lattice & (off > 0.42)].mean())  # holes, not webs
        self.assertLess(layer(3.0, 0.0)[np.abs(v) > fin["w"] / 2 + 1.0].max(), 0.2)
        across = [float((layer(3.0, d) * v).sum() / layer(3.0, d).sum()) for d in (-14.0, 14.0)]
        self.assertGreater(across[0], 0.2)                              # thrown one way, then the other
        self.assertLess(across[1], -0.2)

    def test_launch_site_follows_the_pad_2_video(self):
        """Ram's Pad 2 video (Dec 25, 2026): tower corner-on, clamps and disconnects that let go, farms, real deluge."""
        ns = self._ns()
        site = (REPO / "tools/blender/flight16_site.py").read_text(encoding="utf-8")
        for name in ("build_tower", "build_arms", "build_ship_qd", "build_mount_top", "release", "build_farms", "class Deluge"):
            self.assertIn(name if name.startswith("class") else f"def {name}(", site)
        self.assertRegex(site, r"YAW = math.radians\(45")
        self.assertAlmostEqual(math.degrees(ns["TRENCH_ANG"]), -45.0)    # the trench is parallel with a tower face
        self.assertLess(ns["T_DELUGE"], ns["T_RING"])                    # water leaves the trench before the deck's ring
        self.assertLess(ns["T_RING"], ns["T_IGNITION"])
        self.assertLess(ns["T_ARM_AWAY"], 0.0)                           # the ship's plate lets go before liftoff
        self.assertGreater(ns["ARM_SWING"][0], 0.0)                      # and its arm swings once the ship has gone by
        lift = self.SRC[self.SRC.index("def _liftoff("):]
        self.assertIn("let_go(pad, t)", lift[:lift.index("return pose")])
        for shot in ("release", "rise_below", "clear_tower"):
            body = self.SRC[self.SRC.index(f"def shot_{shot}("):]
            self.assertIn("let_go(pad, t)", body[:body.index("return pose")])

    def test_steering_and_cushioned_catch(self):
        """Ram's round 7 (Dec 28, 2026): grid fins and flaps that steer, landing rails that cushion both catches."""
        ns = self._ns()
        sink, settle = ns["rail_sink"], ns["settle"]
        self.assertEqual(sink(-1.0), 0.0)
        self.assertGreater(sink(0.5), 0.2)                              # the rails give under the load
        self.assertAlmostEqual(sink(6.0), ns["RAIL_TRAVEL"], places=2)  # and hold
        self.assertLess(max(sink(k / 20) for k in range(120)), 1.4 * ns["RAIL_TRAVEL"])
        tc = 100.0
        self.assertGreater(settle(tc - 1.0, tc), 0.0)
        self.assertAlmostEqual(settle(tc - 1e-4, tc), settle(tc + 1e-4, tc), places=2)
        self.assertAlmostEqual((settle(tc + 0.01, tc) - settle(tc, tc)) / 0.01, -ns["TOUCH_SPEED"], delta=0.1)  # no jolt
        twist = [ns["fin_twist"](k / 10) for k in range(100)]
        for i in range(3):
            self.assertGreater(max(v[i] for v in twist), 5.0)
            self.assertLess(min(v[i] for v in twist), -5.0)
            self.assertLess(max(abs(v[i]) for v in twist), 30.0)
        t = ns["T_FLIP"]
        fwd, aft = ns["flap_fold"](t - 50.0)
        self.assertNotEqual(fwd[0], fwd[1])                             # each side moves on its own
        folds = [a for k in range(400) for pair in ns["flap_fold"](t - 60.0 + k / 5) for a in pair]
        self.assertGreaterEqual(min(folds), 0.0)
        self.assertLessEqual(max(folds), 90.0)
        fwd, aft = ns["flap_fold"](t + 1.0)
        self.assertLess(fwd[0], aft[0])                                 # nose up: forward pair out, aft pair folded
        self.assertEqual(ns["flap_fold"](ns["T_SHIP_CATCH"])[0], (ns["SHIP_FWD_FOLD"],) * 2)

    def test_ship_return_deorbit_reentry_flip(self):
        ns = self._ns()
        s, heat, tilt = ns["ship_engines_lit"], ns["plasma_heat"], ns["flip_tilt_deg"]
        d0, d1 = ns["T_DEORBIT"]
        self.assertEqual(s(d0 - 1.0), [])                               # coasting after the deploy
        self.assertEqual(s(d0 + 1.0), [0])                              # deorbit burn on one Raptor, as on Flight 16
        self.assertEqual(s(d1 + 1.0), [])
        self.assertLess(ns["T_DEPLOY"], d0)
        self.assertLess(d1, ns["T_ENTRY"])
        a, peak, b = ns["T_PLASMA"]
        self.assertLessEqual(ns["T_ENTRY"], a)
        self.assertEqual(heat(a - 1.0), 0.0)
        self.assertAlmostEqual(heat(peak), 1.0)
        self.assertEqual(heat(b + 1.0), 0.0)
        self.assertLess(b, ns["T_FLIP"])                                # the glow is gone before the flip
        self.assertEqual(tilt(ns["T_FLIP"] - 1.0), ns["BELLY_TILT_DEG"])  # falling on its belly
        self.assertEqual(tilt(ns["T_FLIP"] + ns["FLIP_TAKES"] + 0.1), 0.0)   # upright for the landing burn
        self.assertLessEqual(ns["T_FLIP"], ns["T_SHIP_LANDING_3"])
        self.assertLess(ns["T_SHIP_LANDING_3"], ns["T_FLIP"] + ns["FLIP_TAKES"])  # engines relight during the flip
        lk = ns["lerp_keys"]
        self.assertGreater(lk(ns["SHIP_SPEED"], peak), 15000)          # still hypersonic at peak heating
        self.assertLess(lk(ns["SHIP_SPEED"], ns["T_FLIP"]), 400)       # belly-flop speed before the flip
        self.assertAlmostEqual(lk(ns["SHIP_ALT"], d0), 275)

    def test_plasma_module(self):
        src = (REPO / "tools/blender/flight16_plasma.py").read_text(encoding="utf-8")
        for name in ("def build_plasma", "def set_plasma", "def flow_dir", "ENTRY_AOA_DEG"):
            self.assertIn(name, src)
        self.assertIn("plasma.build_plasma", self.SRC)
        self.assertIn("plasma.set_plasma", self.SRC)
        sys.path.insert(0, str(REPO / "tools" / "blender"))
        try:
            import PIL  # noqa: F401
        except ImportError:
            self.skipTest("pillow not installed")
        import flight16_finish as ff
        names = [n for _, n in ff.MILESTONES]
        for n in ("DEORBIT BURN", "ENTRY", "LANDING FLIP"):
            self.assertIn(n, names)
        times = [t for t, _ in ff.MILESTONES]
        self.assertEqual(times, sorted(times))

    def test_ship_catch_lands_the_pins_on_the_rails(self):
        ns = self._ns()
        base = ns["ship_catch_base_z"]()
        self.assertAlmostEqual(base + ns["SHIP_PIN_Z"], ns["ARM_Z"] + ns["RAIL_TOP"])
        self.assertGreater(base, ns["MOUNT_H"])
        # The forward flaps start above the pins, so with the pins on the rails the flaps stand clear over the arms.
        scene = (REPO / "tools/blender/starship_scene.py").read_text(encoding="utf-8")
        flap = float(re.search(r"^FWD_FLAP_Z = \(([\d.]+),", scene, re.M).group(1))
        self.assertGreater(base + flap, ns["ARM_Z"] + ns["RAIL_TOP"] + 1.0)
        # The way home ends hanging still on the rails, upright, and never rises on the way down.
        g, t_catch = ns["glide"], ns["T_SHIP_CATCH"]
        hs = [g(ns["RETURN_ABOVE"], t_catch - 24 + 0.25 * k) for k in range(97)]
        self.assertEqual(hs, sorted(hs, reverse=True))
        self.assertEqual(hs[-1], 0)
        self.assertEqual(ns["flip_tilt_deg"](t_catch), 0.0)
        self.assertEqual(g(ns["RETURN_Y"], t_catch), 0)
        self.assertEqual(ns["arm_closure"](t_catch - 6.0, t_catch), 0.0)
        self.assertEqual(ns["arm_closure"](t_catch, t_catch), 1.0)

    def test_v3_shot_fixes(self):
        """Ram's v3 test-frame notes (Dec 24, 2026): one continuous plasma glow, no stray part by the nose, an open
        mount ring above the deluge."""
        plasma_src = (REPO / "tools/blender/flight16_plasma.py").read_text(encoding="utf-8")
        self.assertNotIn("def _puff", plasma_src)                      # no separate blobs or trail puffs
        self.assertIn("def _envelope", plasma_src)
        ss_src = (REPO / "tools/blender/starship_scene.py").read_text(encoding="utf-8")
        ns = self._ns()
        pin = float(re.search(r"^SHIP_PIN_Z = ([\d.]+)", ss_src, re.M).group(1))
        self.assertEqual(ns["SHIP_PIN_Z"], pin)                        # the film hangs the ship where the pins are built
        ring = self.SRC[self.SRC.index("lip = mtop - 0.3"):self.SRC.index("# The flame bucket: pipes side by side")]
        self.assertNotIn("cap_bottom=True", ring)                       # no discs across the opening
        self.assertNotIn("cap_top=True", ring)

    def test_ship_plume_is_six_jets_narrower_than_the_booster_column(self):
        src = (REPO / "tools/blender/starship_scene.py").read_text(encoding="utf-8")
        self.assertIn("def build_ship_plume", src)
        self.assertIn("def ship_plume_metrics", src)
        # Six RVac/SL jets: outer vacuum bells at 3.1 m plus a 1.12 m vacuum bloom stay inside the 9 m hull.
        cluster_d = 2.0 * (3.1 + 1.12)
        self.assertLess(cluster_d, 9.0)                                # inside the ship's own diameter
        booster_end_d = 2.0 * (3.85 + 0.7) * 3.1                        # current booster envelope at the far end
        self.assertLess(cluster_d, booster_end_d * 0.5)                # clearly smaller than the booster column
        self.assertIn("ShipPlumeVolume", src)
        self.assertIn("ShipPlumeJet", src)
        self.assertIn("min(length, 22.0)", src)

    def test_pez_door_dispenser_and_starlink_are_built_in_code(self):
        src = (REPO / "tools/blender/flight16_pez.py").read_text(encoding="utf-8")
        self.assertIn("def attach_payload_hardware", src)
        self.assertIn("def open_up_ship", src)
        self.assertIn("def build_door", src)
        self.assertIn("def build_bay", src)
        self.assertIn("def sat_deployed", src)
        self.assertIn("N_STACK = 24", src)
        self.assertIn("ASSUMED", src)
        self.assertIn("7.0 m", src)
        self.assertIn("6.6", src)
        self.assertNotIn("PLACEHOLDER", src)
        self.assertNotIn(".blend", src)
        film = self.SRC
        self.assertIn("pez.attach_payload_hardware", film)
        self.assertIn("pez.pose_deployed_sats", film)
        self.assertIn("pez.light_black_sky", film)
        self.assertNotIn("N_PLACEHOLDER_SATS", film)

    def test_starlink_deploy_goes_out_in_a_line(self):
        """All 24 leave one after another and drift apart in a train at a steady speed; nobody overlaps."""
        import ast
        src = (REPO / "tools/blender/flight16_pez.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        want = {"deploy_state", "stack_drop", "deploy_duration"}
        keep = [n for n in tree.body if isinstance(n, ast.Assign) and any(
            getattr(t, "id", "") in ("DEPLOY", "N_STACK", "TRACK_Z", "SAT") for t in n.targets)]
        keep += [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in want]
        import random as _random
        ns: dict = {"math": math, "random": _random}
        exec(compile(ast.Module(body=keep, type_ignores=[]), "flight16_pez", "exec"), ns)
        n, gap = ns["N_STACK"], ns["DEPLOY"]["gap"]
        self.assertEqual(n, 24)
        t_end = ns["deploy_duration"]()
        shots = dict((x[0], (x[1], x[2])) for x in self._ns()["SHOTS"])
        t_dep = self._ns()["T_DEPLOY"]
        self.assertLessEqual(t_dep + t_end, shots["pez_deploy"][1])      # the whole line is out before the cut
        for t in (t_dep + 3.0, t_dep + 10.0, t_end + t_dep):
            out = [ns["deploy_state"](i, t, t_dep) for i in range(n)]
            locs = [s[1] for s in out if s[0]]
            for a, b in zip(locs, locs[1:]):                          # the earlier one is always further out
                self.assertLess(a[0], b[0])
                self.assertGreater(b[0] - a[0], ns["SAT"]["d"] + 1.0)  # clear gap: they never merge
        self.assertTrue(all(ns["deploy_state"](i, t_dep + t_end, t_dep)[0] for i in range(n)))  # all 24 out
        for i in range(n):                                             # folded, steady speed, on one straight line
            a, b, c = (ns["deploy_state"](i, t_dep + t_end + dt, t_dep) for dt in (0.0, 1.0, 2.0))
            self.assertEqual(c[3], 0.0)
            self.assertAlmostEqual(a[1][0] - b[1][0], ns["DEPLOY"]["speed"])   # never stops, never slows
            self.assertAlmostEqual(b[1][0] - c[1][0], ns["DEPLOY"]["speed"])
            self.assertLess(abs(a[1][1]), 0.5)
        # The stack steps down a satellite before the next release, so each one leaves through the slot.
        for j in range(n - 1):
            self.assertAlmostEqual(ns["stack_drop"](t_dep + (j + 1) * gap - 1e-6, t_dep, n), j + 1, places=3)

    def test_overlay_draws(self):
        sys.path.insert(0, str(REPO / "tools" / "blender"))
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("pillow not installed")
        import flight16_finish as ff
        self.assertEqual(ff.clock(-3.0), "T- 00:00:03")
        self.assertEqual(ff.clock(386.0), "T+ 00:06:26")
        self.assertEqual(ff.clock(5460.0), "T+ 01:31:00")
        self.assertIn("PAYLOAD DEPLOY", [n for _, n in ff.MILESTONES])
        self.assertIn("SHIP LANDING", [n for _, n in ff.MILESTONES])
        self.assertEqual(len(ff.booster_layout()), 33)
        img = Image.new("RGB", (640, 360), (40, 60, 90))
        out = ff.overlay(img, {"t": 161.0, "booster_lit": [0, 1, 2], "ship_lit": list(range(6)),
                               "booster_speed": 5650, "booster_alt": 68.4, "ship_speed": 5760, "ship_alt": 68.6})
        self.assertEqual(out.size, (640, 360))
        self.assertNotEqual(out.getpixel((320, 340)), (40, 60, 90))     # the band and clock are drawn
