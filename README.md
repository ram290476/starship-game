# starship-game

A playable 3D game that simulates SpaceX Starship landings.

## Scope
- **Vehicles:** Starship upper-stage landings and Super Heavy booster landings, including tower catches.
- **Destinations:** the Moon and Mars, plus Earth return.
- **Launch sites:** Starbase, Texas (the most detailed); the fictional Illinois site with 10 launch pads (five pairs, each pair with its own tank farm), shown in the game as **Fictional — inspired by SpaceX's Louisiana concept**; and Florida. Players can launch from any pad.
- **Physics:** realistic gravity for each body, thrust, mass and fuel, atmospheric drag on Earth and Mars, attitude control, and landing tolerances.
- **Rendering:** realistic 3D renders.
- **Scenarios:** a setup screen where the player picks or randomizes the vehicle, site, pad and destination, with an auto-run (autopilot) mode.

## Assets
Visual reference comes only from SpaceX's official public images and videos, SpaceX render videos, and NASA images and videos for Moon content. Each asset keeps its license and attribution. NASA media is generally public domain. SpaceX Flickr images are CC BY-NC. This project is for personal, non-commercial use, and nothing is redistributed publicly.

## Credits
* Ship model: "SpaceX Starship Block 3" by Clarence365 (Sketchfab), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), modified (ship part separated from the full stack, transforms baked, recentred). Source: https://sketchfab.com/3d-models/spacex-starship-block-3-6f6c6f88a3eb4b4d822fdca66733fbb2
* Booster model: "SpaceX Starship Superheavy V3" by Ijsz23 (Sketchfab), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), modified (transforms baked, recentred, imported with Nanite). Source: https://sketchfab.com/3d-models/spacex-starship-superheavy-v3-12c91924d743465aac22f29ad8ba2e45
* Terrain & mapping (Starbase and Earth launch sites): elevation from U.S. Geological Survey 3D Elevation Program (3DEP, public domain); aerial imagery from USGS The National Map / USDA Farm Service Agency NAIP (public domain); shoreline from NOAA National Geodetic Survey CUSP (public domain); roads, building footprints, pads, and towers © OpenStreetMap contributors, licensed under [ODbL 1.0](https://www.openstreetmap.org/copyright).
* These are fan-made models. This project is not affiliated with or endorsed by SpaceX.
* Illinois site: labeled **Fictional — inspired by SpaceX's Louisiana concept**. No official SpaceX render of an Illinois pad exists; the stylised 10-pad layout is inspired by SpaceX's published Starbase, Louisiana 10-pad concept renders, which are used only as local reference and are never shipped. This does not imply any SpaceX endorsement. The terrain under it is real central Illinois farmland (Piatt/Champaign County, ~40.05°N, -88.45°W) from USGS 3DEP and NAIP.

## Status
Work in progress.
* **Unreal Engine 5.9 (C++)** — the current direction, in [`unreal/`](unreal/README.md): Windows setup, build steps, terrain and media pipelines, controls and licensing.
* Three.js web version — PR #2 (`arena/final`), kept for reference.
