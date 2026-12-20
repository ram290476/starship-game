# starship-game

A playable 3D game that simulates SpaceX Starship launches, missions, landings and tower catches.

## Scope
- **Vehicles:** Starship upper-stage landings and Super Heavy booster landings, including tower catches.
- **Destinations:** the Moon and Mars, plus Earth return.
- **Launch sites:** Starbase, Texas (the most detailed, Pad 1 and Pad 2); Florida: KSC LC-39A, Cape Canaveral SLC-37 (37A and 37B, shown as future pads) and LC-39B (HYPOTHETICAL), plus the Florida Gigabay; **Starbase, Louisiana** (PLANNED: announced Aug 25, 2026, not built), with 10 pads in five two-tower complexes, a propellant farm per pad and a Gigabay, all schematic; and the fictional Illinois site with 10 launch pads (five pairs, each pair with its own tank farm), shown in the game as **Fictional — inspired by SpaceX's Louisiana concept**. Players can launch from any pad.
- **Missions:** Starlink V3 deployment (flown), rideshare customer satellites, Starlab and Vast Haven-2 stations, a NASA observatory to Sun-Earth L2, tanker flights to a propellant depot, depot-to-HLS propellant transfer, crewed and cargo Moon landings, and a crewed Mars landing. Each plays a time-warped mission timeline (orbital mechanics, rocket equation, tanker logistics) and then hands over to the part you fly: the landing on the Moon or Mars, the ship's return, or the booster catch. See [`Content/Data/Missions.json`](unreal/StarshipLanding/Content/Data/Missions.json) and the wiki's *Missions* page.
- **Physics:** realistic gravity for each body, thrust, mass and fuel, atmospheric drag on Earth and Mars, attitude control, and landing tolerances.
- **Rendering:** realistic 3D renders.
- **Scenarios:** a setup screen where the player picks or randomizes the vehicle, mission, site, pad and destination, with an auto-run (autopilot) mode.
- **Site look:** every launch site is dressed and lit like Ram's reference for Starbase, Louisiana: dusk, a stack beside every lit tower, wet concrete, a lit avenue and a transporter ([`SiteLook.json`](unreal/StarshipLanding/Content/Data/SiteLook.json); art direction, game assumptions). Photoreal materials (CC0 textures), volumetric haze and vapour, and a `film` render preset. `?Look=day` turns it off.
- **Renders:** the most common scenarios (liftoff, booster catch, ship catch, a tanker flight's booster catch at LC-39A, crewed Moon and Mars landings) plus a liftoff down Louisiana's row of pads are set up as Movie Render Queue shots in [`RenderScenarios.json`](unreal/StarshipLanding/Content/Data/RenderScenarios.json); `zsh tools/mac/render_scenarios.sh` renders them all on the Mac mini. Previz contact sheets: [`docs/render-previews/`](docs/render-previews/).
- **Cinematic look:** shot presets for the tracking camera (broadcast telephoto, tower level for catches, low surface view on the Moon and Mars), coastal haze at the Gulf sites, light filmic post-processing, and a Cinematic / Performance render preset on `G`.

## Assets
Visual reference comes only from SpaceX's official public images and videos, SpaceX render videos, and NASA images and videos for Moon content. Each asset keeps its license and attribution. NASA media is generally public domain. SpaceX Flickr images are CC BY-NC. This project is for personal, non-commercial use, and nothing is redistributed publicly.

## Credits
* Ship model: "SpaceX Starship Block 3" by Clarence365 (Sketchfab), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), modified (ship part separated from the full stack, transforms baked, recentred). Source: https://sketchfab.com/3d-models/spacex-starship-block-3-6f6c6f88a3eb4b4d822fdca66733fbb2
* Booster model: "SpaceX Starship Superheavy V3" by Ijsz23 (Sketchfab), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), modified (transforms baked, recentred, imported with Nanite). Source: https://sketchfab.com/3d-models/spacex-starship-superheavy-v3-12c91924d743465aac22f29ad8ba2e45
* Terrain & mapping (Starbase and Earth launch sites): elevation from U.S. Geological Survey 3D Elevation Program (3DEP, public domain); aerial imagery from USGS The National Map / USDA Farm Service Agency NAIP (public domain); shoreline from NOAA National Geodetic Survey CUSP (public domain); roads, building footprints, pads, and towers © OpenStreetMap contributors, licensed under [ODbL 1.0](https://www.openstreetmap.org/copyright).
* Starlink V3 satellite model: from [wjacobs20301/Starship-Simulator](https://github.com/wjacobs20301/Starship-Simulator) by William Jacobs, the project's own model built by `art/blender/starlink_v3.py`, [MIT](https://github.com/wjacobs20301/Starship-Simulator/blob/10bff7dccde445422650967d142f5a93706a6ce5/LICENSE) (pinned to commit `10bff7d`; downloaded by `tools/media/fetch_media.py`, never committed). The Starlink deployment interval (68 s) follows the same project.
* Observatory payloads: James Webb, Nancy Grace Roman and Hubble Space Telescope models from [NASA 3D Resources](https://github.com/nasa/NASA-3D-Resources), "free and without copyright" under [NASA's media guidelines](https://www.nasa.gov/nasa-brand-center/images-and-media/) (pinned to commit `11ebb4e`; downloaded, never committed). They stand in for a conceptual observatory; no NASA telescope is contracted to fly on Starship.
* Starbase, Louisiana: real announced site (Vermilion Parish, Louisiana, per [Wikipedia](https://en.wikipedia.org/wiki/SpaceX_Starbase,_Louisiana) and [Space.com](https://www.space.com/space-exploration/private-spaceflight/spacex-announces-enormous-usd100-billion-starbase-louisiana-starship-launch-site)); nothing is built, so its pad layout and Gigabay are schematic game assumptions and the game labels the site **PLANNED**.
* These are fan-made models. This project is not affiliated with or endorsed by SpaceX.
* Illinois site: labeled **Fictional — inspired by SpaceX's Louisiana concept**. No official SpaceX render of an Illinois pad exists; the stylised 10-pad layout is inspired by SpaceX's published Starbase, Louisiana 10-pad concept renders, which are used only as local reference and are never shipped. This does not imply any SpaceX endorsement. The terrain under it is real central Illinois farmland (Piatt/Champaign County, ~40.05°N, -88.45°W) from USGS 3DEP and NAIP.

## Status
Work in progress.
* **Unreal Engine 5.9 (C++)** — the current direction, in [`unreal/`](unreal/README.md): Windows setup, build steps, terrain and media pipelines, controls and licensing.
* Three.js web version — PR #2 (`arena/final`), kept for reference.
