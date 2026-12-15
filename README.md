# Starship landing

A browser game that flies a Starship upper stage or a Super Heavy booster through a terminal descent and landing on Earth, the Moon or Mars, including chopstick tower catches. It runs entirely on the client (Three.js, Vite, TypeScript). There is no backend and no `/api`.

**Live URL:** [https://starship.vellamsetti.com](https://starship.vellamsetti.com). The site goes live after this branch is merged to `main` (with Ram's sign-off) and the `starship` CNAME record at GoDaddy points to `ram290476.github.io`. Until then, run it locally.

## Quick start

```bash
npm ci          # or npm install
npm run dev     # open the URL Vite prints, usually http://127.0.0.1:5173/
```

Checks and a production build:

```bash
npm test        # physics unit tests, site-data checks, and 90 autopilot landings (every site x pad x vehicle x destination)
npm run build   # typecheck, then write dist/
npm run preview # serve dist/ at http://127.0.0.1:4173/
npm run e2e     # optional: Playwright smoke run in a real browser; refreshes docs/screenshots/
```

`npm run e2e` needs a Chromium. Either run `npx playwright install chromium` once, or point it at a system Chrome with `CHROME_PATH=/usr/bin/google-chrome npm run e2e`.

## Launch a scenario

The setup screen picks the vehicle, location, pad and destination, with an **Autopilot** toggle and a **Randomize** button. It shows each pad's coordinates and build status, and tags pads with what their tower can catch. The same choices work as query parameters, and a complete URL starts the flight immediately.

| Param | Values |
| --- | --- |
| `vehicle` | `ship` (or `starship`), `booster` (or `superheavy`) |
| `site` | `starbase` (or `boca`, `texas`), `lc39a` (or `ksc`), `slc37` (or `cape`), `illinois` (fictional) |
| `pad` | Starbase `A` (OLP-1) or `B` (OLP-2); LC-39A `A`; SLC-37 `A` or `B`; Illinois `1` to `10` |
| `dest` | `earth`, `moon`, `mars` |
| `autopilot` | `1` (autopilot flies) or `0` (you fly) |

By vehicle and destination:

| Scenario | Example |
| --- | --- |
| Super Heavy, Earth, tower catch at Starbase Pad A | [`/?vehicle=booster&site=starbase&pad=A&dest=earth&autopilot=1`](/?vehicle=booster&site=starbase&pad=A&dest=earth&autopilot=1) |
| Starship, Earth, **ship catch** at Starbase Pad B (OLP-2) | [`/?vehicle=ship&site=starbase&pad=B&dest=earth&autopilot=1`](/?vehicle=ship&site=starbase&pad=B&dest=earth&autopilot=1) |
| Starship, Earth, pad landing at Starbase Pad A | [`/?vehicle=ship&site=starbase&pad=A&dest=earth&autopilot=1`](/?vehicle=ship&site=starbase&pad=A&dest=earth&autopilot=1) |
| Starship, Moon | [`/?vehicle=ship&site=starbase&pad=A&dest=moon&autopilot=1`](/?vehicle=ship&site=starbase&pad=A&dest=moon&autopilot=1) |
| Starship, Mars | [`/?vehicle=ship&site=starbase&pad=A&dest=mars&autopilot=1`](/?vehicle=ship&site=starbase&pad=A&dest=mars&autopilot=1) |
| Super Heavy, Moon (pad landing) | [`/?vehicle=booster&site=starbase&pad=A&dest=moon&autopilot=1`](/?vehicle=booster&site=starbase&pad=A&dest=moon&autopilot=1) |
| Super Heavy, Mars (pad landing), you fly | [`/?vehicle=booster&site=starbase&pad=A&dest=mars&autopilot=0`](/?vehicle=booster&site=starbase&pad=A&dest=mars&autopilot=0) |

By site:

| Site | Example |
| --- | --- |
| Starbase Pad B, booster catch | [`/?vehicle=booster&site=starbase&pad=B&dest=earth&autopilot=1`](/?vehicle=booster&site=starbase&pad=B&dest=earth&autopilot=1) |
| KSC LC-39A, booster catch | [`/?vehicle=booster&site=lc39a&pad=A&dest=earth&autopilot=1`](/?vehicle=booster&site=lc39a&pad=A&dest=earth&autopilot=1) |
| KSC LC-39A, ship to the Moon | [`/?vehicle=ship&site=lc39a&pad=A&dest=moon&autopilot=1`](/?vehicle=ship&site=lc39a&pad=A&dest=moon&autopilot=1) |
| Cape SLC-37 Pad A, booster catch | [`/?vehicle=booster&site=slc37&pad=A&dest=earth&autopilot=1`](/?vehicle=booster&site=slc37&pad=A&dest=earth&autopilot=1) |
| Cape SLC-37 Pad B, ship Earth return | [`/?vehicle=ship&site=slc37&pad=B&dest=earth&autopilot=1`](/?vehicle=ship&site=slc37&pad=B&dest=earth&autopilot=1) |
| Illinois (fictional) pad 3, booster pad landing | [`/?vehicle=booster&site=illinois&pad=3&dest=earth&autopilot=1`](/?vehicle=booster&site=illinois&pad=3&dest=earth&autopilot=1) |

What each flight is:

- **Starship, Earth:** belly-flop at altitude, flip, landing burn. At Starbase Pad B it ends in the chopsticks, because only OLP-2 is described as able to catch a ship ([Wikipedia](https://en.wikipedia.org/wiki/SpaceX_Starbase)). Everywhere else it lands on the pad.
- **Starship, Mars:** tilted arrival in thin air, then flip and landing burn on the sea-level Raptors.
- **Starship, Moon:** no air, Raptor Vacuum engines, pulsed landing burn.
- **Super Heavy, Earth, pad with a tower** (Starbase A/B, LC-39A, SLC-37 A/B): landing burn into the chopsticks.
- **Super Heavy anywhere else** (Moon, Mars, fictional Illinois): propulsive pad landing. Real boosters are caught, not legged down; the contact gear is a game stand-in.

Off Earth, the selected site's pad layout is reused as the landing zone (no towers).

## Controls

The setup screen has a **Manual controls** panel, and the HUD shows them during flight.

| Key | Action |
| --- | --- |
| Shift or F | Throttle up |
| Ctrl or V | Throttle down |
| Space | Full throttle |
| X | Cut engines |
| W / S | Pitch |
| A / D | Yaw |
| Q / E | Roll |
| T | Toggle autopilot (take over mid-flight, or hand back) |
| C | Camera: cinematic, chase, tower, orbit |
| P | Pause |
| R | Restart this scenario |
| Esc | Back to setup |

The HUD shows altitude, vertical speed, horizontal speed, tilt, propellant %, throttle, T/W against local gravity, engine count and the guidance phase.

## Sites

Each site is one data file in [`src/data/sites/`](src/data/sites). Positions come from OpenStreetMap (© OpenStreetMap contributors, ODbL), converted to metres around the site origin, so pad spacing and tower placement match the map. Anything without public coordinates is marked `Schematic` with a note.

- **Starbase, Boca Chica.** Pad A (OLP-1, 143 m tower; decommissioned Oct 2025 for a V3 upgrade) and Pad B (OLP-2, 144.5 m tower; active, the only ship-catch tower). The towers are about 348 m apart, as on the map. The tank farm sits north of Pad A. The production site is about 3.4 km away in reality and is compressed here.
- **KSC LC-39A.** The Starship pad and its 144.5 m tower ([Wikipedia](https://en.wikipedia.org/wiki/Kennedy_Space_Center_Launch_Complex_39A)).
- **Cape Canaveral SLC-37.** SpaceX lists two Starship pads ([spacex.com/sites](https://www.spacex.com/sites)). Pad A uses the mapped SLC-37A tower. **SLC-37B has no public coordinates, so its position is schematic.**

### Add a site

Create `src/data/sites/<id>.ts` that default-exports `defineSite({...})` (see [`src/data/siteTypes.ts`](src/data/siteTypes.ts) and the existing files). Give each position as `{ lat, lon, source }` or as `{ x, z, note }` when it is schematic. The registry loads every file in that folder, so the setup screen, query parameters, tests and renderer pick it up with no other edits. `npm test` then flies every vehicle and destination from each new pad.

### Illinois is fictional

No public source was found for a SpaceX **launch site in Illinois**, with 10 pads or any other number. The in-game site is labelled **Fictional** on the setup screen, on the HUD and on a sign at the pad field.

The real planned 10-pad site is **Starbase Louisiana**, near Pecan Island, Vermilion Parish (29.6467°N, 92.4531°W; 10 pads in 5 complexes of 2; announced Aug 25, 2026; [Wikipedia](https://en.wikipedia.org/wiki/SpaceX_Starbase,_Louisiana), [Reuters](https://www.reuters.com/business/media-telecom/spacex-build-starship-spaceport-louisiana-2026-08-25/)). "Illinois" may be a mishearing of "Louisiana". Louisiana is **not modelled yet**. If Ram wants it, it is one new file in `src/data/sites/` (and the Illinois file can be deleted or kept as fictional).

## Physics

Fixed timestep 1/120 s, semi-implicit Euler, SI units. Vehicle and body numbers live in [`src/data/constants.ts`](src/data/constants.ts), each with a source URL or a `// game assumption` label.

| Quantity | Value | Source |
| --- | --- | --- |
| Gravity | Earth 9.82, Moon 1.62, Mars 3.73 m/s² | [NASA fact sheets](https://nssdc.gsfc.nasa.gov/planetary/factsheet/) |
| Earth atmosphere | ρ0 1.217 kg/m³, scale height 8.5 km | [NASA Earth fact sheet](https://nssdc.gsfc.nasa.gov/planetary/factsheet/earthfact.html) |
| Mars atmosphere | ρ0 ≈ 0.016 kg/m³, scale height 11.0 km | [NASA Mars fact sheet](https://nssdc.gsfc.nasa.gov/planetary/factsheet/marsfact.html) |
| Moon | No drag | NASA Moon fact sheet |
| Ship | 52 m × 9 m, 1,600 t propellant, 6 Raptors (3 sea-level + 3 vacuum) | [SpaceX](https://www.spacex.com/vehicles/starship/) |
| Booster | 72 m × 9 m, 3,650 t propellant, 33 Raptors (13 inner used for landing) | [SpaceX](https://www.spacex.com/vehicles/starship/) |
| Raptor 3 | 250 tf sea level, 275 tf vacuum | [Wikipedia: Raptor](https://en.wikipedia.org/wiki/SpaceX_Raptor) |
| Isp | 330 s sea level, 350 s vacuum; Raptor Vacuum 380 s | [Wikipedia: Super Heavy](https://en.wikipedia.org/wiki/SpaceX_Super_Heavy), [Starship](https://en.wikipedia.org/wiki/SpaceX_Starship) |
| Tower heights | 143 m and 144.5 m | OpenStreetMap height tags |

**Game assumptions** (no official figure exists): ship dry mass 100 t (Musk, 2021, early ship), booster dry mass 275 t (Wikipedia, listed under Block 2), Raptor Vacuum thrust, the 40% throttle floor, RCS torque, drag coefficients, chopstick height, propellant left at the start of the descent, and **all landing and catch tolerances**.

- Thrust and mass flow follow `ṁ = T / (Isp · g0)` with `g0 = 9.80665`. Thrust blends from sea-level to vacuum with ambient density.
- Drag uses the exponential atmosphere above. Drag acts through the centre of mass; flap moments are not modelled.
- Attitude is a rigid body: gimbal moments plus RCS torque, uniform-cylinder inertia.
- The autopilot flips upright, kills horizontal speed, flies a suicide-burn speed schedule, then flares, or holds the chopstick window on a catch.
- A landing scores 0 to 1000. Success needs vertical speed, horizontal speed, tilt and position inside the window (tighter for a catch). Hard impacts fail.

## Assets and deploy

Every asset is listed in [ASSETS.md](ASSETS.md) and on the in-game **Credits** screen. NASA media is public domain. The SpaceX Flickr photo is CC BY-NC 2.0 (non-commercial, attribution). No SpaceX video is in the repo; official films are linked only.

GitHub Pages: [`.github/workflows/pages.yml`](.github/workflows/pages.yml) builds and deploys `dist/` only on push to `main` or `workflow_dispatch`. [`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs `npm test` and `npm run build` on pull requests. Vite `base` is `/`. `public/CNAME` is `starship.vellamsetti.com`.

## Known gaps

- Terminal descent only. No ascent, boostback, orbital entry or heating.
- Constant gravity, flat ground, no tower collision; you can fly through steel.
- Flaps are visual and make no aerodynamic moments, so the flip leans on stronger RCS than a real cold-gas system.
- The chopstick catch is scored by a tolerance window; the arms close as an animation, with no contact physics.
- Dry masses and tolerances are game assumptions (see above).
- SLC-37B position, the Starbase shoreline, the LC-39A and SLC-37 tank farms, and the Starbase production site distance are schematic.
- Moon and Mars use global NASA mosaics as surface colour, not a specific landing-site map. Terrain bumps are procedural.
- Off Earth, the launch site's pad layout is reused as the landing zone.
- Illinois is fictional; Starbase Louisiana is not modelled yet.
- The JS bundle is about 0.5 MB (Three.js); Vite prints a chunk-size warning.
