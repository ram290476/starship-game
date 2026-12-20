# Starship Game — Wiki

A playable 3D simulation of SpaceX **Starship** (Ship) and **Super Heavy** (Booster) flights, built in
**Unreal Engine 5.9 (C++)** on top of a pure-C++17 physics and autopilot core, **FlightCore**.
Repository: [ram290476/starship-game](https://github.com/ram290476/starship-game) · Web showcase: `starship.vellamsetti.com`

> This is a fan-made, personal, non-commercial project. It is **not affiliated with or endorsed by SpaceX**.

## What we are building

Realistic launches, flights, landings and tower catches at every Starship site, and human landings on the Moon and Mars:

| Area | What is simulated |
|---|---|
| **Starbase, Texas** | Pad 1 (Pad A / OLM A + Tower 1), Pad 2 (Pad B / OLM B + Tower 2), Stage 0 ground infrastructure (tank farm, Starhopper, blast/perimeter walls, water deluge, chopsticks, fuel QD arm), Production Site (Starfactory, Mega Bays 1 & 2, Gigabay, SPMT rollout along Highway 4) |
| **Florida** | KSC **LC-39A** and Cape Canaveral **SLC-37** (37A/37B, future pads), the Florida Gigabay; **LC-39B** is included as a **HYPOTHETICAL** scenario only (NASA's SLS pad, no Starship catch tower) |
| **10-pad high-cadence array** | Inspired by SpaceX's **Starbase, Louisiana 10-pad concept** for high-cadence Starlink launches; implemented as the Illinois 10-pad array (`P1A`…`P5B`), labelled **"Fictional — inspired by SpaceX's Louisiana concept"** |
| **Booster full flight** (`#28`) | 33-engine liftoff with clamp release, QD swing-away and deluge → ascent → hot staging → 13-engine boostback → return → `13 -> 5 -> 3` landing burn → chopsticks catch |
| **Ship full flight** (`#27`) | 6-engine (3 SL + 3 RVac) ascent → coast → 60° belly-flop → flip → `3 -> 2 -> 1` landing burn → pad landing or tower catch |
| **Moon** | Lunar gravity (1.62 m/s²), no atmosphere, LOLA south-pole Site 01 terrain — HLS-style human lunar landing vision |
| **Mars** | Mars gravity (3.73 m/s²), thin CO₂ atmosphere, Jezero crater terrain — human Mars landing vision |
| **Starbase, Louisiana** | **PLANNED** SpaceX site (announced Aug 25, 2026; Vermilion Parish): 10 pads in five two-tower complexes, a propellant farm per pad and a Gigabay, all schematic *([PR #63](https://github.com/ram290476/starship-game/pull/63), merged Dec 19, 2026)* |
| **Missions** | Starlink V3 (flown), rideshare, Starlab and Vast Haven-2 stations, a NASA observatory to L2, tanker to depot, depot to HLS, crewed and cargo Moon landings, crewed Mars landing; a mission timeline, then the part you fly. See [Missions](Missions) *([PR #63](https://github.com/ram290476/starship-game/pull/63), merged Dec 19, 2026)* |

Details: [Simulation Vision and Sites](Simulation-Vision-and-Sites)

## Wiki pages

* **[Local Setup](Local-Setup)** — Mac mini setup with the external drive: UE 5.9, Xcode/clang++, Python venv, terrain and reference caches, build/test/render commands, git-ignored files, media and licensing rules.
* **[Simulation Vision and Sites](Simulation-Vision-and-Sites)** — every launch/catch site, flight profile and mission goal, plus the photorealism standards.
* **[Missions](Missions)** — the ten missions, how the planner works, and what you fly at the end.
* **[Architecture and Verification](Architecture-and-Verification)** — FlightCore, `Sites.json`, `kit_dims.json`, the terrain pipeline, test suites and honest provenance/IoU standards.
* **[Assets and Rendering Pipeline](Assets-and-Rendering-Pipeline)** — every asset used to render the simulation: vehicle models, site kits, terrain data, effects, materials and reference media.
* **[Site Look: Spaceport Dusk](Site-Look)** — every launch site dressed and lit like Ram's Louisiana reference: dusk, lit towers with a stack at every pad, wet concrete, a lit avenue and a transporter.
* **[Render Scenarios](Render-Scenarios)** — the six most common scenarios as Movie Render Queue shots, the one-command render on the Mac mini, and the previz films.

## Current status (Dec 19, 2026)

* Issues `#17`–`#28` merged through PR `#62` (Booster full flight).
* Merged Dec 19, 2026: [PR #63](https://github.com/ram290476/starship-game/pull/63) adds the mission planner and ten missions, Starbase Louisiana (planned) with 10 pads and a Gigabay, the Florida Gigabay, SLC-37 future pads and cinematic camera presets. FlightCore 187 checks plus MissionCore 129 checks pass. Its Unreal-side changes still need a build on the Mac mini.
* Site look (Dec 20, 2026): Starbase, Louisiana and every other site use the "spaceport dusk" look from Ram's reference. See [Site Look](Site-Look).
* Render scenarios: six common scenarios (liftoff, booster catch, ship catch, tanker booster catch at LC-39A, crewed Moon and Mars landings) set up as 12 Movie Render Queue shots, with previz films from live FlightCore. See [Render Scenarios](Render-Scenarios).
* FlightCore: **187 checks, 0 failures**, all **42** autopilot runs pass (verified on the Mac mini with Apple clang, `-Werror`).
* Python pipeline tests: **79/79** pass.
* Still open for single remaining gates: `#17` (Tower 2 `t2_aerial` real-photo IoU `0.8068` vs `0.85`),
  `#19` (shared 43.2 m spherical-vs-UTM frame offset with `#42`/`#43`), `#24` (LC-39A `lc39a_side_2023` IoU `0.8483` vs `0.85`,
  and no CC/public-domain SLC-37A real photos). `#1` is the older Three.js browser simulator.
* In progress: a UE 5.9 photorealism pass focused on a single Starbase Pad 1 launch video (Stage 0 detail, PBR materials,
  plume, smoke, deluge steam, debris, clouds and pre-launch propellant-loading vapours), then realistic hot staging,
  boostback and return-to-launch-site renders matched to SpaceX launch footage.
