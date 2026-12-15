# Arena Candidate B — notes

## Branch

`arena/candidate-b`

## What was built

- **Stack:** Vite + TypeScript + Three.js, client-only, `base: '/'`, `public/CNAME` → `starship.vellamsetti.com`.
- **Physics:** Single `src/physics/constants.ts` module; fixed 120 Hz integrator; gravity per body; exponential drag (Earth/Mars); thrust/throttle/Isp propellant depletion; gimbal + RCS with inertia; landing score + tower-catch tolerances.
- **Vehicles:** Procedural stainless PBR Starship and Super Heavy meshes, engine plume, body-specific sky/terrain.
- **Sites:** Starbase (tanks, build tent, chopsticks), KSC LC-39A, SLC-37, **Fictional** Illinois 10-pad complex.
- **UI:** Setup (pick/randomize), HUD, result scoring, Credits with attributions.
- **Autopilot:** Suicide-burn altitude logic + PD attitude + lateral guidance; headless coverage for all vehicle × destination pairs.
- **CI:** `.github/workflows/pages.yml` (build on `main` + `workflow_dispatch` only — no deploy from this branch).
- **Docs:** README, ASSETS.md, Playwright screenshot under `docs/screenshots/`.

## Brief vs issue #1

- Issue #1 lists an Illinois 10-pad site “if public sources confirm.” This brief **requires** an Illinois site labeled **Fictional** when unconfirmed. Candidate B follows the **brief** (Fictional Illinois + README Louisiana research).
- Issue mentions videos as local reference only; brief allows **outbound YouTube links** only — implemented on Credits, no video files in repo.

## Alternatives rejected

| Alternative | Why rejected |
|-------------|----------------|
| Loaded GLTF Starship models | Copyright/size risk; brief prefers procedural geometry. |
| Full 3-DOF + yaw coupling | Stability and scope; landed on 2-D guidance plane with roll for crossrange. |
| Backend physics or `/api` | Brief forbids; keeps GitHub Pages deployment simple. |
| Relaxed autopilot tests (skip booster/moon) | Brief requires all vehicle × destination autopilot landings. |

## Test and build results

```
npm test   — 14/14 passed (Vitest)
npm run build — passed (tsc + vite)
npm run screenshot — passed (Playwright → docs/screenshots/setup-screen.png)
```

## Illinois site finding

Public reporting (Aug 2025) describes SpaceX’s planned **10-pad** site as **Starbase Louisiana** (Vermilion Parish), not Illinois. No verified public SpaceX multi-pad complex in Illinois was found. In-game **Illinois Plains Spaceport** is marked **Fictional**; README links AVweb and Aviation Week articles.

## Asset size

Committed runtime assets: **~0 MB** of external imagery (procedural only). Production `dist/` bundle ≈ **0.49 MB** JS + **0.001 MB** CSS (excluding node_modules). Well under the ~25 MB cap.

## Known gaps

- Site layouts are symbolic, not georeferenced.
- Tower catch has no arm/contact physics—only approach tolerances.
- Manual landing difficulty is intentionally high compared to autopilot.
- Illinois pads are fictional; Louisiana Starbase not modeled as a separate site (could be grafted from another candidate).
- Dynamic `import()` for randomize in setup causes a harmless Vite chunk warning.