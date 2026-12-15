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
                if s["id"] == "illinois":
                    continue  # ten identical schematic pads; the matrix samples one
                self.assertIn(key, cases, f"{key} missing from test_flightcore.cpp")
                cx, cz, tower, catch = cases[key]
                self.assertAlmostEqual(cx, x, delta=1.0, msg=key)
                self.assertAlmostEqual(cz, z, delta=1.0, msg=key)
                self.assertEqual(tower, p["tower"] is not None, key)
                self.assertEqual(catch, bool(p.get("shipCatchSource")), key)
        self.assertIn("illinois/3", cases)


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
        self.assertEqual(t["size_px"], 2017)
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
        self.assertGreaterEqual(len(models), 2)
        for m in models:
            self.assertEqual(fetch_media.license_family(m["license"]), "CC BY")
            self.assertRegex(m["sketchfab_uid"], r"^[0-9a-f]{32}$")


if __name__ == "__main__":
    unittest.main()
