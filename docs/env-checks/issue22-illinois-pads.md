# Issue #22 - Illinois Fictional Landing Pads Verification Report

- **Label:** Fictional — inspired by SpaceX's Louisiana concept
- **Verified date:** 2026-12-18
- **CRS:** `EPSG:32616` (UTM Zone 16N); site origin 40.05 N, -88.45 W (Piatt/Champaign County, central Illinois)
- **Terrain sources:** USGS 3DEP 1 m lidar (public domain), USGS NAIP Plus (public domain), OpenStreetMap rural roads / section lines and farmland boundaries (ODbL 1.0). Inland site: no NOAA shoreline check applies.
- **Layout provenance:** `fictional_concept_inspired_by_louisiana_renders`. SpaceX Louisiana renders are local reference only and are not committed. Not affiliated with or endorsed by SpaceX.

## Acceptance Criteria Summary

| ID | Criterion | Measured | Target | Result |
|---|---|---|---|---|
| AC1 | Exact label 'Fictional — inspired by SpaceX's Louisiana concept' in Sites.json, menu/site selector, HUD and README | name=True, fictionalLabel=True, note starts with label=True, menu note (Left 150) shows label=True, flight HUD disclaimer (Left 160) shows label=True, README=True | exact string visible | **PASS** |
| AC2 | Stylised 10-pad layout: five pairs with per-pair tank farms, Tower 2 / Pad 2 kit, causeways | pads=P1A,P1B,P2A,P2B,P3A,P3B,P4A,P4B,P5A,P5B; pairs=5 with tank farms ['TF1', 'TF2', 'TF3', 'TF4', 'TF5']; towers T2 kit=True; SM_Illinois_PadArray 208952 tris, SM_Illinois_PadPair 41776 tris (budget 1500000); provenance=True | 10 pads / 5 pairs / 5 tank farms / kit within budget | **PASS** |
| AC3 | SpaceX Louisiana renders local reference only, never shipped; README says 'inspired by', no implied endorsement | new or non-baseline tracked media/GLB/uasset/raster files=0, tracked Louisiana files=0, README inspired-by + no-endorsement=True | no reference media committed | **PASS** |
| AC4 | Real Illinois terrain from USGS 3DEP + NAIP at ~40.05N, -88.45W; wired into build_levels.py | tile 4033x4033 @ 1.0 m/px, EPSG:32616, shoreline rows=0, elev 205.494..226.108 m; Sites.json origin=(40.05, -88.45), terrainId=illinois; build_levels illinois=True | 4033x4033 EPSG:32616 inland | **PASS** |
| AC5 | Inland P2 terrain alignment tolerances on illinois (no coastal check) | UTM RT max=1.86e-09 m; ref=0.001 m; pad centres max=0.0058 m; 12 NAIP GCPs RMS=0.85 m max=1.59 m; OSM rural roads/section lines mean=1.25 m (331 samples); 10-pt 3DEP heightmap max=0.0002 m, mesh max=0.042 m; pad deck mean=0.012 m max=0.092 m; 513x513 mesh 524288 tris, 14.03 MB | RT<=0.1, ref/pads<=2.0, GCP<=3 RMS/<=5 max, roads<=3, elev<=0.5, deck<=0.3 | **PASS** |

## Fictional Layout (schematic metres from origin; x east, z south)

