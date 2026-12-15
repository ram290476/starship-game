# starship-game

A playable 3D game that simulates SpaceX Starship landings.

## Scope
- **Vehicles:** Starship upper-stage landings and Super Heavy booster landings, including tower catches.
- **Destinations:** the Moon and Mars, plus Earth return.
- **Launch sites:** Starbase, Texas (the most detailed); the planned Illinois site with 10 launch pads (labeled as fictional in the game if public sources can't confirm it); and Florida. Players can launch from any pad.
- **Physics:** realistic gravity for each body, thrust, mass and fuel, atmospheric drag on Earth and Mars, attitude control, and landing tolerances.
- **Rendering:** realistic 3D renders.
- **Scenarios:** a setup screen where the player picks or randomizes the vehicle, site, pad and destination, with an auto-run (autopilot) mode.

## Assets
Visual reference comes only from SpaceX's official public images and videos, SpaceX render videos, and NASA images and videos for Moon content. Each asset keeps its license and attribution. NASA media is generally public domain. SpaceX Flickr images are CC BY-NC. This project is for personal, non-commercial use, and nothing is redistributed publicly.

## Status
Work in progress.
* **Unreal Engine 5.9 (C++)** — the current direction, in [`unreal/`](unreal/README.md): Windows setup, build steps, terrain and media pipelines, controls and licensing.
* Three.js web version — PR #2 (`arena/final`), kept for reference.
