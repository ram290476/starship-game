# All-Sites Terrain Alignment Report (Starbase, Florida & Illinois Pads)

- **Generated:** 2026-12-18
- **Tolerances (P2):** UTM round-trip `<= 0.1 m`, pad/tower ref `<= 2.0 m`, NAIP GCPs `<= 3.0 m` RMS / `<= 5.0 m` max, OSM roads/buildings `<= 3.0 m`, NOAA CUSP coastline `<= 10.0 m`, 3DEP elevation `<= 0.5 m`, pad deck `<= 0.3 m`.

| Site | CRS | Tile (px) | UTM RT (m) | Pad Ref (m) | NAIP GCPs (RMS / Max m) | OSM Roads / Bldgs (m) | NOAA CUSP (Mean / Max m) | 3DEP / Pad Deck (m) | 513x513 Mesh (MB) | Status |
|---|---|---:|---:|---:|---|---|---|---|---:|---|
| `starbase` | `EPSG:32614` | 4033x4033 | 0.0 | 0.25 | 2.09 / 3.55 (10) | 1.65 / 1.7 | 1.13 / 2.12 | 0.06 / 0.04 | 14.03 | **PASS** |
| `lc39a` | `EPSG:32617` | 4033x4033 | 0.0 | 0.005 | 2.2 / 4.0 (12) | 1.72 / 2.25 | 0.96 / 2.06 | 0.047 / 0.053 | 14.03 | **PASS** |
| `slc37` | `EPSG:32617` | 4033x4033 | 0.0 | 0.003 | 1.57 / 4.0 (12) | 0.72 / 2.0 | 0.51 / 1.72 | 0.033 / 0.017 | 14.03 | **PASS** |
| `lc39b` | `EPSG:32617` | 4033x4033 | 0.0 | 0.006 | 1.44 / 3.26 (12) | 1.46 / 0.0 | 1.17 / 6.0 | 0.051 / 0.022 | 14.03 | **PASS** |
| `illinois` | `EPSG:32616` | 4033x4033 | 0.0 | 0.001 | 0.85 / 1.59 (12) | 1.25 / n/a | n/a (inland) | 0.012 / 0.012 | 14.03 | **PASS** |

Note: Starbase also includes the paired `starbase_production` 4033x4033 extension tile (verified in `docs/env-checks/starbase-terrain-alignment.md`). `illinois` is the fictional site (Fictional — inspired by SpaceX's Louisiana concept) on real inland central Illinois terrain; OSM rural roads / section lines are used for the road check.
