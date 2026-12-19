# Issue #25 Verification — Launch-Broadcast Telemetry Overlay

Verified deterministically against live FlightCore runs (12503 physics frames across 3 full autopilot runs).

## Acceptance Criteria

| # | Criterion | Status | Evidence |
|---|-----------|--------|----------|
| 1 | Top-left panel: mission time, speed, altitude, V/S, H/S, propellant, throttle, phase | PASS | UTelemetryOverlayWidget + Canvas fallback consume FlightCore::BuildTelemetrySnapshot |
| 2 | Bottom engine-status bar: 33 booster (3C+10M+20O) or 6 ship (3SL+3Vac), lit & dimmed by throttle | PASS | FlightCore::GetEngineLayout + FlightCore::EngineBrightness (0.25 + 0.75 * throttle) |
| 3 | UMG added to StarshipLanding.Build.cs; Canvas HUD kept as fallback toggle | PASS | UMG in PublicDependencyModuleNames; ToggleHudMode bound to H / F2 |
| 4 | Data from FlightCore session; uint64_t per-engine bitmask shared with #26 plumes | PASS | FStepInfo::EngineBitmask, ComputeEngineBitmask, Niagara User.EngineBitmaskLow/High; ring/index mapping documented as game assumption |
| 5 | Displayed values within 1% or 1 display unit; lit icons == firing engines every frame | PASS | 12503 frames checked; 0 lit-icon mismatches, 0 display mismatches |
| 6 | Original shapes & fonts, zero SpaceX logos/wordmarks; FICTIONAL & HYPOTHETICAL banners kept | PASS | Zero SpaceX branding in HUD/UMG code; Illinois and LC-39B banners preserved from Sites.json |
| 7 | 16:9 (1280x720) & 16:10 (1280x800) screenshots + 720p H.264 preview clip | PASS | 5 local screenshots in docs/env-checks/local/ + issue25_telemetry_overlay_preview.mp4 |

## Worst-Case Display Parity Errors Across 12503 Real FlightCore Frames

- Mission time: max |0.0500 s| (limit max(1%, 0.1 s))
- Speed: max |0.0500 m/s| (limit max(1%, 0.1 m/s))
- Altitude: max |0.0500 m| (limit max(1%, 0.1 m))
- Vertical speed: max |0.0500 m/s| (limit max(1%, 0.1 m/s))
- Horizontal speed: max |0.0500 m/s| (limit max(1%, 0.1 m/s))
- Propellant: max |0.0500 t| (limit max(1%, 0.1 t))
- Throttle: max |0.5000 %| (limit max(1%, 1.0 %))

## Per-Engine Bitmask Mapping (Game Assumption)

- Super Heavy (Booster, 33 engines): bits 0..2 = Center ring (3, gimbaled, 0.19 R); bits 3..12 = Middle ring (10, gimbaled, 0.48 R); bits 13..32 = Outer ring (20, fixed, 0.81 R). Partial burns select opposite pairs.
- Starship (Ship, 6 engines): bits 0..2 = Sea-level center (3, gimbaled, 0.24 R); bits 3..5 = Vacuum outer (3, fixed, 0.62 R).