| Pad | Pair | x (m) | z (m) | Tower x, z (m) | Lat, Lon (derived) |
|---|---|---:|---:|---|---|
| `P1A` | pair1 | 664 | -16 | 664, -52.0 | 40.0502413, -88.442221 |
| `P1B` | pair1 | 664 | 244 | 664, 208.0 | 40.0478995, -88.4421716 |
| `P2A` | pair2 | 934 | -16 | 934, -52.0 | 40.0502806, -88.4390566 |
| `P2B` | pair2 | 934 | 244 | 934, 208.0 | 40.0479388, -88.4390073 |
| `P3A` | pair3 | 1204 | -16 | 1204, -52.0 | 40.0503199, -88.4358922 |
| `P3B` | pair3 | 1204 | 244 | 1204, 208.0 | 40.0479781, -88.435843 |
| `P4A` | pair4 | 1474 | -16 | 1474, -52.0 | 40.0503591, -88.4327277 |
| `P4B` | pair4 | 1474 | 244 | 1474, 208.0 | 40.0480173, -88.4326787 |
| `P5A` | pair5 | 1744 | -16 | 1744, -52.0 | 40.0503982, -88.4295633 |
| `P5B` | pair5 | 1744 | 244 | 1744, 208.0 | 40.0480564, -88.4295144 |

| Tank farm | Pair | x (m) | z (m) | Size (m) |
|---|---|---:|---:|---|
| `TF1` | pair1 | 664 | -276 | 96.0 x 64.0 |
| `TF2` | pair2 | 934 | -276 | 96.0 x 64.0 |
| `TF3` | pair3 | 1204 | -276 | 96.0 x 64.0 |
| `TF4` | pair4 | 1474 | -276 | 96.0 x 64.0 |
| `TF5` | pair5 | 1744 | -276 | 96.0 x 64.0 |

## Kit Meshes

| Kit Part | Triangles | Bounds Min (m) | Bounds Max (m) |
|---|---:|---|---|
| `SM_Illinois_PadPair` | 41776 | [-48.0, -308.3, -0.45] | [48.0, 304.6, 157.43] |
| `SM_Illinois_PadArray` | 208952 | [445.4, -308.3, -0.45] | [1864.6, 304.6, 157.43] |

## NAIP GCPs (OSM rural roads / section lines vs NAIP centreline)

| # | OSM | Road | Row | Col | Offset (m) |
|---:|---|---|---:|---:|---:|
| 1 | way/21981574 | County Road 00 East | 3937.3 | 876.4 | 1.0 |
| 2 | way/21981574 | County Road 00 East | 2646.4 | 896.2 | 1.59 |
| 3 | way/1181709447 | County Road 100 East | 3912.9 | 2416.9 | 1.33 |
| 4 | way/1181709447 | County Road 100 East | 2642.6 | 2431.9 | 0.96 (nearest measurable sample; even-interval sample at row 2600.6, col 2432.8 hit the +/-6 m search limit) |
| 5 | way/1181709447 | County Road 100 East | 1320.4 | 2458.7 | 0.38 |
| 6 | way/1181709447 | County Road 100 East | 81.2 | 2475.7 | 0.0 |
| 7 | way/5340000 | County Road 1100 North | 3117.1 | 2226.2 | 0.85 |
| 8 | way/5340000 | County Road 1100 North | 3132.9 | 3482.8 | 0.23 |
| 9 | way/5335586 | County Road 1200 North | 1453.7 | 1803.5 | 0.02 |
| 10 | way/5335586 | County Road 1200 North | 1471.4 | 3122.1 | 1.19 (nearest measurable sample; even-interval sample at row 1471.8, col 3162.8 hit the +/-6 m search limit) |
| 11 | way/294788879 | East 1700 North Road | 3068.8 | 479.2 | 0.16 |
| 12 | way/21979561 | East 1800 North Road | 1439.5 | 894.1 | 0.06 |

## OSM Rural Roads / Section Lines vs NAIP (all sampled 30 m sub-segments)

| Road | Samples | Mean offset (m) |
|---|---:|---:|
| County Road 00 East | 59 | 1.42 |
| County Road 100 East | 92 | 1.55 |
| County Road 1100 North | 71 | 0.95 |
| County Road 1200 North | 68 | 1.56 |
| East 1700 North Road | 20 | 0.33 |
| East 1800 North Road | 21 | 0.31 |

Overlays (local only, git-ignored): `docs/env-checks/local/illinois_overview_4033.png`, `docs/env-checks/local/illinois_pad_array_zoom.png`; mirrored to `refs/masks/issue22/`.

