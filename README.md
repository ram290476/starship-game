# Starship Landing Simulator

Playable browser 3D game simulating SpaceX **Starship** and **Super Heavy** terminal descent and landing, built with **Three.js**, **Vite**, and **TypeScript**.

**Live site (when deployed from `main`):** https://starship.vellamsetti.com

## Quick start (local)

```bash
npm install
npm run dev
```

Open the URL printed by Vite (usually http://localhost:5173).

```bash
npm test      # Vitest physics + autopilot headless landings
npm run build # production bundle to dist/
```

## Launch scenarios

Use the **setup screen** to pick vehicle, launch site, pad, destination, and autopilot—or open a deep link:

| Parameter | Values |
|-----------|--------|
| `vehicle` | `starship`, `booster` |
| `site` | `starbase`, `ksc39a`, `slc37`, `illinois` |
| `pad` | Site-specific pad id (`A`, `B`, …) |
| `dest` | `earth`, `moon`, `mars` |
| `autopilot` | `1` or `0` |

### Examples

- Starship, Starbase OLM tower pad, Earth return, autopilot:  
  `?vehicle=starship&site=starbase&pad=A&dest=earth&autopilot=1`
- Super Heavy chopstick catch at Starbase:  
  `?vehicle=booster&site=starbase&pad=A&dest=earth&autopilot=1`
- Moon landing from KSC:  
  `?vehicle=starship&site=ksc39a&pad=A&dest=moon&autopilot=0`
- Mars landing, manual:  
  `?vehicle=starship&site=slc37&pad=A&dest=mars&autopilot=0`

Pads support **launch and landing** from the setup flow (same scenario engine).

## Controls

| Key | Action |
|-----|--------|
| W / S | Throttle up / down |
| A / D | Gimbal pitch |
| Q / E | RCS pitch |
| Z / C | RCS roll |
| P | Toggle autopilot |
| Esc | Return to setup |

HUD shows altitude, vertical/horizontal speed, tilt, propellant %, throttle, and thrust-to-weight (T/W).

## Physics notes

- Fixed timestep (**120 Hz**), SI units, per-body gravity (Earth, Moon, Mars).
- Thrust, throttle limits, propellant depletion via sea-level Isp, mass = dry + propellant.
- Exponential atmosphere on Earth/Mars; **no drag** on the Moon.
- Attitude: gimbal + RCS torques with vehicle inertia.
- Landing scored on vertical/horizontal speed, tilt, and pad position error; booster **tower catch** uses tighter tolerances.

All constants live in `src/physics/constants.ts` with source URL comments or `// game assumption`.

## Illinois site research

The arena brief references an **Illinois** pad complex. Public sources consulted (Dec 2025) describe SpaceX’s planned **10-pad** facility as **Starbase Louisiana** (Vermilion Parish)—not Illinois. Examples:

- [AVweb — SpaceX plans 10-pad Louisiana launch site](https://avweb.com/aviation-news/space-flight/spacex-plans-10-pad-louisiana-launch-site/)
- [Aviation Week — Starbase Louisiana](https://aviationweek.com/space/launch-vehicles-propulsion/spacex-unveils-10-pad-spaceport-louisiana-starship)

No comparable public SpaceX 10-pad complex in **Illinois** was verified. The in-game **Illinois Plains Spaceport** is labeled **Fictional** in the UI and uses ten procedural pads for gameplay variety.

## Assets

See [ASSETS.md](./ASSETS.md). Visuals are procedural; NASA and SpaceX references are attributed on the **Credits** screen.

## Known gaps

- Terrain and launch sites are stylized low-poly layouts, not survey-grade models.
- Chopstick tower catch is represented as scoring tolerances + simplified tower geometry, not full mechanical simulation.
- No multiplayer, saves, or replay export.
- Autopilot is tuned for terminal descent; manual landings are harder on Mars/Earth.

## Arena

This repository may contain parallel arena candidate branches; production merges require owner sign-off per [issue #1](https://github.com/ram290476/starship-game/issues/1).