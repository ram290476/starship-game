"""The Flight 16 film's backgrounds by phase of flight (tools/blender/flight16_sky.py), checked without Blender."""
from __future__ import annotations

import math
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools" / "blender"))

import flight16_sky as sky  # noqa: E402


class TestFlight16Sky(unittest.TestCase):
    def test_horizon_drops_and_limb_thins_with_altitude(self):
        self.assertAlmostEqual(math.degrees(sky.horizon_dip(68000)), 8.4, delta=0.2)
        self.assertAlmostEqual(math.degrees(sky.horizon_dip(275000)), 16.6, delta=0.3)
        prev = None
        for alt in (20e3, 35e3, 68e3, 90e3, 275e3):
            bright, band = sky.limb_widths(alt)
            self.assertLess(bright, band)
            if prev:
                self.assertLess(bright, prev)
            prev = bright
        # A thin bright line from orbit: under a degree.
        self.assertLess(math.degrees(sky.limb_widths(275e3)[0]), 1.0)

    def test_sky_goes_dark_by_the_stage_sep_altitude(self):
        self.assertAlmostEqual(sky.zenith_level(0.0), 1.0)
        self.assertGreater(sky.zenith_level(30e3), 0.01)          # still a navy sky at 30 km
        self.assertLess(sky.zenith_level(68e3), 1e-3)             # black at hot staging
        self.assertLess(sky.zenith_level(275e3), 1e-12)

    def test_sun_vector_matches_the_scene_lamp(self):
        # starship_scene.build_world points the lamp with rotation (90 - el, 0, az + 90); toward the sun is its -Z.
        for el, az in ((12.0, 40.0), (25.0, 120.0), (8.0, 260.0)):
            th, ph = math.radians(90 - el), math.radians(az + 90)
            lamp = (-math.sin(th) * math.sin(ph), math.sin(th) * math.cos(ph), -math.cos(th))   # R_z(ph) R_x(th) (0,0,-1)
            v = sky.sun_vector(el, az)
            for a, b in zip(v, lamp):
                self.assertAlmostEqual(a, -b, places=9)

    def test_phases(self):
        self.assertEqual(sky.phase_for(0.0), "pad")
        self.assertEqual(sky.phase_for(68000.0), "high")
        self.assertEqual(sky.phase_for(85000.0), "high")          # re-entry
        self.assertEqual(sky.phase_for(275000.0), "orbit")

    def test_booster_landing_uses_the_launch_sky(self):
        film = (REPO / "tools/blender/flight16_film.py").read_text(encoding="utf-8")
        self.assertIn("qd=1.0, sun=sky.PAD_SUN, clouds=False", film)
        self.assertIn("pad_set(closure=0.0, qd=0.0, sun=sky.PAD_SUN, released=True)", film)          # landing burn
        self.assertIn("sky.pad_world(*sky.PAD_SUN)", film)                          # booster catch
        self.assertIn("sky.altitude_world(", film)                                  # high_world
        self.assertIn("sky.mat_coast()", film)                                      # ground out to the horizon
        self.assertGreater(sky.PAD_SUN[0], 20.0)                                     # mid-afternoon, not golden hour
        self.assertNotIn("TEX_SKY\"][0]\n    ss.setp(sky, \"altitude\"", film)       # no flat plate under Nishita
        pez = (REPO / "tools/blender/flight16_pez.py").read_text(encoding="utf-8")
        self.assertIn("sky.altitude_world(alt, sun_from", pez)                      # orbit shots share it

    def test_coast_layout(self):
        self.assertTrue(200.0 < sky.SHORE_X < 1500.0)
        self.assertLess(sky.GULF_COAST_X, -20000.0)
        self.assertEqual(sky.PAD_SUN, (26.0, 227.0))              # 3:14 pm CST on Dec 21 at Starbase

    def test_deploy_background_is_black_sky_with_lit_satellites(self):
        # Ram's v2 note: the deploy's background is the black of the sky, Starship and the light from the satellites.
        self.assertEqual(sky.BLACK_SKY, (0.0, 0.0, 0.0))
        film = (REPO / "tools/blender/flight16_film.py").read_text(encoding="utf-8")
        deploy = film[film.index("def shot_pez_deploy"):film.index("def shot_ship_landing")]
        self.assertIn("pez.light_black_sky(", deploy)
        self.assertNotIn("light_orbit", deploy)                                    # no Earth or limb in frame
        self.assertIn("show_gateways=False", deploy)                               # no ground glows floating in black
        self.assertIn("pez.add_sat_beacons(hardware)", deploy)
        # Ram (Dec 23): no signal beams in the deploy, just the satellites and their glow.
        self.assertRegex(film, r"(?m)^GATEWAY_LINKS = False")
        self.assertIn("pez.pose_sat_beacons(", deploy)
        orbit = film[film.index("def shot_ship_orbit"):film.index("def shot_pez_deploy")]
        # Ram (Dec 25): the door opens against the same black sky as the deploy, so night doesn't fall between them.
        self.assertIn("pez.light_black_sky(", orbit)
        self.assertNotIn("light_orbit(", orbit)
        pez = (REPO / "tools/blender/flight16_pez.py").read_text(encoding="utf-8")
        self.assertIn("sky.black_sky_world(sun_from", pez)


if __name__ == "__main__":
    unittest.main()
