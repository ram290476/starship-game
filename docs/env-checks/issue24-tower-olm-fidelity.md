# Issue #24 — Launch Tower & Orbital Launch Mount Fidelity (Florida and Generic)

- **Verified date:** 2026-12-18
- **Overall status:** **4/5 PASS, 1/5 PARTIAL** (AC2 real-photo silhouette IoU: 2/3 LC-39A real-photo views >= 0.85, `lc39a_side_2023` = `0.8483`; SLC-37A real photos unavailable under construction Dec 2026; unbuilt/generic variants honestly marked N/A -> **Refs #24**).

## Acceptance Criteria Summary

| ID | Criterion | Measured | Target | Result |
|---|---|---|---|---|
| AC1 | Parameterised kit (height, section count, arm length, QD layout) | 5 variants + custom (128 m, 8 sec, 31 m, ship_qd_only) verified | Exact parameterised geometry | **PASS** |
| AC2 | P1 silhouette (IoU >= 0.85, 3 real-photo views), proportion (<=2% H, <=3m offset) & feature checklist | Proportion 5/5 PASS (0.00% H err); LC-39A real-photo IoU: 0.8483 / 0.8599 / 0.8758 (2/3 >= 0.85); SLC-37A real photos unavailable; unbuilt/generic N/A | IoU >= 0.85 on all real-photo views | **PARTIAL** |
| AC3 | Flame trench & water deluge details modelled per mount variant | 4 mount variants (SM_OLM_LC39A, SM_OLM_SLC37A, SM_OLM_Generic, SM_Pad_CatchOnly) with concrete trench/apron, deflector, deluge manifold & nozzles | Per-mount trench & deluge | **PASS** |
| AC4 | LOD0/LOD1/LOD2 in place; Scalability High budget met | All 8 parts LOD1 <= 45% (23.7%–43.8%), LOD2 <= 15% (8.9%–12.5%); max assembly VRAM 2.26 MB (<= 8.0 MB); 10-pad VRAM 22.56 MB (<= 64.0 MB); scene 76,748 <= 1,500,000 tris | LOD0-2 & budget met | **PASS** |
| AC5 | Catch animations work with detailed arms | 100.0 m catch altitude within [18 m, rail_max] for all 5 variants; 11.5 m arm spacing clears 9.0 m vehicle by 2.50 m; C++ ATowerKitActor + 92 FlightCore checks pass | Catch pose & clearance | **PASS** |

## 1. Parameterised Tower Variants (AC1)

| Variant | Height (m) | Sections | Arm Length (m) | QD Layout | Max Z w/ Crown (m) | Max X Reach (m) | LOD0 Tris | Pass |
|---|---:|---:|---:|---|---:|---:|---:|---|
| `lc39a_t1` | 144.5 | 9 | 29.0 | `ship_qd_plus_split_bqd` | 157.43 | 35.70 | 14,268 | PASS |
| `slc37a_t1` | 144.5 | 9 | 29.0 | `construction_none` | 158.88 | 35.70 | 13,792 | PASS |
| `slc37b_assumption` | 144.5 | 9 | 29.0 | `ship_qd_plus_split_bqd` | 157.43 | 35.70 | 14,268 | PASS |
| `generic_launch_tower` | 136.0 | 8 | 29.0 | `ship_qd_plus_split_bqd` | 148.93 | 35.70 | 13,024 | PASS |
| `generic_catch_only` | 120.0 | 7 | 27.0 | `catch_only_none` | 132.93 | 33.70 | 11,100 | PASS |
| *custom test* | 128.0 | 8 | 31.0 | `ship_qd_only` | 140.93 | 37.70 | 13,084 | PASS |

## 2. Real-Photo Silhouette IoU & Proportion (AC2)

Only outer-silhouette masks segmented from **real CC0 / CC-BY / CC-BY-SA photographs** count toward the 0.85 P1 silhouette threshold. Render-vs-render IoU is never used.

| Variant / View | Real-Photo Reference | 1024x1024 IoU | Target | Status |
|---|---|---:|---|---|
| `lc39a_t1` / `lc39a_side_2023` | Wikimedia Commons CC0 (SpaceX_Launch_Tower_at_Launchpad_39A.png, 2023) | **0.8483** | >= 0.85 | **BELOW 0.85** |
| `lc39a_t1` / `lc39a_oblique_2026` | Wikimedia Commons CC BY-SA 4.0 (Kennedy_Space_Center,_Launch_Complex_39A.jpg, Jan 18, 2026) | **0.8599** | >= 0.85 | **PASS** |
| `lc39a_t1` / `lc39a_axis_2022` | Wikimedia Commons CC BY 2.0 (SpaceX_Starship_Launch_Tower_at_KSC.jpg, Nov 21, 2022) | **0.8758** | >= 0.85 | **PASS** |
| `slc37a_t1` | Unavailable (under construction Dec 18, 2026; no CC/public-domain real photos on Wikimedia Commons or NASA Images) | N/A | >= 0.85 | **N/A (missing real ref)** |
| `slc37b_assumption` | Unbuilt assumption as of Dec 18, 2026 | N/A | N/A | **N/A (unbuilt)** |
| `generic_launch_tower` | Fictional/generic parameterised variant | N/A | N/A | **N/A (generic)** |
| `generic_catch_only` | Fictional/generic catch-only variant | N/A | N/A | **N/A (generic)** |

### Proportion Checks (Height <= 2%, Offset <= 3.0 m)

| Variant | Target Height (m) | Built Lattice Height (m) | Height Err (%) | Pad Offset (m) | Pass |
|---|---:|---:|---:|---:|---|
| `lc39a_t1` | 144.5 | 144.50 | 0.000% | 33.70 | PASS |
| `slc37a_t1` | 144.5 | 144.50 | 0.000% | 24.90 | PASS |
| `slc37b_assumption` | 144.5 | 144.50 | 0.000% | 35.42 | PASS |
| `generic_launch_tower` | 136.0 | 136.00 | 0.000% | 34.00 | PASS |
| `generic_catch_only` | 120.0 | 120.00 | 0.000% | 30.00 | PASS |

## 3. Per-Mount Flame Trench & Water Deluge Details (AC3)

| Variant | Kit Part | Deluge Type | Trench/Apron Span (m) | Deluge Nozzles | LOD0 Tris | Materials | Pass |
|---|---|---|---:|---:|---:|---|---|
| `lc39a_t1` | `SM_OLM_LC39A` | `split_deflector_water_deluge` | 70.9 | 16 | 1,896 | `MI_KitConcrete, MI_KitCryo_CH4, MI_KitCryo_LOX, MI_KitDeluge_Manifold, MI_KitHeatStain, MI_KitSteel_Dark, MI_KitSteel_Painted` | PASS |
| `slc37a_t1` | `SM_OLM_SLC37A` | `excavated_trench_stubs` | 70.9 | 0 | 384 | `MI_KitConcrete, MI_KitDeluge_Manifold, MI_KitSteel_Dark, MI_KitSteel_Painted` | PASS |
| `generic_launch_tower` | `SM_OLM_Generic` | `split_deflector_water_deluge` | 64.0 | 16 | 1,896 | `MI_KitConcrete, MI_KitCryo_CH4, MI_KitCryo_LOX, MI_KitDeluge_Manifold, MI_KitHeatStain, MI_KitSteel_Dark, MI_KitSteel_Painted` | PASS |
| `generic_catch_only` | `SM_Pad_CatchOnly` | `perimeter_washdown_ring` | 38.0 | 12 | 732 | `MI_KitConcrete, MI_KitDeluge_Manifold, MI_KitHeatStain, MI_KitSteel_Dark, MI_KitSteel_Painted` | PASS |

## 4. LOD0 / LOD1 / LOD2 & Scalability High Budget (AC4)

- **LOD policy:** LOD0 (screen >= 1.0 / 0–150 m), LOD1 (screen 0.35 / 150–600 m, <= 45% tris), LOD2 (screen 0.12 / 600+ m, <= 15% tris).
- **Scalability High budget:** scene 76,748 <= 1,500,000 tris; max single tower+OLM VRAM 2.256 MB <= 8.0 MB; 10-pad Illinois VRAM 22.556 MB <= 64.0 MB; target 60 fps (16.67 ms frame / <= 2.5 ms tower+OLM GPU draw).

| Kit Part | LOD0 Tris | LOD1 Tris | LOD1 % | LOD2 Tris | LOD2 % | All-LOD VRAM (MB) | Pass |
|---|---:|---:|---:|---:|---:|---:|---|
| `SM_Tower_LC39A` | 14,268 | 3,408 | 23.9% | 1,440 | 10.1% | 1.969 | PASS |
| `SM_Tower_SLC37A` | 13,792 | 3,372 | 24.4% | 1,452 | 10.5% | 1.917 | PASS |
| `SM_Tower_Generic` | 13,024 | 3,156 | 24.2% | 1,296 | 10.0% | 1.800 | PASS |
| `SM_Tower_CatchOnly` | 11,100 | 2,748 | 24.8% | 1,140 | 10.3% | 1.544 | PASS |
| `SM_OLM_LC39A` | 1,896 | 720 | 38.0% | 168 | 8.9% | 0.287 | PASS |
| `SM_OLM_SLC37A` | 384 | 168 | 43.8% | 48 | 12.5% | 0.062 | PASS |
| `SM_OLM_Generic` | 1,896 | 720 | 38.0% | 168 | 8.9% | 0.287 | PASS |
| `SM_Pad_CatchOnly` | 732 | 288 | 39.3% | 72 | 9.8% | 0.112 | PASS |

## 5. Catch Animation & Clearance Compatibility (AC5)

| Variant | Tower Height (m) | Rail Max Z (m) | Catch Alt (m) | Arm Reach (m) | Pad Offset (m) | Radial Margin (m) | Pass |
|---|---:|---:|---:|---:|---:|---:|---|
| `lc39a_t1` | 144.5 | 134.5 | 100.0 | 35.4 | 33.70 | 2.50 | PASS |
| `slc37a_t1` | 144.5 | 134.5 | 100.0 | 35.4 | 24.90 | 2.50 | PASS |
| `slc37b_assumption` | 144.5 | 134.5 | 100.0 | 35.4 | 35.42 | 2.50 | PASS |
| `generic_launch_tower` | 136.0 | 126.0 | 100.0 | 35.4 | 34.00 | 2.50 | PASS |
| `generic_catch_only` | 120.0 | 110.0 | 100.0 | 33.4 | 30.00 | 2.50 | PASS |
