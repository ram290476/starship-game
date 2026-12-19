# Starbase Tower 1 (Pad A) and Tower 2 (Pad B) Verification Checklist

Generated for issue #17. Every dimension in `unreal/StarshipLanding/Content/Data/Kit/kit_dims.json` carries provenance (`source: <url>`, `photo-measured` with `method`, or `game assumption`).

## 1. Tower feature checklist

| Feature | Tower 2 / Pad B (as built) | Tower 1 / Pad A (V3 upgrade, Dec 2026) | Mesh / Notes |
|---|---|---|---|
| Truss sections and X-bracing | Present | Present | `SM_TrussSection` (9x HISM instances scaled to 144.5 m / 143.0 m OSM) |
| Carriage and vertical guide rails | Present | Present | `SM_Carriage` (moving), `SM_CarriageRails` (static Nanite) |
| Two chopsticks with landing rails | Present (shorter 29 m design, smaller lip) | Present (34 m placeholder, **unverified** — original arms cut after Flight 11) | `SM_Chopstick_T2_L/R`, `SM_Chopstick_T1_L/R` |
| Ship QD arm | Present (redesigned boom + umbilicals) | Present (unverified upgrade state flagged in `kit_dims.json`) | `SM_ShipQD_T2`, `SM_ShipQD_T1` |
| Booster QD(s) | Present (split LOX + LCH4 units on mount opposite tower) | Not visible in references (under V3 upgrade, Dec 2026) | Built into `SM_OLM_PadB` |
| Elevator shaft and car | Present | Present | `SM_ElevatorShaft`, `SM_ElevatorCar` |
| Lightning mast | Present (14 m photo-measured above crown) | Present | `SM_TowerCrown` |
| Floodlights and aviation lights | Present (crown + section-joint clusters, emissive beacons) | Present | `SM_TowerCrown`, `SM_TrussSection` |

## 2. Mount (OLM) feature checklist

| Feature | Pad B / OLP-2 (as built) | Pad A / OLP-1 (V3 upgrade, Dec 2026) |
|---|---|---|
| Hold-down clamps | Present (20 clamps arrayed around OLM ring) | Not visible in references (under V3 upgrade, Dec 2026) |
| Water-cooled deck / deluge plate | Present (water-cooled deck collar around aperture) | Not visible in references (under V3 upgrade, Dec 2026) |
| Flame trench / deflector | Present (concrete trench + split water-cooled deflector: two buckets + ridge cap) | Open excavated trench walls + staged pier stubs; new diverter/OLM not yet installed as of Dec 2026 |
| Deluge outlets & ring header | Present (20 radial outlets, beneath-deck ring header, twin supply mains; `SM_OLM_PadB` + `SM_DelugeDeflector_PadB`) | Not visible in references (under V3 upgrade, Dec 2026) |
| Deluge water tank & pump farm | Present (11 OSM horizontal water tanks, GN2 rack, pump skid; `SM_DelugeFarm_Starbase`) | Shared Starbase deluge farm (Pad 1 V3 trench OSM `way/1549519359` only) |
| Side service structure & pad structures | Present (`SM_OLM_PadB` + `SM_Pad2_Structures`: trench-bridge piers, catwalk, 2 access stairs, split LOX/LCH4 BQDs, GSE bunker, switchgear shelter, blast walls, berms, fencing, 4x 24 m floodlights, cryo pipe bridge, deluge vault) | Present (`SM_Pad1_Structures`: GSE blast bunker, blast walls, berms, fencing, 4x 24 m floodlight masts, switchgear/HPU shelters, cryo pipe bridge) |
| Pad 1 OLP-1 6-legged launch mount | N/A (Pad 2 uses trench piers) | Present (`SM_OLM_PadA`: 6 splayed legs, 21.8 m ring deck, 20 clamps, BQD hood, Flights 2-11 steel deluge plate, catwalk & 2 access stairs) |

## 3. Dimension & offset checks (`docs/env-checks/starbase-dims-check.csv`)
- Tower 1 height: 143.0 m vs 143.0 m OSM (0.00%, tolerance <= 2%) — **PASS**
- Tower 2 height: 144.5 m vs 144.5 m OSM (0.00%, tolerance <= 2%) — **PASS**
- Pad A tower-to-pad offset: 32.67 m vs 32.67 m OSM (0.000 m, tolerance <= 3 m) — **PASS**
- Pad B tower-to-pad offset: 35.419 m vs 35.42 m OSM (0.001 m, tolerance <= 3 m) — **PASS**
- Chopstick & Ship QD lengths: within 1–5% of `kit_dims.json` targets (tolerance <= 10%) — **PASS**

## 4. Silhouette IoU verification status
- Fixed camera definitions committed in `Content/Data/Kit/ref_views.json` (3 views per tower: side, tower-to-pad axis, aerial oblique) and outer-silhouette IoU tool committed in `tools/verify/overlay.py`.
- Full 6-view real-photo 1024×1024 silhouette IoU results and acceptance criteria status are recorded in `docs/env-checks/issue17-tower-verification.md` (5/6 views >= 0.85: `t1_side` 0.8687, `t1_axis` 0.9190, `t1_aerial` 0.8695, `t2_side` 0.8664, `t2_axis` 0.8753; `t2_aerial` 0.8068 vs completed Early 2026 4K aerial photo, gap -0.0432). Local reference photos, masks, and overlays remain untracked under `/Volumes/backuphome/starship/refs/`.
