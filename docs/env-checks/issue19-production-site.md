# Starbase Production Site Verification Report (Issue #19)

**CRS:** `EPSG:32614` (WGS 84 / UTM Zone 14N) local metres from Pad A · **Tile:** `starbase_production` 4033x4033 @ 1 m/px · **Model:** `SM_ProductionSite_Starbase` (built by `tools/kit/build_kit.py`)

## Data Sources & Attribution

- **Elevation:** U.S. Geological Survey, 3D Elevation Program (3DEP) (Public domain).
- **Aerial Imagery:** USGS The National Map NAIP Plus / USDA FSA NAIP (Public domain).
- **Footprints:** © OpenStreetMap contributors, Open Database License (ODbL 1.0). Sanchez site relation/17099726 fetched from the Overpass API because it is not in the cached bbox extract.
- **Demolition status:** Wikipedia, SpaceX Starbase (High Bay / Mid Bay). SpaceX photos are local reference only and are not committed.

## Acceptance Criteria Summary

| # | Criterion | Measured | Limit | Status | Notes |
|---|---|---|---|---|---|
| C1 | OSM placement of Starfactory, Mega Bay 1/2, Sanchez site, support buildings (EPSG:32614) | 14 features, max stored-vs-OSM vertex error 0.008 m | all OSM IDs found; <= 0.05 m | **PASS** | OSM IDs read from terrain-cache/starbase_osm.json; relation/17099726 from Overpass extract (absent from cached bbox extract) |
| C2 | Extruded footprints & Sanchez perimeter vs OSM outlines (built GLB, EPSG:32614) | max 1.40 m over 11 footprints | <= 3.0 m | **PASS** | Symmetric boundary distance: model wall vertices -> OSM and OSM boundary samples -> model walls |
| C3 | Heights follow OSM tags or cited/flagged source; height=100 unit audit | 12/12 heights sourced or flagged; height=100 tags found: 2 (units = metres, value unverified) | all sourced or flagged; unit audit recorded | **PASS** | site GLB max Z 116.0 m (Gigabay 116 m) |
| C4 | High Bay and Mid Bay not modelled as standing (demolished per Wikipedia) | OSM features named High/Mid Bay: 0; kit builders/parts named High/Mid Bay: 0 | 0 and 0 | **PASS** | Wikipedia SpaceX_Starbase: Mid Bay demolished Aug 2023; High Bay demolition began Mar 2025 for Gigabay |
| C5 | Every production_site dimension carries a source or photo-measured/assumption flag | 35/35 entries | all | **PASS** | Facade detail limited to #41 reference-backed doors/pilasters/girts; rocket garden stands are game assumptions (unverified) |
| C6 | Production site covered by starbase_production tile; P2 elevation & NAIP tolerances | min tile margin 1348 m; mesh-vs-3DEP max dZ 0.020 m; #18 C4 PASS; #18 C6 PASS; #18 C7 PASS | margin > 0; dZ <= 0.5 m; #18 C4/C6/C7 PASS | **PASS** | Data/tile alignment in EPSG:32614. NOTE: UE places AProductionSiteProp via spherical LatLonToLocalM, 43.2 m from the UTM tile position (pre-existing frame difference shared with #41/#42/#43) |
| C6b | UE runtime placement of the production site on the EPSG:32614 extension tile | AProductionSiteProp spawn is 43.2 m from the UTM tile position of the Gigabay anchor | <= 3.0 m | **FAIL** | GAP: UE SiteData uses spherical LatLonToLocalM; the #42 rollout corridor and #43 camera path share that game frame, so fixing it needs a coordinated frame change |
| C7 | Free government data, OSM (ODbL), freely licensed media only; no media committed | 0 forbidden tracked files | 0 | **PASS** | USGS 3DEP, USGS/USDA NAIP Plus, OSM ODbL; SpaceX photos local reference only |

## C1 OSM Placement (EPSG:32614 local metres from Pad A)

