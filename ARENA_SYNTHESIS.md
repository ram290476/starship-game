# Arena synthesis

Issue #1: a playable Starship / Super Heavy landing game. Two candidates were built in parallel and merged into `arena/final` by hand.

- **Candidate A**: `arena/candidate-a` (6a0a6ed), built by Grok 4.7.
- **Candidate B**: `arena/candidate-b` (41f6f7e), built by Composer 2.5 via Clue.

**No cross-judge model was used.** Ram skipped choosing a judge model, so Facto scored both candidates by hand against the six criteria below, from real installs, test runs, builds and browser play-checks.

## Base: candidate A (45/60 vs 32/60)

| Criterion | A | B |
| --- | ---: | ---: |
| Physics realism and sourced constants | 8 | 4 |
| Autopilot lands every vehicle × destination | 9 | 6 |
| Rendering and Starbase detail | 8 | 3 |
| Setup screen, UX, Credits | 7 | 6 |
| Tests and build health | 7 | 7 |
| Ease of extending | 6 | 6 |

Why A: a quaternion rigid-body sim with sourced Block 3 figures and an autopilot that already landed every case, plus far stronger rendering (lattice towers with animated chopsticks, tank farm, production site, NASA textures). B's code is tidy, but its physics constants are mostly unsourced aggregates, its attitude model is pitch/roll only, and its booster-to-Mars run failed in the browser because tower-catch tolerances were applied off Earth.

## Grafts from B (by hand)

1. **Setup-screen affordances**: the collapsible *Manual controls* panel and catch-capability tags in the pad list (B tagged "(tower catch)"; the final build says "(booster + ship catch)", "(booster catch)" or "(no tower)").
2. **Playwright smoke and screenshot run** (B's `tests/screenshot.spec.ts` + `playwright.config.ts`), extended to fly the booster catch, the ship catch, a Mars landing and a Moon landing, check Credits, and check the manual throttle. It replaces A's puppeteer script with its hard-coded Chrome path. Run it with `npm run e2e`.

## Changes beyond the grafts

- **Data-driven sites**: one file per site in `src/data/sites/`, loaded by `import.meta.glob`. Positions are `{ lat, lon, source }` from OpenStreetMap or `{ x, z, note }` when schematic. Pad spacing, tower placement and orientation, tower heights and the Starbase tank farm now come from the map. Query-param aliases live in the site file.
- **Fact fixes** from `grounding/GROUNDING.md`: g Earth 9.82 and Mars 3.73 (were 9.81 / 3.71), Mars scale height 11.0 km (the NASA fact sheet; A had 11.1 km), `engineCount` 6 and 33, per-pad tower heights 143 / 144.5 m (A used 146 m from Guinness), dry masses, Raptor Vacuum thrust and tolerances labelled as game assumptions with source URLs. Pad coordinates for Starbase A/B, LC-39A and SLC-37A. SLC-37B stays schematic because no public coordinates exist.
- **Ship catch** at Starbase Pad B (OLP-2) only, the one tower Wikipedia describes as able to catch a ship.
- **Mars ground texture fix** found in play-check: A tiled the Viking *globe* photo (PIA00407, a disc on black) as ground, which rendered as repeating discs with black gaps. It now uses a public-domain USGS Viking MDIM 2.1 crop over Isidis Planitia, mirror-tiled (193 KB).
- **Camera fix** found in play-check: the cinematic camera aimed at the pad below 640 m, so the descending vehicle was out of frame. It now frames the vehicle and the pad.
- **Illinois** stays labelled Fictional; its note now points at Starbase Louisiana (not modelled yet).
- **CI**: `.github/workflows/ci.yml` runs `npm test` and `npm run build` on pull requests. The Pages workflow is unchanged (deploys only on `main` or `workflow_dispatch`).
- Credits and ASSETS.md now credit OpenStreetMap (ODbL) for coordinates.

## Rejected and why

- **B's renderer and vehicle models**: much less detailed than A's.
- **B's constants**: ship length 50 m, aggregate thrust not tied to engine count, ρ0 1.225 and 0.02, residual-propellant numbers presented as specs.
- **B's Starbase pads "Sanchez Site B" and "Massey Test C"**: these are a rocket garden and a test site, not launch pads.
- **B's Euler pitch/roll integrator**: A's quaternion rigid body is more general.
- **Extra NASA textures from the grounding pack**: A already ships downscaled Blue Marble, LRO Moon and Viking Mars textures (476 KB in public/). The 2.1 GB MOLA DEM and the other large grounding files were not committed.
- **Starbase Louisiana**: real and sourced, but held back until Ram decides (see README).

## Verification on `arena/final`

See the PR body for the final numbers. Summary: `npm ci` ok; `npm test` 108/108 (7 physics, 8 site and constant checks, 90 autopilot landings over every site × pad × vehicle × destination, 3 catch-rule checks); `npm run build` ok; `npm run e2e` against `vite preview` 6/6 (setup + Credits, booster catch, ship catch, Mars, Moon, manual throttle). Screenshots are in `docs/screenshots/`.
