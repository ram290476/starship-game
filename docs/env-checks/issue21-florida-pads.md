# Issue #21 - Florida Starship Pads Verification Report (LC-39A, SLC-37, LC-39B)

- **Verified date:** 2026-12-18
- **CRS:** `EPSG:32617` (UTM Zone 17N)
- **Terrain sources:** USGS 3DEP 1 m lidar (public domain), USGS/USDA NAIP Plus (public domain), NOAA NGS CUSP `N25W085` Atlantic shoreline (public domain), OpenStreetMap (ODbL 1.0). No Google 3D Tiles; Cesium remains disabled.

## Acceptance Criteria Summary

| ID | Criterion | Measured | Target | Result |
|---|---|---|---|---|
| AC1 | LC-39A Tower 1 (OSM 144.5 m, Tower 2 variant) | 144.5 m lattice + crown=157.43 m (14268 tris) | 144.5 m T2 kit | **PASS** |
| AC2 | LC-39A flame trench, Falcon pad/FSS, tanks & LZ from OSM | Trench way/1445875982, Falcon way/568771622 + FSS 100m, 7 horizontal tanks + 3 spheres, LZ way/1293327549 | OSM + explicit assumption note | **PASS** |
| AC3 | SLC-37A tower & trench from OSM; 37B assumption; dated labels | 37A tower way/1533416748 (144.5m, construction) + trench way/1533416750; 37B=assumption; 2026-12-18 | OSM 37A + 37B assumption | **PASS** |
| AC4 | LC-39B NASA SLS pad, no Starship tower, HYPOTHETICAL banner | tower=null, hypothetical=true, 3x183m lightning towers, 88m SSWS, flame diverter | SLS pad + HYPOTHETICAL | **PASS** |
| AC5 | Florida terrain widened to 4033x4033 from 3DEP/NAIP/NOAA/OSM | lc39a, slc37, lc39b all 4033x4033 @ 1m/px, EPSG:32617, Cesium off | 4033x4033 free gov/OSM | **PASS** |
| AC6 | P2 terrain alignment tolerances met for every Florida site | lc39a: GCP RMS=2.2m, CUSP=0.96m, padZ=0.053m; slc37: GCP RMS=1.57m, CUSP=0.51m, padZ=0.017m; lc39b: GCP RMS=1.44m, CUSP=1.17m, padZ=0.022m | All P2 tolerances | **PASS** |
| AC7 | Atlantic shoreline, dunes, lagoons & KSC/CCSFS roads verified | LC-39A roads=8, SLC-37=10, LC-39B=8; NOAA CUSP <= 10m | Matches real geography | **PASS** |

## Florida Kit Meshes (Reusing Starbase Kit)

| Kit Part | Triangles | Bounds Min (m) | Bounds Max (m) | Provenance |
|---|---:|---|---|---|
| `SM_Tower_LC39A` | 14268 | [-8.45, -7.55, -0.09] | [35.7, 7.55, 157.43] | Starbase Tower 2 kit @ 144.5 m (OSM `way/1445875980`) |
| `SM_Tower_SLC37A` | 13792 | [-10.23, -7.55, -0.09] | [35.7, 7.55, 158.88] | Starbase Tower 2 kit @ 144.5 m, construction state (OSM `way/1533416748`, Dec 18, 2026) |
| `SM_Pad_LC39A_Starship` | 8576 | [-734.61, -493.36, -0.75] | [58.39, 302.76, 100.0] | Pad B OLM + OSM flame trench (`way/1445875982`), tank farm (`way/1496277651..1535462060`), Falcon pad/FSS (`way/568771622`, `way/569088673`), Landing Zone (`way/1293327549`) |
| `SM_Pad_SLC37_Starship` | 108 | [-10.56, -43.11, -0.7] | [60.34, 40.99, 9.0] | OSM flame trench (`way/1533416750`) + retaining wall (`way/1533416749`), construction state Dec 18, 2026 |
| `SM_Pad_LC39B_SLS` | 392 | [-150.87, -158.15, 0.0] | [126.18, 120.72, 183.0] | NASA SLS pad: hardstand (`way/1074042259`), flame diverter (`way/1218638444`), 3x 183 m lightning towers (`node/3281217398..3281217400`), 88 m SSWS (`node/8651215902`); NO Starship tower |

## Explicit Assumptions & Dated Status Labels (Re-checked Dec 18, 2026)

- **LC-39A tank farm:** Horizontal propellant tank cluster (`way/1496277651..1496277653`, `way/1535462057..1535462060`) and CH4/LOX spheres (`way/153125073`, `way/1242558083`, `way/153125071`) are placed from live OSM coordinates; unmapped subcooler/manifold details are explicitly labelled an **assumption**.
- **SLC-37A:** Tower (`way/1533416748`, `height=144.5`, `building=construction`) and flame trench (`way/1533416750`, `70.9x84.1 m`) are placed from live OSM and shown in construction state dated `2026-12-18`.
- **SLC-37B:** No public coordinates exist in OSM or FAA filings as of `2026-12-18`; SLC-37B placement and SLC-37 tank farm remain explicitly labelled **assumptions** (`verified: false`).
- **LC-39B:** Remains NASA's active SLS pad with **no Starship tower** (`tower: null`) and keeps `hypothetical: true` + `HYPOTHETICAL` banner in `Sites.json` and `StarshipHUD` / `StarshipGameMode`.

## Geography Verification (Atlantic Shoreline, Dunes, Lagoons & Roads)

- **LC39A:** Atlantic shoreline conditioned on 2300 rows (NOAA CUSP mean=0.96 m, max=2.06 m); elevation -0.914..15.627 m NAVD88; OSM beach/dune ways=7, wetland ways=98; named roads: Cape Road, Crawlerway, Pad A Bypass Road, Pad B Bypass Road, Pad B Road, Proposed LC-39C Crawlerway (Historical), Samuel C Phillips Parkway, Saturn Causeway; named waterbodies: Broadaxe Creek, Saturn Barge Channel, Stormwater Pond, Water flume.
- **SLC37:** Atlantic shoreline conditioned on 4027 rows (NOAA CUSP mean=0.51 m, max=1.72 m); elevation -1.006..10.106 m NAVD88; OSM beach/dune ways=1, wetland ways=0; named roads: Beach Road, Cape Road, Centaur Road, Freedom Road, Parol Road, Perimeter Road, Proposed LC-42 Road (Historical), Road A, Samuel C Phillips Parkway, Titan III Road; named waterbodies: Skimming Basin.
- **LC39B:** Atlantic shoreline conditioned on 2514 rows (NOAA CUSP mean=1.17 m, max=6.0 m); elevation -0.914..15.812 m NAVD88; OSM beach/dune ways=8, wetland ways=182; named roads: Cape Road, Crawlerway, Pad B Bypass Road, Pad B Road, Patrol Road, Proposed LC-39C Crawlerway (Historical), Proposed LC-39D Crawlerway (Historical), Samuel C Phillips Parkway; named waterbodies: 39B holding pond, 39B retention pond, Broadaxe Creek, LH2 burn pond, Water flume.