| Feature | OSM | Found | OSM centroid (x, y) m | Centroid error m | Max vertex error m | Status |
|---|---|---|---|---|---|---|
| starfactory | `relation/20322867 (outer way/793507091)` | True | (-3200.86, 1008.48) | 0.001 | 0.007 | PASS |
| megabay1 | `way/984432804` | True | (-3378.83, 1121.99) | 0.001 | 0.007 | PASS |
| megabay2 | `way/1174313744` | True | (-3406.16, 1025.85) | 0.003 | 0.006 | PASS |
| gigabay | `way/1413320503` | True | (-3290.31, 1197.99) | 0.002 | 0.008 | PASS |
| sanchez_site | `relation/17099726 (outer ways 1244177196, 460948648, 1510419869)` | True | (-3581.34, 1381.19) | 0.000 | 0.007 | PASS |
| raptor_nest | `way/1265276294` | True | (-3400.18, 1144.37) | 0.000 | 0.007 | PASS |
| inventory_tent | `way/1174316205` | True | (-3439.53, 1332.28) | 0.000 | 0.007 | PASS |
| ground_fabrication | `way/1184373172` | True | (-3653.52, 1614.83) | 0.000 | 0.005 | PASS |
| sanchez_building_1240886756 | `way/1240886756` | True | (-3480.63, 1223.70) | 0.000 | 0.007 | PASS |
| sanchez_warehouse_1201582207 | `way/1201582207` | True | (-3592.91, 1400.49) | 0.000 | 0.005 | PASS |
| sanchez_warehouse_1201582208 | `way/1201582208` | True | (-3600.30, 1406.76) | 0.000 | 0.006 | PASS |
| s20 | `way/1270592420` | True | (-3560.96, 1177.01) | 0.000 | 0.008 | PASS |
| b12 | `way/1487066435` | True | (-3585.63, 1199.40) | 0.000 | 0.007 | PASS |
| hls_nosecone | `way/1249367958` | True | (-3482.13, 1148.09) | 0.000 | 0.007 | PASS |

## C2 Footprint Accuracy (built GLB walls vs OSM outlines)

| Feature | OSM | Model -> OSM max m | OSM -> model max m | Max deviation m | Status | Notes |
|---|---|---|---|---|---|---|
| starfactory | `relation/20322867 (outer way/793507091)` | 0.40 | 0.01 | 0.40 | PASS | 68 wall tris |
| megabay1 | `way/984432804` | 1.40 | 0.01 | 1.40 | PASS | 26 wall tris |
| megabay2 | `way/1174313744` | 1.40 | 0.01 | 1.40 | PASS | 28 wall tris |
| gigabay | `way/1413320503` | 0.85 | 0.01 | 0.85 | PASS | 314 wall tris |
| raptor_nest | `way/1265276294` | 0.01 | 0.01 | 0.01 | PASS | 8 wall tris |
| inventory_tent | `way/1174316205` | 0.00 | 0.01 | 0.01 | PASS | 8 wall tris |
| ground_fabrication | `way/1184373172` | 0.01 | 0.01 | 0.01 | PASS | 16 wall tris |
| sanchez_building_1240886756 | `way/1240886756` | 0.01 | 0.01 | 0.01 | PASS | 8 wall tris |
| sanchez_warehouse_1201582207 | `way/1201582207` | 0.01 | 0.01 | 0.01 | PASS | 8 wall tris |
| sanchez_warehouse_1201582208 | `way/1201582208` | 0.00 | 0.01 | 0.01 | PASS | 8 wall tris |
| sanchez_site_perimeter | `relation/17099726 (outer ways 1244177196, 460948648, 1510419869)` | 0.31 | 0.30 | 0.31 | PASS | curb trace of relation outer ring |
| rocket_garden_s20 | `way/1270592420` | 0.32 | - | 0.32 | PASS | display footprint incl. stand; informational |
| rocket_garden_b12 | `way/1487066435` | 0.32 | - | 0.32 | PASS | display footprint incl. stand; informational |
| rocket_garden_hls_nosecone | `way/1249367958` | 0.01 | - | 0.01 | PASS | display footprint incl. stand; informational |

## OSM Outlines vs NAIP Plus Edges (median perpendicular distance to strongest image gradient, sampled every 4 m, +-6 m search)

| Feature | OSM | Median offset m | Samples |
|---|---|---|---|
| starfactory | `relation/20322867 (outer way/793507091)` | 4.00 | 295 |
| megabay1 | `way/984432804` | 3.50 | 43 |
| megabay2 | `way/1174313744` | 3.00 | 41 |
| gigabay | `way/1413320503` | 3.00 | 118 |
| raptor_nest | `way/1265276294` | 4.00 | 33 |
| inventory_tent | `way/1174316205` | 3.50 | 78 |
| ground_fabrication | `way/1184373172` | 3.50 | 48 |
| sanchez_building_1240886756 | `way/1240886756` | 1.75 | 16 |
| sanchez_warehouse_1201582207 | `way/1201582207` | 0.25 | 4 |
| sanchez_warehouse_1201582208 | `way/1201582208` | 3.50 | 10 |

NAIP edge detection is noisy where roofs cast shadows or buildings share walls (Gigabay/Starfactory/Mega Bay joins), so it is reported as supporting evidence; the footprint tolerance is measured against the OSM outlines, which #18 aligned to NAIP within 3.0 m (GCP-11/12).

## C3 Heights & OSM height=100 Unit Audit

