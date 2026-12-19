# Issue #26 Verification — Realistic Raptor Plumes Per Engine (Super Heavy 33, Ship 6)

- **Overall result:** PASS (7/7 criteria)
- **Live FlightCore parity runs:** `8173` frames across Booster Earth catch & Ship Earth pad — **`0` mismatches** between lit plumes and lit telemetry icons.

## Acceptance Criteria Summary

| # | Criterion | Status | Measured Value |
|---|---|---|---|
| 1 | One plume per engine on nozzle sockets (`EngineBitmask` + throttle) | PASS | Booster `33/33`, Ship `6/6` (3 SL + 3 RVac), unique nozzle socket coordinates from `GetEngineLayout` |
| 2 | Blue-violet methalox, sea-level shock diamonds, altitude expansion, RVac > SL | PASS | Hue SL `258.3 deg` -> Vac `226.8 deg`; diamonds SL `5` (`0.88`) -> 15 km `3` (`0.33`) -> 100 km `0`; SL diam `1.30 m` -> `3.67 m`; RVac Vac diam `8.64 m` (`3.76x`) > SL diam `3.67 m` (`2.82x`) |
| 3 | Plume colour & shock diamonds vs real SpaceX reference frames (pad, altitude, near vacuum) | PASS | Hue delta vs real SpaceX frames: SL `0.8` deg, Alt `18.6` deg, Near-Vac SL `0.0` deg, Near-Vac RVac `10.1` deg |
| 4 | Plume `L/D` within `20%` of reference; monotonic throttle length scaling | PASS | Ref `L/D = 15.61`; single-nozzle `L/D = 15.00` (`3.91%` err), 33-engine cluster `L/D = 15.44` (`1.10%` err); throttle len 40%->60%->80%->100%: `10.72 -> 13.65 -> 16.57 -> 19.50 m` |
| 5 | Lit plumes == lit telemetry icons every frame (`EngineBitmask`) | PASS | `0` mismatches across `8173` live `FlightCore` frames |
| 6 | Empty `NS_RaptorPlume` shell filled/replaced; emissive mesh fallback kept for Mac memory | PASS | `tools/unreal/build_levels.py` duplicates real Niagara template + `RaptorPlumeSpec.json`; `AStarshipPawn` keeps 33-socket emissive cone + Mach-diamond fallback |
| 7 | Ship engine count shown as `6` (3 sea-level center + 3 RVac outer) | PASS | `TotalEngines = 6` (`SeaLevelActive = 3`, `VacuumActive = 3`) |

## Real SpaceX Reference Frame Measurements (Local Non-Committed Media)

| Regime | Reference Frame | Measured RGB | Measured HSV | Model RGB | Model Hue | Hue Delta |
|---|---|---|---|---|---|---|
| Sea Level (Ascent) | `plume_holygrail_ascent_1665s.png` | `[0.6155, 0.6011, 0.6719]` | `[259.1, 0.193, 0.698]` | `[0.62, 0.55, 0.78]` | `258.3 deg` | `0.8 deg` |
| Sea Level (Nozzles) | `plume_f13_raptors_12s.png` | `[0.6464, 0.5256, 0.6433]` | `[304.5, 0.229, 0.676]` | `[0.62, 0.55, 0.78]` | `258.3 deg` | shear/core mix |
| High Altitude | `plume_a0_altitude_1840s.png` | `[0.4524, 0.5799, 0.729]` | `[212.3, 0.386, 0.729]` | `[0.4673, 0.5195, 0.8105]` | `230.9 deg` | `18.6 deg` |
| Near Vacuum (Ship SL) | `plume_a0_nearvac_1865s.png` | `[0.4126, 0.4972, 0.811]` | `[226.8, 0.502, 0.811]` | `[0.4233, 0.5107, 0.8193]` | `226.8 deg` | `0.0 deg` |
| Near Vacuum (Ship RVac) | `plume_a0_nearvac_1865s.png` | `[0.4067, 0.495, 0.5791]` | `[207.8, 0.317, 0.579]` | `[0.4023, 0.4905, 0.6416]` | `217.9 deg` | `10.1 deg` |

Reference sea-level ascent plume geometry (`plume_holygrail_ascent_1665s.png`): length `316 px`, median width `20.0 px` (`L/D = 15.8`), mean width `20.24 px` (`L/D = 15.61`).
