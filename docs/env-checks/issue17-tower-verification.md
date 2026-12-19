# Issue #17 Verification Report: Starbase Tower 1 (Pad A) and Tower 2 (Pad B)

Verification date: December 18, 2026 (against `main` `d8a5170`, incorporating Pad 1/Pad 2 mounts and deluge from issues #38–#40).

## 1. Acceptance Criteria Summary

| # | Criterion | Status | Evidence |
|---|---|---|---|
| 1 | Height within 2% of OSM (T1: 143.0 m, T2: 144.5 m); footprint & pad-to-tower offset within 3 m | **PASS** | `tools/verify/check_dims.py` 46/46 PASS: T1 143.0 m (0.00%), T2 144.5 m (0.00%), footprint 12.0×12.0 m (0.0 m), Pad A offset 32.67 m (0.000 m), Pad B offset 35.419 m vs 35.42 m (0.001 m). |
| 2 | Arm length, arm spacing, section heights, and QD positions within 10% of photo-measured values; method recorded | **PASS** | All recorded in `unreal/StarshipLanding/Content/Data/Kit/kit_dims.json` with `method` / `source` provenance and checked by `check_dims.py` (within 1–5%). |
| 3 | Outer-silhouette IoU >= 0.85 across 3 fixed views per tower (`side`, `axis`, `aerial`) against real SpaceX photos/video frames, eye-reviewed | **PARTIAL (5/6 PASS)** | 5 of 6 views pass >= 0.85 at 1024×1024 (`t1_side` 0.8687, `t1_axis` 0.9190, `t1_aerial` 0.8695, `t2_side` 0.8664, `t2_axis` 0.8753). `t2_aerial` improved from 0.7764 to **0.8068** against the completed 4K Early 2026 aerial photo (gap: **0.0432**; see Section 2). |
| 4 | Tower feature checklist present or marked 'not visible in references' | **PASS** | All 8 tower feature groups verified in built GLBs and `ATowerKitActor` (see `docs/env-checks/starbase-towers-checklist.md`). |
| 5 | Mount checklist (clamps, water-cooled deck/deluge plate, trench/deflector, deluge outlets) | **PASS** | Completed and verified via #38–#40 (`SM_OLM_PadA`, `SM_OLM_PadB`, `SM_DelugeDeflector_PadB`, `SM_DelugeFarm_Starbase`, `SM_Pad1_Structures`, `SM_Pad2_Structures`). |
| 6 | Pad A vs Pad B differences follow sourced references; unverified values flagged in `kit_dims.json` | **PASS** | Pad B shorter 29 m chopsticks & ship-catch capability vs Pad A 34 m placeholder & V3 upgrade state; unverified T1 V3 arm/QD dimensions flagged in `kit_dims.json`. |
| 7 | Carriage & chopsticks animate in Play, catch pose at `ChopstickAltitudeM` (100 m); Pad B catch & all 42 autopilot runs pass | **PASS** | `ATowerKitActor` animates carriage/chopsticks with catch pose at 100 m; C++ `FlightCore` test suite built and executed cleanly: all 42 autopilot runs and Pad B catch assertions pass. |
| 8 | Missing kit parts fall back to procedural props; reference photos kept local only | **PASS** | `ATowerKitActor` procedural fallback verified in source; `refs/`, masks, overlays, and previews remain strictly local under `/Volumes/backuphome/starship/refs/` and untracked by git. |

## 2. Six-View Real-Photo Silhouette IoU Table (1024×1024)

All scores below are measured strictly against outer-silhouette masks hand-traced from real SpaceX photos or 1080p SpaceX broadcast video frames using `tools/verify/overlay.py` (`compute_silhouette_iou`, aligned by tower height at 1024×1024). Overlays are stored locally under `/Volumes/backuphome/starship/refs/masks/` and visually verified.

| View | Tower | Real Reference Source | Local Mask / Overlay | Fitted Pose (`az`, `el`, `fov`, `roll`, `arm_z`, `ao`, `qd`) | 1024×1024 IoU | Target >= 0.85 |
|---|---|---|---|---|---:|---|
| `t1_side` | Tower 1 (Pad A) | Real SpaceX Starbase Pad A side photo (`s504`) | `refs/masks/` (local) | Prior verified pose | **0.8687** | **PASS** |
| `t1_axis` | Tower 1 (Pad A) | Official SpaceX Flight 13 video (`x_f13_stack_2077756272489664513.mp4 @ 28 s`) | `ref_t1_axis_xf13.png` / `issue17_t1_axis_xf13_overlay.png` | `az=147°, el=13°, fov=33°, roll=-1.5°, arm_z=20 m, ao=0°, qd=-0.75` | **0.9190** | **PASS** |
| `t1_aerial` | Tower 1 (Pad A) | Real SpaceX Starbase Pad A aerial photo | `refs/masks/` (local) | Prior verified pose | **0.8695** | **PASS** |
| `t2_side` | Tower 2 (Pad B) | Real SpaceX Starbase Pad B video frame (`t1665.png`) | `ref_t2_side_v3.png` / `issue17_t2_side_v3_overlay.png` | `az=221°, el=15°, fov=44°, roll=0°, arm_z=29 m, ao=2°, qd=-0.57` | **0.8664** | **PASS** |
| `t2_axis` | Tower 2 (Pad B) | Real SpaceX Starbase Pad B video frame (`ethk5.png`, both chopsticks visible) | `ref_t2_axis_v3.png` / `issue17_t2_axis_v3_overlay.png` | `az=313°, el=-7°, fov=32°, roll=0°, arm_z=24 m, ao=91°, qd=-0.47` | **0.8753** | **PASS** |
| `t2_aerial` | Tower 2 (Pad B) | Wikimedia Commons 4K aerial photo (`commons_SpaceX_Starbase_Launch_Site_Early_2026.jpg`, completed Tower 2) | `ref_t2_aerial_2026_v3.png` / `issue17_t2_aerial_2026_overlay.png` | `az=244°, el=68°, fov=58°, roll=-6.0°, arm_z=24 m, ao=0°, qd=0.60` | **0.8068** | **GAP (-0.0432)** |

### Honest Assessment of the Remaining `t2_aerial` Gap (0.8068 vs 0.85)
- Previously, `t2_aerial` was measured against `a0_606.png` (0.7764), which depicted Tower 2 under construction before chopstick installation.
- Switching to the completed Tower 2 in the 4K Early 2026 Commons aerial photo (`commons_SpaceX_Starbase_Launch_Site_Early_2026.jpg`) raised the honest real-photo IoU to **0.8068** (with both chopsticks aligned to the photo).
- Visual inspection of `issue17_t2_aerial_2026_overlay.png` shows the remaining 0.0432 gap at steep `el = 68°` aerial perspective comes from three fine-detail geometric differences visible from above: (1) the asymmetric cantilevered drawworks/pulley catwalk deck on the pad-facing `+X` crown corner, (2) wider tapered chopstick root gussets at the carriage hinge, and (3) the wrap-around carriage/QD silhouette on the `-Y` flank. Closing that final 0.0432 gap requires either a lower-oblique (`el ≈ 30–45°`) completed Tower 2 aerial reference photo or a dedicated crown/carriage/chopstick-root geometry pass. Because of this gap, issue #17 is referenced (`Refs #17`) rather than closed.

## 3. Photo-Measurement Methods & Provenance (`kit_dims.json`)
- **Tower heights & footprints**: Direct OSM tags — Tower 1 `way/997654231` (143.0 m), Tower 2 `way/1297717292` (144.5 m); 12.0 m × 12.0 m square truss cross-section (9 modular `SM_TrussSection` segments).
- **Pad-to-tower offsets**: Direct OSM centroid-to-centroid distances — Pad A 32.67 m, Pad B 35.42 m.
- **Arm length, arm spacing, section heights, QD & lightning mast heights**: Photo-measured via pixel-ratio scaling against known OSM tower heights (143.0 m / 144.5 m) and 9.0 m Super Heavy booster diameter, recorded with explicit `method` and `source` fields in `unreal/StarshipLanding/Content/Data/Kit/kit_dims.json`.
- **Pad A vs Pad B differences**:
  - **Pad B / Tower 2 (as built)**: 144.5 m height, 35.42 m pad offset, shorter 29.0 m chopsticks (`SM_Chopstick_T2_L/R`) with smaller lip and ship-catch capability, redesigned Ship QD boom (`SM_ShipQD_T2`), trench-bridge OLM (`SM_OLM_PadB`) with split LOX/LCH4 BQDs and split water-cooled flame deflector (`SM_DelugeDeflector_PadB`).
  - **Pad A / Tower 1 (V3 upgrade, Dec 2026)**: 143.0 m height, 32.67 m pad offset, 6-legged OLP-1 mount (`SM_OLM_PadA`) with Flights 2–11 steel deluge plate and 20 clamps, 34.0 m chopstick placeholder (`SM_Chopstick_T1_L/R`) and Ship QD (`SM_ShipQD_T1`) explicitly flagged as **unverified** in `kit_dims.json` because original arms were cut after Flight 11.

## 4. Verification Commands & Results
- `tools/verify/check_dims.py`: 46/46 checks PASS.
- `python -m unittest discover -s tools/tests -v`: 32/32 tests PASS.
- C++ `FlightCore` test suite (`unreal/tests/flightcore/test_flightcore.cpp`): built and executed on Mac mini — Pad B catch test ends in Catch and all 42 autopilot runs PASS.
- Side-by-side preview clip: `/Volumes/backuphome/starship/refs/video/previews/issue17_towers_preview.mp4` (4.0 s, 1280×720, 30 fps, H.264, local only).
