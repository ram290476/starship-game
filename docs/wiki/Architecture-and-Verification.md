# Architecture and Verification

## Layers

| Layer | Where | Role |
|---|---|---|
| **FlightCore** | `unreal/StarshipLanding/Source/StarshipLanding/{Public,Private}/FlightCore/` | Pure C++17 physics and autopilot, **no Unreal headers**. Fixed 120 Hz step, semi-implicit Euler, quaternion attitude, exponential atmosphere, mass flow from Isp, gimbal and RCS torques, landing and catch scoring |
| Unreal gameplay | `Source/StarshipLanding/` (pawn, game mode, HUD, telemetry widget, tower kit actor, launch-site props, rollout transport, cinematic camera, aerial director) | Drives FlightCore every tick and renders the scene |
| **MissionCore** | `FlightCore/MissionCore.{h,cpp}` | Pure C++17 mission planner: orbital mechanics, rocket equation, tanker and depot campaigns, propellant transfer, the mission timeline, and hand-over to a FlightCore landing or catch *(PR #63)* |
| Site data | `Content/Data/Sites.json` | Sites, pads, towers, destinations, fictional/hypothetical/planned labels, `opsStatus`, Gigabays |
| Mission data | `Content/Data/Missions.json` | Ten missions with status, facts, sources and game assumptions; mirrors `MissionCore.cpp` *(PR #63)* |
| Kit dimensions | `Content/Data/Kit/kit_dims.json` | Provenance-tracked dimensions for towers, mounts, tank farm, deluge, pads, production site, rollout and the Illinois array |
| Plume spec | `Content/Data/RaptorPlumeSpec.json` | Per-engine plume parameters for `/Game/FX/NS_RaptorPlume` and the emissive fallback |
| Terrain | `tools/terrain/`, `Content/Data/Terrain/*.json` | Landscape heightmaps and colour textures from free government data |

### FlightCore modes and bodies

* `EBody`: `Earth`, `Moon`, `Mars` (g = 9.82 / 1.62 / 3.73 m/s²; Moon has no atmosphere).
* `EVehicle`: `Ship`, `Booster`.
* `EMissionMode`: `Descent`, `ShipFullFlight`, `BoosterFullFlight`.
* MissionCore *(PR #63)*: `EMissionType` (9 types), `EShipVariant` (Starlink PEZ, cargo door, tanker, depot, HLS crew, HLS cargo, Mars crew), `BuildMissionPlan`, `PlanTankerCampaign`, `StepTransfer`, `FMissionSession`, `MakeTerminalScenario`.
* `FLaunchPadState`: clamp release, QD swing angle, deluge active/intensity, chopstick arm closure and catch time; read by `ATowerKitActor`.
* Block 3 figures: Ship 52 m with 6 Raptors; Booster 72 m with 33 Raptor 3. Each constant carries its source in `FlightCore.cpp`; dry masses, landing tolerances and catch geometry are marked `game assumption`.
* Catch rules: Super Heavy can be caught at any tower; the Ship only at Starbase Pad B. No catches off Earth or at pads without a tower.

## Terrain pipeline

`tools/terrain/build_terrain.py` downloads:

* Earth elevation: **USGS 3DEP** (1 m lidar where flown), public domain
* Earth imagery: **USGS NAIP Plus / USDA NAIP**, public domain
* Shoreline: **NOAA NGS CUSP**, public domain
* Roads, footprints, pads, towers: **OpenStreetMap**, ODbL 1.0
* Moon: **NASA GSFC PGDA LOLA 5 m DEM**, Site 01
* Mars: **USGS HiRISE DTM**, Jezero (CC0); MOLA 463 m fallback

It writes `heightmap.png`, `heightmap.r16`, `color.jpg`, `preview.jpg` and `landscape.json` per tile. Downloads are cached in
`/Volumes/backuphome/starship/terrain-cache/`; built tiles used by verification are in `/Volumes/backuphome/starship/terrain-out/`.
Cesium is listed in the `.uproject` but disabled; Google Photorealistic 3D Tiles are not used.

## Kit pipeline

`tools/kit/build_kit.py` is a standard-library GLB generator. It reads `kit_dims.json` and writes GLB parts plus `kit_report.json`
to git-ignored `unreal/ExternalMedia/kit/`. `tools/unreal/import_kit.py` imports them into `Content/EnvKit/` (git-ignored), and
`tools/unreal/build_levels.py` builds the site levels.

## Tests and CI

| Suite | Command | Result (Dec 19, 2026) |
|---|---|---|
| FlightCore C++ | Apple clang `-std=c++17 … -Werror` (see [Local Setup](Local-Setup)) | **187 checks, 0 failures**, 42 autopilot runs |
| MissionCore C++ | `ctest` (`missioncore_tests`) | **129 checks, 0 failures** |
| Python pipelines | `python -m unittest discover -s tools/tests -v` | **79/79** pass, including 4 render-scenario checks (shot windows and framing flown with live FlightCore) |

CI (`.github/workflows/unreal-ci.yml`) builds FlightCore with warnings as errors on `ubuntu-latest`, `windows-latest` and `macos-latest`,
runs the Python tests, and rejects files over 50 MB and committed media/raw data.

`tools/verify/dump_scenario_trace.cpp` flies any render scenario (full flight, mission hand-over or descent) on
autopilot and prints a 30 Hz trace; `scenario_previz.py` and `render_scenario_previews.py` use it for the
[Render Scenarios](Render-Scenarios) checks and previz films.

Per-issue verification scripts in `tools/verify/` compile small C++ dump programs (`dump_*_flight.cpp`, `dump_flightcore_*.cpp`)
against live FlightCore and write committed reports to `docs/env-checks/`.

## Provenance and honesty standards

* Every numeric entry in `kit_dims.json` records `value`, `unit`, `provenance` (`source: <url>`, `photo-measured`, or `game assumption`), a `method` where needed, and `verified`.
* Unsourced mission or profile constants in FlightCore are labelled `game assumption`.
* Fictional and hypothetical content keeps its label: **"Fictional — inspired by SpaceX's Louisiana concept"** and **HYPOTHETICAL**.
* **Real-photo outline IoU >= 0.85** is the silhouette standard. Only masks traced from real photographs or video frames count; render-vs-render IoU is never used. Overlays stay local.
* Open gates are reported as partial, not rounded up:
  * `#17`: Tower 2 `t2_aerial` IoU `0.8068` (5 of 6 views pass).
  * `#19`: shared 43.2 m spherical-vs-UTM frame offset (also affects `#42`/`#43`).
  * `#24`: LC-39A `lc39a_side_2023` IoU `0.8483`; no CC/public-domain SLC-37A real photos available.
