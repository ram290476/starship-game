# Starship landing

A browser game that flies a Starship upper stage or a Super Heavy booster through a terminal descent and landing. It runs entirely on the client (Three.js, Vite, TypeScript). There is no backend and no `/api`.

Once this branch is on `main` and GitHub Pages is enabled, the live site is [https://starship.vellamsetti.com](https://starship.vellamsetti.com).

## Quick start

```bash
npm install
npm run dev
```

Open the URL Vite prints (usually `http://127.0.0.1:5173/`). Production build:

```bash
npm test
npm run build
npm run preview
```

`npm test` runs the physics and autopilot checks. `npm run build` typechecks and writes `dist/`.

## Launch a scenario

The setup screen picks the vehicle, site, pad, and destination, with an autopilot toggle and a randomize button. The same choices are in the query string, and a complete URL starts the flight immediately:

| Param | Values |
| --- | --- |
| `vehicle` | `ship` (or `starship`), `booster` (or `superheavy`) |
| `site` | `starbase`, `lc39a` (or `ksc`), `slc37` (or `cape`), `illinois` |
| `pad` | `A` or `B` where those pads exist; `1`–`10` at the fictional Illinois site; LC-39A is pad `A` |
| `dest` | `earth`, `moon`, `mars` |
| `autopilot` | `1` or `0` |

Examples:

- Ship, Earth return, Starbase Pad A, autopilot: `/?vehicle=ship&site=starbase&pad=A&dest=earth&autopilot=1`
- Booster catch on the Starbase tower: `/?vehicle=booster&site=starbase&pad=A&dest=earth&autopilot=1`
- Ship to the Moon from Pad B: `/?vehicle=ship&site=starbase&pad=B&dest=moon&autopilot=1`
- Booster onto Mars, manual: `/?vehicle=booster&site=lc39a&pad=A&dest=mars&autopilot=0`
- SLC-37 pad B, Earth: `/?vehicle=ship&site=slc37&pad=B&dest=earth&autopilot=1`
- Fictional Illinois pad 3: `/?vehicle=booster&site=illinois&pad=3&dest=earth&autopilot=1`

What each flight is:

- **Starship, Earth:** belly-flop at altitude, flip, then landing burn onto the pad.
- **Starship, Mars:** tilted entry in thin air, then flip and landing burn.
- **Starship, Moon:** no air, vacuum Raptors, pulsed landing burn.
- **Super Heavy, Earth, pad with a tower** (Starbase A/B, LC-39A, SLC-37 A/B): landing burn into the chopsticks.
- **Super Heavy anywhere else** (Moon, Mars, or the fictional Illinois pads): propulsive pad landing. Real boosters are caught, not legged down; the contact gear is a game stand-in.

## Controls

Shown on the HUD during flight.

| Key | Action |
| --- | --- |
| Shift or F | Throttle up |
| Ctrl or V | Throttle down |
| Space | Full throttle |
| X | Cut engines |
| W / S | Pitch |
| A / D | Yaw |
| Q / E | Roll |
| T | Toggle autopilot |
| C | Camera: cinematic, chase, tower, orbit |
| P | Pause |
| R | Restart this scenario |
| Esc | Back to setup |

The HUD shows altitude, vertical speed, horizontal speed, tilt, propellant %, throttle, T/W (against local gravity), engine count, and the guidance phase.

## Sites

Real launch sites in the sim, with **schematic** pad spacing so the whole site reads from the air. These are not surveys.

- **Starbase, Boca Chica.** Two pads with catch towers (Pad A / Pad 1 and Pad B / Pad 2), a tank farm, and the production site off to the west. Public reporting describes both orbital pads and their towers ([NASASpaceflight, Jan 2026](https://www.nasaspaceflight.com/2026/01/starship-foundations-2026/)). The integration tower built in 2022 is 146 m ([Guinness](https://www.guinnessworldrecords.com/world-records/694843-tallest-launch-tower)). The Gulf is to the east.
- **KSC LC-39A.** One Starship pad and catch tower ([Universe Today on the tower](https://www.universetoday.com/articles/spacex-is-now-constructing-the-starship-launch-tower-at-cape-canaveral)).
- **Cape Canaveral SLC-37.** Two pads with towers. SpaceX said in December 2025 it had approval to develop SLC-37 for Starship, and reporting describes two towers there ([NASASpaceflight](https://www.nasaspaceflight.com/2026/01/starship-foundations-2026/)).

### Illinois is fictional

No public source found for this project confirms a SpaceX **Starship launch site in Illinois**, or a plan for 10 Illinois pads. The in-game site is labeled **Fictional** on the setup screen, on the HUD, and as a sign on the pad field.

What the search did turn up:

- Scot Forge in Spring Grove, Illinois, has been described as a **supplier** for Starship and Super Heavy hardware, not a launch site. [AustinIO Starbase cluster note](https://austinio.com/spacex-starbase-cluster.php).
- A **10-pad** figure shows up in reporting about a proposed **Starbase Louisiana** (five complexes of two pads each), which is not Illinois. Same article.

The ten Illinois pads are a made-up prairie field so the “10 pads” case in the brief still exists without inventing a real SpaceX plan. There is no catch tower there.

## Physics

Fixed timestep `1/120` s, semi-implicit Euler, SI units. All vehicle and body numbers live in `src/data/constants.ts`. Each one has a source URL or is marked `// game assumption`.

- Gravity is constant: Earth **9.81**, Moon **1.62**, Mars **3.71** m/s² (flat surface, no curvature).
- Thrust tracks sea-level and vacuum Raptor figures. Specific impulse burns propellant with `ṁ = T / (Isp · g0)` and `g0 = 9.80665`. Tanks that run dry scale the thrust down for that step.
- A lit engine does not throttle below 40% (game assumption for the Raptor floor). Below that, the autopilot pulse-width-modulates.
- Drag uses an exponential atmosphere on Earth (`ρ0 = 1.217 kg/m³`, scale height 8.5 km) and Mars (`ρ0 = 0.016 kg/m³`, scale height 11.1 km). The Moon has none. Area and Cd blend between tail-first and broadside. Drag acts through the center of mass: flap moments are not modeled.
- Attitude is a rigid body. Gimbaled thrust at the engines makes a moment; RCS adds torque up to a limit. Inertia is a uniform cylinder using the public length and diameter.
- The autopilot flips upright, kills leftover horizontal speed, flies a suicide-burn speed schedule, then flares. On a catch it holds the booster in the chopstick window. Horizontal steering is gimbal, so the body can stay upright.
- A landing scores 0–1000. Success means vertical speed, horizontal speed, tilt, and position are all inside the window (tighter for a catch than for a pad). Hard impacts fail.

## Assets and deploy

Textures and the one photo are listed in [ASSETS.md](ASSETS.md). Credits are also an in-game screen. NASA media is public domain. The SpaceX Flickr photo is CC BY-NC 2.0 (non-commercial, with attribution). No SpaceX video is in the repo; official films are linked out.

GitHub Pages: `.github/workflows/pages.yml` builds with npm on push to `main` (and `workflow_dispatch`) and deploys `dist/` with `actions/upload-pages-artifact` and `actions/deploy-pages`. Vite `base` is `/`. `public/CNAME` is `starship.vellamsetti.com`.

## Known gaps

- Terminal descent only. No ascent, no orbital entry, no heating.
- Constant gravity and a flat pad. No planet curvature and no tower collision. You can fly through steel.
- Flaps are visual. They do not make aerodynamic moments, so the flip uses stronger RCS than a real cold-gas system.
- Ship dry mass is the 2021 “roughly 100 t” public figure, not a published Block 3 number. Booster empty mass is the published Block 2 value, 275 t. Landing propellant loads are residuals, not full tanks.
- Catch height is a game assumption on a 146 m tower (lift pins near the top of a 72 m booster).
- Site scenery is compressed and schematic.
- Moon and Mars use global NASA mosaics as surface color, not a specific landing-site ortho. Terrain bumps are procedural, not MOLA heights.
- Illinois is fictional. See above.
