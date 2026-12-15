# Arena notes (candidate A)

Branch: `arena/candidate-a`. No pull request, no merge, no deploy.

## What I built

A client-only terminal-descent game: Vite + TypeScript + Three.js, fixed-step SI physics, and a closed-loop autopilot that lands every vehicle × destination pair.

- **Ship:** Earth belly-flop then flip and landing burn; Mars tilt, flip, and burn; Moon vacuum-Raptor pulsed burn.
- **Booster:** chopstick catch on Earth pads that have a tower (Starbase A/B, LC-39A, SLC-37 A/B). Pad landing on the Moon, Mars, and the fictional Illinois field.
- **Sites:** Starbase (two towers, tank farm, production buildings, Gulf to the east), LC-39A, SLC-37 (two towers), and 10 Illinois pads marked **Fictional** in the setup screen, HUD, and a sign on the field.
- **Setup** with randomize, autopilot toggle, and direct launch from query params such as `?vehicle=booster&site=starbase&pad=A&dest=earth&autopilot=1`.
- **HUD:** altitude, vertical speed, horizontal speed, tilt, propellant, throttle, local T/W, engines, phase, and the key bindings.
- **Autopilot:** RCS flip, a short divert to kill horizontal speed, suicide-burn schedule, flare or catch hold. Horizontal steering is engine gimbal so the airframe can stay upright.
- **Rendering:** procedural stainless ship and booster (no imported vehicle model), plume shader, catch tower, per-body sky, NASA surface/globe textures, one credited SpaceX Flickr still.
- **Tests:** integrator, exponential drag, propellant depletion, landing score, and a headless autopilot run for all six vehicle × destination combos.
- **Pages:** `base: '/'`, `public/CNAME`, `.github/workflows/pages.yml` (npm build, `upload-pages-artifact`, `deploy-pages`, push to `main` and `workflow_dispatch`).

Screenshot: `docs/screenshots/starbase-descent.png` (headless Chrome, ship on the Earth burn over Starbase, tower and HUD in frame).

## Illinois

I did not find a public plan for a SpaceX Starship launch site in Illinois, or for 10 Illinois pads. Scot Forge in Spring Grove, Illinois, shows up as a supplier, not a pad. A 10-pad description belongs to reporting on a proposed Starbase Louisiana (five complexes × two pads), which is a different state. The Illinois field is labeled fictional in the UI and README, with those links. Details are in the README so this note does not invent a site.

## Alternatives I dropped

- **Orbital entry.** The brief asks for a terminal descent with an initial velocity and a flip or landing burn. A full heat-and-plasma entry would not change the landing score and would fight the autopilot tests.
- **Flap aero moments.** Drag is a force through the center of mass. Adding flap torques made the belly-flop flip a second control problem the tests had to solve, and the brief already accepts gimbal and RCS. RCS authority is marked as a game assumption so the flip still happens without those moments.
- **Body-tilt steering for the autopilot.** Tilting the whole vehicle to steer lagged the command and pumped horizontal speed. Gimbal (instant thrust-vector angle, RCS cancelling the moment) holds attitude near zero and still steers.
- **A long hover divert.** Early guidance tried to walk onto the pad while nearly hovering. It burned the landing propellant and limit-cycled on the tilt cap. The divert now only kills horizontal speed, then the suicide burn does the rest.
- **Illinois as a real 10-pad complex, or as “Starbase Louisiana under another name.”** The sources do not say that. Inventing pads in Illinois as fact would be worse than a clearly fictional field.
- **Catch towers on the Illinois pads.** The fiction is a prairie with pads, not a secret Mechazilla plan.
- **Rehosted SpaceX video, or a copyrighted vehicle mesh.** One CC BY-NC Flickr still, NASA public-domain maps, procedural geometry.
- **A full MOLA heightfield.** Global elevation rasters are large. Mars color is Viking PIA00407; relief is procedural and labeled as such.
- **Cannon.js / ammo.js.** The scoring tests need a small deterministic integrator with explicit mass, drag, and Isp. A third-party engine would hide those.

## Test results

`npx vitest run` (Vitest 2.1.9):

- `tests/physics.test.ts` — 7 passed (symplectic free-fall on the Moon, gimbal moment, Earth/Mars scale height, zero lunar drag, axial drag magnitude, Isp mass flow including empty tanks, landing score success and failure).
- `tests/autopilot.test.ts` — 7 passed (ship and booster on Earth, Moon, and Mars all score a successful landing; Illinois is fictional with 10 pads and no towers).

`npx tsc --noEmit && npx vite build` succeeded. The dev server (`npm run dev`) served the flight used for the screenshot.

## Known gaps

- No ascent, no orbit, no heating, no curvature, no tower collision.
- Catch altitude and the 40% throttle floor are game assumptions. Real catch precision is tighter than the playable window.
- Ship dry mass is the 2021 “roughly 100 t” line, not a Block 3 spec-sheet number. Booster empty mass is Block 2’s published 275 t. Landing propellant is a residual, not a full load.
- RCS is strong because flap torques are absent.
- Site meshes are compressed schematics.
- Moon and Mars ground color is a global mosaic, not a landing-site ortho.
- The Flickr photo is CC BY-NC 2.0. The Pages site is for the owner’s non-commercial deployment; the credit is on the Credits screen.
