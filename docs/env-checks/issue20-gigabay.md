# Starbase Gigabay Verification Report (Issue #20)

**Status label:** Gigabay - under construction (status checked 2026-12-18) · **Model:** `SM_Gigabay` and Gigabay in `SM_ProductionSite_Starbase` (built by `tools/kit/build_kit.py`) · **Tile:** `starbase_production`

## Acceptance Criteria Summary

| # | Criterion | Measured | Limit | Status | Notes |
|---|---|---|---|---|---|
| C1 | Construction status re-checked and dated at start of work | checked 2026-12-18; label 'Gigabay - under construction (status checked 2026-12-18)'; cached OSM tags building=construction, construction=industrial, height=116; 3 dated sources (OSM API, TDLR TABS, Starship Desk) | date 2026-12-18 in kit_dims layout, gigabay20 and status label; OSM/TDLR/tracker sources recorded | **PASS** | Live re-check 2026-12-18: OSM way/1413320503 v4 (edited 2026-11-27) building=construction; TDLR TABS2025022205 status 'Review Complete', completion 12/31/2026; Starship Desk 'under construction' (updated 18 Dec 2026) |
| C2 | Exterior shell follows OSM way/1413320503 footprint within 3.0 m (standalone + production site) | SM_Gigabay max deviation 0.85 m; SM_ProductionSite_Starbase max deviation 0.85 m; stored OSM polygon vs OSM vertices 0.010 m; OSM outline 17 vertices | <= 3.0 m for both meshes | **PASS** | Symmetric boundary distance in EPSG:32614: model wall vertices -> OSM outline and OSM boundary samples -> model walls. NAIP Plus predates Gigabay construction (footprint is a parking lot / former High Bay in the image), so OSM is the footprint reference |
| C3 | Height within 5% of the OSM 116 m tag | SM_Gigabay top 116.00 m (0.00% from OSM 116 m); SM_ProductionSite_Starbase top 116.00 m (0.00% from OSM 116 m) | 110.2 .. 121.8 m | **PASS** | kit_dims production_site.gigabay_height_m provenance: source: https://www.openstreetmap.org/way/1413320503 |
| C4 | Large doors and join to Starfactory modelled as references show | SM_Gigabay: 4/4 OSM door spans matched, 4 door panels found, 0 door tris on long facades; SM_ProductionSite_Starbase: 4/4 OSM door spans matched, 4 door panels found, 0 door tris on long facades; shared Gigabay/Starfactory wall 133.89 m (3 shared OSM nodes); SM_Gigabay join band 133.99 m long, top 16.30 m; SM_ProductionSite_Starbase join band 134.01 m long, top 16.30 m | 4 doors (2 per end facade) at the OSM door-node spans; join band along the full shared NE wall up to Starfactory 16.3 m; every gigabay20 dimension sourced or flagged | **PASS** | Door spans from paired intermediate nodes of OSM way/1413320503; two aisles and front/back doors per Starship Desk records (18 Oct, 30 Nov 2026) |
| C5 | Cranes or staging only where references show; no invented interior detail | SM_Gigabay: 0 interior tris, 0 tris > 1.5 m outside footprint; SM_ProductionSite_Starbase: 0 interior tris, 0 tris > 1.5 m outside footprint; exterior cranes modelled 0 | 0 interior tris; 0 exterior cranes/staging (position of the 17 Dec bridge crane delivery not recorded) | **PASS** | Final tower crane removed by 26 Nov 2026; stacking-cell bridge crane delivered 17 Dec 2026 staging outside at an unrecorded position, so none is modelled |
| C6 | Gigabay fully inside the starbase_production extension tile (#18), elevation consistent | min tile margin 1573 m; all 17 OSM vertices inside tile: True; mesh-vs-3DEP max dZ 0.149 m over 18 samples (vertices + centroid) | margin > 0; all vertices inside; dZ <= 0.5 m | **PASS** | Tile bbox UTM [679062.59, 2873480.49, 683095.59, 2877513.49], 4033x4033 @ 1.0 m/px |
| C7 | Free government data, OSM (ODbL), freely licensed media only; no media committed | 0 forbidden tracked files | 0 | **PASS** | USGS 3DEP, USGS/USDA NAIP Plus, OSM ODbL; SpaceX photos local reference only |

## C1 Construction Status (re-checked 2026-12-18)

| Source | Finding |
|---|---|
| source: https://www.openstreetmap.org/way/1413320503 (OSM API, checked 2026-12-18 16:59 PST) | way/1413320503 version 4, last edited 2026-11-27T23:31:29Z: building=construction, construction=industrial, height=116, name=Gigabay |
| https://www.tdlr.texas.gov/TABS/Projects/TABS2025022205 (checked 2026-12-18) | TDLR TABS project TABS2025022205 'Gigabay', SPACEX Starbase, new construction, registered 6/27/2025, start 7/1/2025, completion 12/31/2026, 700,000 sq ft, current status 'Review Complete' (plan review status; no completion recorded) |
| https://starshipdesk.com/s/gigabay-tx/ (updated 18 Dec 2026, 18:03 CST = 16:03 PST) | 'Next generation integration hall, under construction'. Ship 40 and Ship 42 recorded inside. Latest record 17 Dec 2026: one stacking-cell bridge crane delivered and staging outside the building. Final tower crane removed by 26 Nov 2026. |

## C2 Footprint (built GLB walls vs OSM way/1413320503, EPSG:32614)

| Mesh | Wall tris | Model -> OSM max m | OSM -> model max m | Max deviation m | Status |
|---|---|---|---|---|---|
| `SM_Gigabay` | 362 | 0.85 | 0.01 | 0.85 | PASS |
| `SM_ProductionSite_Starbase` | 346 | 0.85 | 0.01 | 0.85 | PASS |

The NAIP Plus orthoimage for Starbase predates Gigabay construction: the OSM Gigabay footprint covers a parking lot and the former High Bay site in the image, so NAIP cannot confirm the Gigabay outline. The footprint is verified against OSM way/1413320503, which #18 aligned to NAIP within 3.0 m at the production site.

## C3 Height

| Mesh | Top z m | Error vs OSM | Status |
|---|---|---|---|
| `SM_Gigabay` | 116.00 | 0.00% | PASS |
| `SM_ProductionSite_Starbase` | 116.00 | 0.00% | PASS |

## C4 Doors and Starfactory Join

| Mesh | OSM door spans | Door panels found | Matched | Door tris on long facades | Status | Detail |
|---|---|---|---|---|---|---|
| `SM_Gigabay` | 4 | 4 | 4 | 0 | PASS | SE [-30.67,-11.66] -> model [-30.67,-11.66] h 82.0 m; SE [21.38,40.36] -> model [21.38,40.36] h 82.0 m; NW [-32.31,-14.33] -> model [-32.31,-14.33] h 82.0 m; NW [19.70,37.70] -> model [19.70,37.70] h 82.0 m |
| `SM_ProductionSite_Starbase` | 4 | 4 | 4 | 0 | PASS | SE [-30.67,-11.66] -> model [-30.67,-11.66] h 82.0 m; SE [21.38,40.36] -> model [21.38,40.36] h 82.0 m; NW [-32.31,-14.33] -> model [-32.31,-14.33] h 82.0 m; NW [19.70,37.70] -> model [19.70,37.70] h 82.0 m |

| Mesh | Join band tris | Join band length m | Join band top m | Status |
|---|---|---|---|---|
| `SM_Gigabay` | 16 | 133.99 | 16.30 | PASS |
| `SM_ProductionSite_Starbase` | 20 | 134.01 | 16.30 | PASS |

Shared OSM boundary between Gigabay way/1413320503 and Starfactory outer way/793507091: 133.89 m.

Door height (82 m), frame width and header depth are photo-measured (flagged in kit_dims.json); door count, widths and positions come from the OSM nodes.

## C5 Cranes, Staging and Interior

| Mesh | Interior tris | Tris > 1.5 m outside footprint | Status |
|---|---|---|---|
| `SM_Gigabay` | 0 | 0 | PASS |
| `SM_ProductionSite_Starbase` | 0 | n/a (site mesh) | PASS |

## C6 Tile Coverage and Elevation

| Sample (UTM local m) | Raw 3DEP m | Mesh Z m | abs dZ m |
|---|---|---|---|
| (-3302.6, 1111.7) | 2.244 | 2.247 | 0.002 |
| (-3240.8, 1169.0) | 2.258 | 2.242 | 0.016 |
| (-3204.4, 1202.7) | 2.461 | 2.452 | 0.009 |
| (-3221.0, 1220.4) | 2.520 | 2.539 | 0.019 |
| (-3227.7, 1227.6) | 2.716 | 2.718 | 0.003 |
| (-3234.0, 1234.3) | 2.847 | 2.856 | 0.008 |
| (-3256.5, 1258.4) | 3.233 | 3.202 | 0.031 |
| (-3263.0, 1265.3) | 3.192 | 3.177 | 0.014 |
| (-3269.5, 1272.2) | 2.732 | 2.731 | 0.000 |
| (-3282.6, 1286.3) | 2.546 | 2.548 | 0.002 |
| (-3380.9, 1195.3) | 2.732 | 2.582 | 0.149 |
| (-3365.9, 1179.3) | 2.416 | 2.342 | 0.073 |
| (-3359.8, 1172.8) | 2.381 | 2.364 | 0.018 |
| (-3353.6, 1166.2) | 2.404 | 2.398 | 0.006 |
| (-3330.4, 1141.4) | 2.579 | 2.578 | 0.001 |
| (-3324.3, 1134.9) | 2.574 | 2.573 | 0.001 |
| (-3318.1, 1128.3) | 2.517 | 2.515 | 0.002 |
| (-3290.3, 1198.0) | 2.292 | 2.289 | 0.002 |

## Overlays (local only, git-ignored)

- `docs/env-checks/local/issue20_gigabay_standalone_overlay.png` (mirror: `/Volumes/backuphome/starship/refs/masks/issue20/issue20_gigabay_standalone_overlay.png`)
- `docs/env-checks/local/issue20_gigabay_site_overlay.png` (mirror: `/Volumes/backuphome/starship/refs/masks/issue20/issue20_gigabay_site_overlay.png`)
- `docs/env-checks/local/issue20_gigabay_facades_standalone.png` (mirror: `/Volumes/backuphome/starship/refs/masks/issue20/issue20_gigabay_facades_standalone.png`)
- `docs/env-checks/local/issue20_gigabay_facades_site.png` (mirror: `/Volumes/backuphome/starship/refs/masks/issue20/issue20_gigabay_facades_site.png`)

## Data Sources & Attribution

- Elevation: U.S. Geological Survey, 3D Elevation Program (3DEP), public domain.
- Imagery: USGS NAIP Plus / USDA NAIP, public domain.
- Footprints: © OpenStreetMap contributors, ODbL 1.0.
- Status: OSM API, TDLR TABS, Starship Desk (status text only). SpaceX photos are local reference only and are not committed.