| Feature | OSM | OSM height tag | Model height m | Verified | Provenance OK | Note |
|---|---|---|---|---|---|---|
| megabay1 | `way/984432804` | 100 | 100.0 | False | True | height=100 audit: no unit suffix; OSM default metres; 100 ft=30.48 m shorter than the vehicles stacked inside; treated as 100 m; value unverified=False |
| megabay2 | `way/1174313744` | 100 | 100.0 | False | True | height=100 audit: no unit suffix; OSM default metres; 100 ft=30.48 m shorter than the vehicles stacked inside; treated as 100 m; value unverified=False |
| starfactory | `relation/20322867 (outer way/793507091)` | 16.3 | 16.3 | True | True | OSM tag, metres (OSM default) |
| gigabay | `way/1413320503` | 116 | 116.0 | True | True | OSM tag, metres (OSM default) |
| raptor_nest | `way/1265276294` | 15.8 | 15.8 | True | True | OSM tag, metres (OSM default) |
| inventory_tent | `way/1174316205` | 14 | 14.0 | True | True | OSM tag, metres (OSM default) |
| ground_fabrication | `way/1184373172` | - | 8.0 | False | True | no OSM height; building:levels=2; assumed, unverified |
| sanchez_building_1240886756 | `way/1240886756` | - | 6.0 | False | True | no OSM height/levels; assumed, unverified |
| sanchez_warehouse_1201582207 | `way/1201582207` | - | 6.0 | False | True | no OSM height/levels; assumed, unverified |
| sanchez_warehouse_1201582208 | `way/1201582208` | - | 6.0 | False | True | no OSM height/levels; assumed, unverified |
| rocket_garden_s20 | `` | - | 50.3 | True | True | OSM height='50.3 m' |
| rocket_garden_b12 | `` | - | 69.0 | True | True | OSM height='69 m' |

**height=100 audit:** OSM ways 984432804 (Mega Bay) and 1174313744 (Mega Bay 2) carry {BT}height=100{BT} with no unit suffix. [OSM Key:height](https://wiki.openstreetmap.org/wiki/Key:height) defaults to metres when no unit is given. A feet reading (100 ft = 30.48 m) is physically inconsistent: Mega Bay 1 stacks the 71 m Super Heavy booster and Mega Bay 2 stacks the ~52 m Starship upper stage ([SpaceX](https://www.spacex.com/vehicles/starship/), Wikipedia SpaceX Starbase). Pre-construction press estimated the "wide bay" at 90-100 m (~300-330 ft) tall ([Teslarati](https://www.teslarati.com/spacex-starbase-starts-wide-bay-assembly/)). Conclusion: the tags are **metres (100 m)**; the 100 m value itself has no independent survey, so {BT}verified=false{BT} in {BT}kit_dims.json{BT}.

## C6 Coverage & Elevation (513x513 pad-refined mesh vs raw 3DEP)

| Feature | Raw 3DEP m | Mesh Z m | abs dZ m |
|---|---|---|---|
| starfactory | 2.520 | 2.513 | 0.008 |
| megabay1 | 2.421 | 2.423 | 0.002 |
| megabay2 | 1.977 | 1.965 | 0.012 |
| gigabay | 2.292 | 2.289 | 0.002 |
| sanchez_site | 3.130 | 3.138 | 0.008 |
| raptor_nest | 2.554 | 2.567 | 0.013 |
| inventory_tent | 2.499 | 2.492 | 0.008 |
| ground_fabrication | 2.872 | 2.856 | 0.016 |
| sanchez_building_1240886756 | 2.481 | 2.501 | 0.020 |
| sanchez_warehouse_1201582207 | 3.384 | 3.404 | 0.020 |
| sanchez_warehouse_1201582208 | 3.503 | 3.509 | 0.006 |

## Coordinate Frame Note

- Footprints are stored twice in `kit_dims.json > production_site_osm19`: `polygon_rel_m` (game frame, spherical Pad A local metres, matching the kit/rollout/aerial sequence frame) and `polygon_utm_local_m` (EPSG:32614).
- The Gigabay anchor is (-3300.73, 1156.05) in the game frame and (-3290.31, 1197.99) in EPSG:32614; offset 43.22 m. UE spawns {BT}AProductionSiteProp{BT} at the game-frame position while {BT}build_levels.py{BT} places the {BT}starbase_production{BT} tile in EPSG:32614, so in UE the production site sits ~{frame_off:.0f} m from its NAIP position on the extension tile. This predates #19 and is shared with the #42 rollout corridor and #43 camera path (both authored in the game frame); moving only the production site would break the rollout hand-off, so it is reported here rather than changed.

## Overlays (local only, git-ignored)

- `docs/env-checks/local/issue19_production_site_overlay.png` (mirror: `/Volumes/backuphome/starship/refs/masks/issue19/issue19_production_site_overlay.png`)
- `docs/env-checks/local/issue19_megabays_gigabay_zoom.png` (mirror: `/Volumes/backuphome/starship/refs/masks/issue19/issue19_megabays_gigabay_zoom.png`)
- `docs/env-checks/local/issue19_sanchez_rocket_garden_zoom.png` (mirror: `/Volumes/backuphome/starship/refs/masks/issue19/issue19_sanchez_rocket_garden_zoom.png`)
