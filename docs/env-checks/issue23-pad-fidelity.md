# Issue #23 — Launch Pad Surface & Structure Fidelity Verification

- **Overall result:** PASS (5/5 acceptance criteria)
- **Data sources:** `Sites.json`, `kit_dims.json` (`pad_styles23`), real OSM polygons in `/Volumes/backuphome/starship/terrain-cache/*_osm.json` (ODbL), and built GLBs (`SM_PadStyle_*.glb`).

## 1. Pad Styles Defined Per Site

- Status: **PASS** (6/6 canonical styles defined, all 16 pads across 5 sites mapped in `Sites.json`, all 6 GLBs validate as glTF 2.0).

| Style key | Display name | Site | Pad IDs | Kit GLB | Default wear |
|---|---|---|---|---|---:|
| `starbase_pad_b` | Starbase Pad B | `starbase` | `B` | `SM_PadStyle_Starbase_PadB.glb` | 0.55 |
| `starbase_pad_a_upgrade` | Starbase Pad A upgrade | `starbase` | `A` | `SM_PadStyle_Starbase_PadA_Upgrade.glb` | 0.35 |
| `florida_starship` | Florida Starship | `lc39a` | `A` | `SM_PadStyle_Florida_Starship.glb` | 0.20 |
| `slc37_construction` | SLC-37 construction | `slc37` | `A, B` | `SM_PadStyle_SLC37_Construction.glb` | 0.12 |
| `lc39b_sls` | LC-39B SLS | `lc39b` | `B` | `SM_PadStyle_LC39B_SLS.glb` | 0.65 |
| `fictional` | fictional | `illinois` | `P1A, P1B, P2A, P2B, P3A, P3B, P4A, P4B, P5A, P5B` | `SM_PadStyle_Fictional.glb` | 0.50 |

## 2. Apron Within 3.0 m of Real OSM Pad Polygons

- Status: **PASS** (measured independently against cached OSM ways/relations; tolerance `<= 3.0 m`).

| Style | Display name | OSM polygon | Samples | Max error (m) | RMS error (m) | Pass | Notes |
|---|---|---|---:|---:|---:|---|---|
| `starbase_pad_b` | Starbase Pad B | `way/1352374225` | 16 | 0.005 | 0.003 | PASS |  |
| `starbase_pad_a_upgrade` | Starbase Pad A upgrade | `way/1549519359` | 16 | 0.004 | 0.002 | PASS |  |
| `florida_starship` | Florida Starship | `way/1445875982` | 24 | 0.005 | 0.002 | PASS |  |
| `slc37_construction` | SLC-37 construction | `way/1533416750` | 8 | 0.006 | 0.004 | PASS | SLC-37A matches OSM way/1533416750; SLC-37B is an unbuilt assumption pad without an OSM polygon. |
| `lc39b_sls` | LC-39B SLS | `way/1074042259` | 100 | 0.005 | 0.002 | PASS |  |
| `fictional` | fictional | `N/A (fictional site)` | 0 | N/A | N/A | PASS | Fictional Illinois site; no real OSM pad polygon exists. |

## 3. Variant Feature Checklist

- Status: **PASS** (all 8 features: apron, mount, trench/deflector, deluge plate & outlets, runoff pond, GSE bunkers, tank farm, berms verified in `kit_dims.json` and built GLBs).

| Style | Apron | Mount | Trench/Deflector | Deluge Plate & Outlets | Runoff Pond | GSE Bunkers | Tank Farm | Berms | Pass |
|---|---|---|---|---|---|---|---|---|---|
| `starbase_pad_b` | yes | yes | yes | yes | yes | yes | yes | yes | PASS |
| `starbase_pad_a_upgrade` | yes | yes | yes | yes | yes | yes | yes | yes | PASS |
| `florida_starship` | yes | yes | yes | yes | yes | yes | yes | yes | PASS |
| `slc37_construction` | yes | yes | yes | yes | yes | yes | yes | yes | PASS |
| `lc39b_sls` | yes | yes | yes | yes | yes | yes | yes | yes | PASS |
| `fictional` | yes | yes | yes | yes | yes | yes | yes | yes | PASS |

## 4. Fixed-Camera Material Separation (Concrete, Painted Steel, Weathered Steel, Scorch)

- Status: **PASS** (960x540 fixed-camera PBR-shaded view of `SM_PadStyle_Starbase_PadB.glb`; min pairwise Euclidean RGB separation = **57.7** / 255, threshold `>= 25.0`).

| Class | Material slot | Rendered pixels | Mean sRGB (R, G, B) | Luminance Y | Metallic | Roughness |
|---|---|---:|---|---:|---:|---:|
| `concrete` | `MI_KitConcrete` | 305647 | [176.2, 173.6, 167.5] | 173.7 | 0.00 | 0.92 |
| `painted_steel` | `MI_KitSteel_Painted` | 66396 | [126.4, 144.9, 162.0] | 142.2 | 0.45 | 0.44 |
| `weathered_steel` | `MI_KitSteel_Weathered` | 1754 | [140.5, 110.8, 89.5] | 115.6 | 0.65 | 0.68 |
| `scorch` | `MI_KitHeatStain` | 11048 | [72.7, 70.3, 70.3] | 70.8 | 0.20 | 0.82 |

| Material pair | dRGB (0-255) | dLuminance | dRoughness |
|---|---:|---:|---:|
| concrete vs painted_steel | 57.7 | 31.5 | 0.48 |
| concrete vs weathered_steel | 106.3 | 58.1 | 0.24 |
| concrete vs scorch | 175.6 | 102.9 | 0.10 |
| painted_steel vs weathered_steel | 81.4 | 26.6 | 0.24 |
| painted_steel vs scorch | 129.8 | 71.4 | 0.38 |
| weathered_steel vs scorch | 81.3 | 44.8 | 0.14 |

## 5. Per-Pad `wear` (0.0-1.0) Progression & `LC-39B` `HYPOTHETICAL` Banner

- Status: **PASS** (strict monotonic scorch & weathered-steel growth from `wear=0.0` to `1.0` in both 3D area and fixed-camera pixels; `LC-39B` keeps `hypothetical: true`, `HYPOTHETICAL` banner, and `tower: null`).

| `wear` | Scorch tris | Scorch area (m2) | Weathered steel tris | Weathered area (m2) | Fixed-cam scorch px | Fixed-cam scorch % |
|---:|---:|---:|---:|---:|---:|---:|
| 0.00 | 0 | 0.0 | 144 | 1709.7 | 0 | 0.00% |
| 0.25 | 428 | 2559.4 | 192 | 1778.7 | 2142 | 1.65% |
| 0.50 | 464 | 3815.8 | 240 | 1872.6 | 2592 | 2.00% |
| 0.75 | 500 | 5474.7 | 288 | 1994.9 | 3454 | 2.67% |
| 1.00 | 536 | 7574.0 | 336 | 2148.7 | 4929 | 3.80% |
