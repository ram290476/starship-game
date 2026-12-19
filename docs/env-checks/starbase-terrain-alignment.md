# Starbase Launch Site Terrain & Layout Alignment Report (Issue #18)

**CRS:** `EPSG:32614` (WGS 84 / UTM Zone 14N) · **Resolution:** `1.0 m/px` · **Tiles:** `starbase` (4033x4033) + `starbase_production` (4033x4033)

## Data Sources & Attribution
- **Elevation:** U.S. Geological Survey, 3D Elevation Program (3DEP) 1 m Bare Earth DEM (Public domain).
- **Aerial Imagery:** USGS The National Map NAIP Plus / USDA Farm Service Agency NAIP (Public domain).
- **Shoreline:** NOAA National Geodetic Survey (NGS) Continuously Updated Shoreline Product (CUSP), `Gulf_Of_America.zip` (Public domain).
- **Roads, Buildings, Pads & Towers:** © OpenStreetMap contributors, Open Database License ([ODbL 1.0](https://www.openstreetmap.org/copyright)).
- **Google 3D Tiles / Cesium:** Not used; Cesium plugin stays off.

## Acceptance Criteria Summary

| # | Criterion | Measured | Limit | Status | Notes |
|---|---|---|---|---|---|
| C1 | Free gov/OSM sources only & Cesium off | 0 forbidden | 0 forbidden | **PASS** | USGS 3DEP, USGS/USDA NAIP, NOAA NGS CUSP, OSM ODbL; Cesium disabled |
| C2 | EPSG:32614 WGS84<->local max round-trip | 9.31e-10 m | <= 0.1 m | **PASS** | 10 points across launch + production tiles |
| C3 | Pad & tower centres vs cited coords (max) | 1.736 m | <= 2.0 m | **PASS** | Pad A(mesh/ref)=0.18m, T1(way/968227813)=1.74m, Pad B(rel/20300851)=0.76m, T2(way/1207227015)=1.63m |
| C4 | NAIP horizontal alignment (12 GCPs) | RMS=2.09 m, Max=3.00 m | RMS <= 3.0 m, Max <= 5.0 m | **PASS** | 8 launch-tile + 4 production-tile GCPs measured on NAIP ortho |
| C6 | OSM roads & buildings vs NAIP ortho | Roads max=2.76 m, Bldgs max=3.00 m | <= 3.0 m | **PASS** | 9 road segments, 3 building footprints |
| C5 | Rendered coastline vs NOAA CUSP (20 pts) | Mean=1.13 m, Max=2.12 m | <= 10.0 m | **PASS** | 513x513 mesh waterline at z=-0.95 m NAVD88 vs NOAA NGS CUSP |
| C7 | 3DEP elevation (10 pts) & pad deck | 10-pt max=0.068 m, Pad A deck=0.010 m, Pad B=0.005 m | <= 0.5 m (pts), <= 0.3 m (pad) | **PASS** | Barycentric 513x513 mesh Z vs raw USGS 3DEP float32 |
| C8 | Terrain mesh sampling & Mac VRAM | 513x513 pad-refined (3-5 m near pads), 68.71 MB VRAM (2 tiles) | > 257x257, Mac Scalability High safe | **PASS** | Up from 257x257 (15.75 m); 524,288 tris/tile |
| C9 | Production Site & Gigabay tile extension | Dual 4033x4033 px (starbase + starbase_production) | Decided, documented, wired | **PASS** | 68.7 MB VRAM vs 160+ MB for single 8129px; 566 m TX 4 overlap |
| C10 | Overlay PNGs, report, OSM ODbL credit | 3 overlays + MD/CSV + ODbL credit | Overlays + report + ODbL credit | **PASS** | Local overlays in docs/env-checks/local/ (git-ignored) |

## Tile Extension Decision (Production Site & Gigabay)

The Starbase Production Site & Gigabay (`25.9856836, -97.1874446`, UTM `E=681437.1, N=2875356.1`) lies 3,290 m west and 1,198 m south of Pad A — outside the 4 km Launch Site tile (`E=[682528, 686561]`).

| Strategy | Footprint | GPU Geometry (513x513/tile) | 4K/8K BC7 Ortho VRAM | Total VRAM | Coverage Efficiency |
|---|---|---|---|---|---|
| **Dual 4033x4033 px (`starbase` + `starbase_production`) — CHOSEN** | 2 x 4.03 km (566 m TX 4 overlap) | 26.06 MB (2 x 524k tris) | 42.66 MB (2 x 4K) | **68.71 MB** | High (follows SW-NE TX 4 corridor; streams independently) |
| Single 8129x8129 px | 8.13 x 8.13 km | 52+ MB (needs 1025x1025) | 85.3 MB (8K BC7) | ~137-190 MB | Low (>65% open Gulf water & empty marshland) |

**Decision:** Use a **second 4033x4033 px tile (`starbase_production`)** in `EPSG:32614`, wired into `tools/terrain/terrain_sites.json`, `unreal/StarshipLanding/Content/Data/Sites.json` (`productionTerrainId`), `unreal/StarshipLanding/Content/Data/Terrain/starbase_production.json`, and `tools/unreal/build_levels.py`.

## Terrain Mesh Sampling & Mac Memory Budget

- Raised terrain mesh sampling in `tools/terrain/terrain_mesh.py` (used by `tools/unreal/build_levels.py`) from uniform `257x257` (15.75 m/vertex) to **`513x513` pad-refined** (~3-5 m/vertex within +-400 m of Pad A, Pad B, Tower 1, Tower 2, and Tank Farm; ~11-16 m at outer edges), and fixed the legacy `ref_pixel` `[row, col]` swap.
- Per-tile memory at Scalability High: `13.03 MB` vertex/index buffers (`263,169` verts, `524,288` tris) + `21.33 MB` 4K BC7 ortho = **`68.71 MB`** for both Starbase tiles combined.

## Coordinate System Note (`EPSG:32614` vs Spherical `LatLonToLocalM`)

- All terrain rasters, shoreline vectors, and alignment checks use `EPSG:32614` (UTM Zone 14N), achieving `< 1e-9 m` WGS84<->local round-trip error.
- UTM14N has `+0.81 deg` meridian convergence at Boca Chica (`lon=-97.15` vs central meridian `-99`), so spherical `FSiteDatabase::LatLonToLocalM` differs from UTM14N by ~5.7 m at Pad B (365 m) and ~43.2 m at Gigabay (3.5 km). Both `starbase` and `starbase_production` tiles are placed in exact `EPSG:32614` coordinates.

## Horizontal Control Points (12 NAIP GCPs)

| ID | Tile | Kind | OSM Ref | Lat | Lon | Measured Offset (m) |
|---|---|---|---|---|---|---|
| GCP-01 TX 4 West Approach | `starbase` | road | `way/697324661` | 25.996757 | -97.161841 | 1.82 |
| GCP-02 TX 4 Pad B Frontage | `starbase` | road | `way/697324661` | 25.998184 | -97.157266 | 2.03 |
| GCP-03 TX 4 Tank Farm Frontage | `starbase` | road | `way/697324661` | 25.997905 | -97.155904 | 1.85 |
| GCP-04 TX 4 Beach Approach | `starbase` | road | `way/1230331495` | 25.997179 | -97.152433 | 0.15 |
| GCP-05 TX 4 Causeway Mid | `starbase` | road | `way/697324661` | 25.994324 | -97.169055 | 1.90 |
| GCP-06 Tower 1 Base | `starbase` | building | `way/968227813` | 25.996127 | -97.154736 | 2.00 |
| GCP-07 TX 4 West Flats | `starbase` | road | `way/697324661` | 25.992878 | -97.173703 | 2.60 |
| GCP-08 Boca Chica Beach Rd | `starbase` | road | `way/1367985551` | 25.997473 | -97.152210 | 2.76 |
| GCP-09 TX 4 Production Gate | `starbase_production` | road | `way/140641138` | 25.986029 | -97.185645 | 1.04 |
| GCP-10 Remedios Ave North | `starbase_production` | road | `way/1240886760` | 25.986788 | -97.188747 | 0.47 |
| GCP-11 Mega Bay 1 Footprint | `starbase_production` | building | `way/984432804` | 25.986381 | -97.188318 | 3.00 |
| GCP-12 Mega Bay 2 Footprint | `starbase_production` | building | `way/1174313744` | 25.987252 | -97.188578 | 3.00 |

## 3DEP Elevation Check Points (10 Points, 513x513 Pad-Refined Mesh vs Raw 3DEP)

| Point | Tile | Lat | Lon | Raw 3DEP (m) | Mesh Z (m) | |dZ| (m) |
|---|---|---|---|---|---|---|
| EL-01 Pad A Deck | `launch` | 25.996080 | -97.154419 | 2.856 | 2.839 | 0.017 |
| EL-02 Tower 1 Base | `launch` | 25.996142 | -97.154738 | 2.542 | 2.557 | 0.015 |
| EL-03 Pad B Deck | `launch` | 25.996742 | -97.158057 | 1.159 | 1.164 | 0.005 |
| EL-04 Tower 2 Base | `launch` | 25.997060 | -97.158070 | 1.475 | 1.504 | 0.029 |
| EL-05 Tank Farm | `launch` | 25.997082 | -97.154704 | 1.853 | 1.864 | 0.011 |
| EL-06 TX 4 Launch Gate | `launch` | 25.998000 | -97.156000 | 1.118 | 1.186 | 0.068 |
| EL-07 TX 4 Causeway | `launch` | 25.995000 | -97.168000 | 0.532 | 0.538 | 0.006 |
| EL-08 Boca Chica Dunes | `launch` | 26.002000 | -97.152500 | 0.915 | 0.933 | 0.018 |
| EL-09 Rio Grande Delta Flat | `launch` | 25.989000 | -97.160000 | 0.492 | 0.536 | 0.044 |
| EL-10 Gigabay Pad | `prod` | 25.985684 | -97.187445 | 2.292 | 2.289 | 0.002 |

## Rendered Coastline vs NOAA NGS CUSP (20 Points along Boca Chica Beach)

Mean horizontal error: **1.13 m** · Max horizontal error: **2.12 m** (limit `<= 10.0 m`, ocean plane `z = -0.95 m` NAVD88).

| # | Lat | Lon | CUSP col (px) | Mesh Waterline col (px) | Horizontal Error (m) |
|---|---|---|---|---|---|
| 01 | 26.013720 | -97.151763 | 2437.1 | 2439.0 | 1.88 |
| 02 | 26.010402 | -97.151442 | 2474.5 | 2475.3 | 0.89 |
| 03 | 26.006477 | -97.151125 | 2512.3 | 2513.7 | 1.38 |
| 04 | 26.001710 | -97.150663 | 2566.0 | 2567.4 | 1.40 |
| 05 | 25.998461 | -97.150292 | 2608.2 | 2608.9 | 0.68 |
| 06 | 25.996892 | -97.150141 | 2625.8 | 2627.9 | 2.12 |
| 07 | 25.994661 | -97.149894 | 2654.0 | 2655.6 | 1.59 |
| 08 | 25.993259 | -97.149779 | 2667.8 | 2668.7 | 0.92 |
| 09 | 25.991159 | -97.149604 | 2688.6 | 2688.9 | 0.35 |
| 10 | 25.989561 | -97.149468 | 2704.7 | 2705.6 | 0.90 |
| 11 | 25.988819 | -97.149403 | 2712.4 | 2712.8 | 0.37 |
| 12 | 25.987876 | -97.149320 | 2722.2 | 2722.9 | 0.70 |
| 13 | 25.987236 | -97.149260 | 2729.2 | 2728.1 | 1.12 |
| 14 | 25.986196 | -97.149173 | 2739.6 | 2740.1 | 0.51 |
| 15 | 25.985263 | -97.149101 | 2748.2 | 2750.0 | 1.76 |
| 16 | 25.984578 | -97.149034 | 2755.9 | 2756.7 | 0.80 |
| 17 | 25.983902 | -97.148962 | 2764.2 | 2765.8 | 1.58 |
| 18 | 25.982902 | -97.148862 | 2775.9 | 2777.1 | 1.28 |
| 19 | 25.982138 | -97.148789 | 2784.3 | 2786.0 | 1.69 |
| 20 | 25.981056 | -97.148706 | 2794.4 | 2795.2 | 0.77 |

## Local Overlay PNGs (Git-Ignored)
- `docs/env-checks/local/starbase_launch_overlay.png`
- `docs/env-checks/local/starbase_production_overlay.png`
- `docs/env-checks/local/starbase_coastline_3dep_overlay.png`
