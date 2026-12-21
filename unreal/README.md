# Starship Landing — Unreal Engine 5.9

A C++ Unreal Engine 5.9 project that flies the Block 3 Starship (ship) and Super Heavy (booster) through
terminal descent and landing or tower catch, on real terrain built from free government data.

**Status: written and unit-tested on Linux, but never opened in the Unreal Editor.** The box that built it
cannot run UE. The physics core compiles and passes tests on Linux (GCC) and, through CI, on Windows (MSVC
/W4 /WX). The Unreal gameplay classes (pawn, game mode, HUD, input) have **not** been compiled against the
engine yet. See "What is verified" at the end before you rely on it.

## Locations

| Site (Sites.json id) | What it is | Terrain tile | In-game label |
|---|---|---|---|
| Starbase, Boca Chica TX (`starbase`) | SpaceX Pads A (OLP-1, decommissioned Oct 2025 for a Block 3 upgrade) and B (OLP-2, active). Pad B is the only tower a source says can catch the ship | 4033 px at 1 m (4 km) | sourced |
| KSC LC-39A, FL (`lc39a`) | SpaceX Starship pad; tower ready for pre-flight testing (Nov 16, 2026, per Sites.json source) | 2017 px at 1 m | sourced |
| KSC LC-39B, FL (`lc39b`) | **NASA's SLS pad** (operator NASA; last launch Artemis II, Apr 1 2026, per [Wikipedia](https://en.wikipedia.org/wiki/Kennedy_Space_Center_Launch_Complex_39B)). No public source found says SpaceX uses or plans 39B for Starship | 2017 px at 1 m, centred on 28.62722 N, 80.62083 W (Wikipedia infobox) | **HYPOTHETICAL** (banner in menu and HUD; pad landing only, no tower) |
| Cape Canaveral SLC-37, FL (`slc37`) | Future SpaceX Starship pads 37A/37B (under construction / renovation) | 2017 px at 1 m | sourced |
| Starbase, Louisiana (`louisiana`) | **Planned** SpaceX site in Vermilion Parish, announced Aug 25, 2026 (construction from 2027, first launch targeted 2029). Ten pads `C1A/C1B`..`C5A/C5B` in five two-tower complexes, a propellant farm per pad, and a Gigabay; layout and Gigabay are schematic game assumptions (nothing is built). Booster catches only | `louisiana` 4033 px at 1 m (not built yet: run `build_terrain.py --tiles louisiana`; flat fallback until then) | **PLANNED** (banner in menu and HUD) |
| Illinois (`illinois`) | Fictional 10-pad array (five pairs `P1A/P1B`..`P5A/P5B`, each pair with its own tank farm and Starbase Tower 2 / Pad 2 kit towers) on real central Illinois farmland, Piatt/Champaign County (~40.05°N, -88.45°W) | `illinois` 4033 px at 1 m, EPSG:32616 (flat fallback until the tile is built) | **Fictional — inspired by SpaceX's Louisiana concept** |
| Moon | LOLA south-pole Site 01 (connecting ridge) | 2017 px at 5 m (10 km) | — |
| Mars | Jezero crater | 4033 px at 1 m | — |

The "three locations" Ram named are read as the three real Earth launch and catch sites in the web game:
Starbase, LC-39A and SLC-37. LC-39B was added on Ram's request (Dec 15, 12:43 PM PT). Starbase, Louisiana was
added on Ram's request (Dec 19) as its own **planned** site beside the fictional Illinois array, which stays.

More in `Sites.json` (checked Dec 19, 2026):
* `opsStatus` on every pad: `active` (Starbase Pad B), `upgrade` (Pad A), `ready` (LC-39A: Booster 24 rolled out
  for checkouts on Dec 17, 2026; Flight 16 is planned as the first Florida launch), `future` (SLC-37A/B, under
  construction, flagged `futurePad` and shown as FUTURE PAD), `planned` (Louisiana), `hypothetical`, `fictional`.
  Add a future pad by adding an object to a site's `pads`.
* `gigabays`: the Florida Gigabay (Roberts Road, KSC; 116 m / 380 ft per FAA documentation, 24 work cells) is
  listed with LC-39A but not placed, because it is outside the pad's 4 km tile and its coordinates were not
  checked. The Louisiana Gigabay is placed (schematic, sized like Florida's). Starbase, Texas keeps its Gigabay
  inside the production site.

## Missions

`Content/Data/Missions.json` lists ten missions; `Source/StarshipLanding/{Public,Private}/FlightCore/MissionCore.*`
(plain C++17, no Unreal headers) plans and plays them. Pick one on the menu's **Mission** row.

| Mission (`id`) | Status | Ship | What happens | You fly |
|---|---|---|---|---|
| Starlink V3 (`starlink_v3`) | flown (Flights 13 and 14) | PEZ dispenser | 26 Starlink V3 (~44 t) to 275 km, one every 68 s | ship return (catch at Pad B) or booster catch |
| Rideshare (`rideshare`) | planned | cargo door | 12 customer payloads to 550 km | ship return or booster catch |
| Starlab (`station_starlab`) | planned (2029) | cargo door | single-launch station (Voyager with Airbus) to 400 km | ship return or booster catch |
| Vast Haven-2 (`station_vast_haven2`) | planned (2030) | cargo door | core module to 425 km | ship return or booster catch |
| NASA observatory (`observatory_l2`) | conceptual | cargo door | refuelled, then a 3.2 km/s Sun-Earth L2 injection; ship not recovered | booster catch |
| Tanker (`tanker_to_depot`) | planned (Q1 2027 demo) | tanker | docks with the depot and transfers its spare propellant | ship return or booster catch |
| HLS refuel (`hls_refuel`) | planned (2027) | HLS | 12 tankers fill the depot, the depot fills HLS | booster catch |
| Crewed Moon (`moon_crew`) | planned (Artemis IV, 2028) | HLS | refuel, TLI, NRHO, descent, landing, ascent to NRHO | the lunar landing |
| Cargo Moon (`moon_cargo`) | planned | HLS cargo | refuel, 50 t one way to the surface | the lunar landing |
| Crewed Mars (`mars_crew`) | conceptual | Mars crew | 5 tankers top up the ship, TMI, 259-day Hohmann cruise, entry, landing | the Mars landing at Jezero |

The planner works out each burn with vis-viva, Hohmann and patched-conic transfers (NASA fact-sheet GM and
radii) and the rocket equation, and runs the tanker campaign as a simulation (one tanker every 6 days, 1%
transfer loss, 0.1% boil-off per day: game assumptions). The crewed Moon mission comes out at 12 tankers, inside
the 6 to 22 that Wikipedia's launch list carries for the uncrewed lunar demo. With the ascent model (hot staging at
1.5 km/s, 600 m/s losses, 365 s blended Isp), a reusable ship lifts about 125 t to 275 km, in line with SpaceX's
"100+ t". Every number that isn't published is marked `game assumption` in `MissionCore.cpp` and listed under
`assumptions` in `Missions.json`.

In game, the mission timeline plays first (about 3 s per phase, **Enter** skips it), with the mission clock,
delta-v, propellant per burn and the tanker ledger on screen. Then the flyable end starts. Missions whose ship ends
on the Moon or Mars load `L_Moon` or `L_Mars`; ships that stay in Earth orbit (depot, HLS, observatory) and the
**booster** vehicle choice fly the booster catch at the chosen pad. URL option: `?Mission=moon_crew`.

## Cinematic look

What the code sets (all cheap, all on by default):
* **Shot presets** for the tracking camera (`C`): ground telephoto 360 m out for pad landings; tower level (60 m up)
  for catches so the chopsticks share the frame; a low surface camera (2 m up, at most 200 mm) on the Moon and Mars.
  Super 35 filmback cropped to 16:9 (24.89 x 14.00 mm, matching 16:9 renders), f/4 (f/5.6 on the surface), and an
  eased zoom that lags the subject like an operator's.
* **Atmosphere:** volumetric fog everywhere with air; a denser humid haze at the Gulf-coast sites (Starbase and
  Louisiana); Moon without sky atmosphere.
* **Post-process:** histogram auto-exposure, bloom, vignette as before, plus light lens flare (0.35), film grain
  (0.08), slight chromatic aberration (0.15), and per-body colour (desaturated Moon, warm Mars).
* **Render preset (`G` or `F3`):** *Performance* = High scalability, motion blur quality 3, depth of field quality 2,
  volumetric fog grid 16 px (the default, for a playable frame rate on the Mac mini). *Cinematic* = Epic scalability,
  motion blur and depth of field quality 4, volumetric fog grid 8 px. Expect roughly half the frame rate in
  Cinematic: use it for Movie Render Queue captures or on a strong GPU. These costs are estimates; they have not been
  measured on the Mac mini yet.

**Site look (`?Look=dusk`, the default on Earth):** `ASpaceportLookActor` dresses every launch site like Ram's
reference for Starbase, Louisiana (an artist's video, Dec 19, 2026): dusk sun and warm fog, a full stack at every pad
but yours, amber tower lights with a blinking red beacon, a flood on each pad, venting vapour, wet aprons, a 40 m avenue
along the pads with blue edge lights and an amber centre line, service trucks, a stack riding a lit transporter, and
lit Gigabays. Values are in `Content/Data/SiteLook.json` (game assumptions); `?Look=day` turns it off. Its materials
come from `tools/unreal/build_look_materials.py` (the render setup runs it). About 3 movable lights per tower: not
yet measured on the Mac mini. Previz stills: `python3 tools/verify/render_site_look_preview.py`.

**Photoreal layer of the site look:** physically based wet concrete, asphalt, stainless and weathered steel
(`tools/unreal/build_look_materials.py`), CC0 Poly Haven textures fetched on your Mac (`tools/media/fetch_look_textures.py`,
run once by `tools/mac/render_scenarios.sh`; never committed), volumetric fog with light shafts, local fog volumes
for venting vapour, the imported vehicle models on the display stacks when present, and a `film` render preset
(64 renders a frame). Details and what still needs checking on the Mac: [Site Look](../docs/wiki/Site-Look.md).

Not done in code, because it needs the Unreal Editor: new materials, a Niagara plume asset, imported payload
meshes (Starlink V3, observatories) and level dressing for Louisiana. The payload models are in the media manifest
(`fetch_media.py --only model`) ready for import.

## Windows setup (step by step)

Hardware, from Epic's UE 5.9 [hardware and software specifications](https://dev.epicgames.com/documentation/en-us/unreal-engine/hardware-and-software-specifications-for-unreal-engine):
Windows 11 (Windows 10 22H2 minimum), quad-core 2.5 GHz+, **32 GB RAM**, **DirectX 12 GPU with 8 GB+ VRAM**.
Lumen and Nanite want a recent GPU (for example NVIDIA RTX 20-series or AMD RX 6000 or newer). Budget about
150 GB of disk for the engine, Visual Studio and the terrain cache.

1. **Epic Games Launcher**: install from https://www.epicgames.com/store/download, sign in, open
   *Unreal Engine → Library*, click **+** next to *Engine Versions* and install **5.9**.
2. **Visual Studio**: Epic's 5.9 page says *"Use Visual Studio 2026 for general development"* (2022 is listed
   only for Nintendo and older AGDE). Install **Visual Studio 2026 Community** with the workloads
   **Game development with C++** (tick *Unreal Engine installer* and *Unreal Engine Test Adapter*) and
   **Desktop development with C++**, plus the latest **Windows 11 SDK** and **.NET 8 SDK**. If you already have
   VS 2022 with the same workloads, try it first; switch if UnrealBuildTool rejects it.
3. **Git and Python**: install Git for Windows and Python 3.11+ (tick *Add to PATH*).
4. **Clone**: `git clone https://github.com/ram290476/starship-game && cd starship-game && git checkout unreal/initial`
5. **Generate project files**: right-click `unreal/StarshipLanding/StarshipLanding.uproject` → *Generate Visual Studio
   project files*. (If 5.9 is not offered, use *Switch Unreal Engine version…* and pick 5.9.)
6. **Build**: open `StarshipLanding.sln`, set configuration **Development Editor | Win64**, *Build → Build Solution*.
   Or double-click the `.uproject` and answer **Yes** when asked to rebuild modules.
7. **Play right away**: the editor opens on an empty map. Press **Play**. The game mode adds sun, sky, fog and a
   flat ground plane when a map has none, so the setup menu and every scenario run with zero assets.
   Up/Down pick a row, Left/Right change it, Enter flies, Tab shows credits.
8. **Real terrain** (optional, about 1 hour the first time): see "Terrain" below, then build one level per site.
9. **Real models and plume** (optional): see "3D models" and "Niagara plume".

If the build fails, send the first error from the *Output* window. The likeliest spots are noted under
"What is verified".

## macOS setup (Mac mini, Apple Silicon, big files on an external drive)

Epic's [UE 5.9 macOS requirements](https://dev.epicgames.com/documentation/en-us/unreal-engine/macos-development-requirements-for-unreal-engine)
(checked Dec 15, 2026): **macOS Sonoma 14.5 or later**; **Xcode 26.0 minimum, 26.1.1 recommended, and Xcode 26.4
is not compatible**; Apple Silicon is native (the Launcher ships universal editor binaries); memory 16 GB minimum,
32 GB recommended. Lumen software ray tracing needs M1+, Nanite and virtual shadow maps need M2+ (beta on Mac).
An M4 Pro with 24 GB meets these. macOS 27 is newer than anything Epic lists, so Xcode 26.1.1 on macOS 27 is
untested. If it won't launch, try the newest 26.x **below 26.4**.

Layout on the external drive (`/Volumes/backuphome`):

| Path | What |
|---|---|
| `starship/starship-game` | this repo |
| `starship/venv` | Python for the terrain and media scripts |
| `starship/terrain-cache` | downloaded DEMs and imagery (about 2 GB) |
| `starship/starship-game/unreal/TerrainData` | landscape heightmaps and textures |
| `starship/UE-Cache/{Zen/Data,DDC,XcodeDerivedData}` | Unreal derived-data cache (Zen), local DDC, Xcode build products |
| `Applications/Xcode.app` | Xcode, expanded from the .xip |
| `EpicGames/UE_5.9` | the engine |

1. **One-time setup** (no sign-in, safe to re-run): `zsh tools/mac/setup_backuphome.sh`. It clones the repo,
   makes the venv, builds all terrain tiles, runs the physics tests with Apple clang, and keeps caches off the
   internal disk. It writes `[Zen.AutoLaunch] DataPath` to `~/Library/Preferences/Unreal Engine/Engine/Config/UserEngine.ini`
   and to the project's git-ignored `Config/UserEngine.ini`, sets `UE-LocalDataCachePath` with a LaunchAgent
   (`~/Library/LaunchAgents/com.ram.ue-cache-env.plist`), and points Xcode DerivedData at the drive.
2. **Xcode from a .xip** (needs your Apple ID):
   * Sign in at https://developer.apple.com/download/all/ and search for **Xcode 26.1.1**. Download the `.xip`
     and save it to `/Volumes/backuphome/Downloads` (Safari → Settings → General → File download location).
   * In Terminal:
     ```
     cd /Volumes/backuphome/Applications
     xip --expand /Volumes/backuphome/Downloads/Xcode_26.1.1.xip      # takes 10-20 min
     sudo xcode-select -s /Volumes/backuphome/Applications/Xcode.app/Contents/Developer
     sudo xcodebuild -license accept
     sudo xcodebuild -runFirstLaunch
     xcodebuild -downloadComponent MetalToolchain                    # Xcode 26 ships the Metal compiler separately
     xcodebuild -version
     ```
   * Keep the drive plugged in. If it's unplugged, `xcode-select` points at a missing folder; `sudo xcode-select -r`
     resets it to the Command Line Tools.
3. **Epic Games Launcher** (already in `/Applications`; otherwise `brew install --cask epic-games`): open it and sign
   in. Go to **Unreal Engine → Library**, click **+** next to *Engine Versions* and pick **5.9**. Click **Install**,
   then **Browse…** and choose `/Volumes/backuphome/EpicGames`. Under **Options**, untick the iOS, Android and
   Linux target platforms (Mac only saves tens of GB). Click Install.
4. **Build**: `zsh tools/mac/build_mac.sh`. It checks Xcode, generates `StarshipLanding (Mac).xcworkspace` and
   builds the `StarshipLandingEditor` target. Then double-click `StarshipLanding.uproject`, or run the `open`
   command the script prints. To use Xcode instead, open the workspace and build the *StarshipLandingEditor*
   scheme with *My Mac* as the destination.
5. Press **Play**, then follow "Terrain" below to build the site levels.

## Controls

| Key | Action |
|---|---|
| Space / P | autopilot on/off (taking over keeps the autopilot's current engines and throttle) |
| W / S | throttle up/down (slews, full range in 2 s) |
| Up / Down | pitch (gimbal + RCS) |
| Left / Right | yaw (gimbal + RCS) |
| Q / E | roll (RCS) |
| Z / X | fewer/more engines (1 up to 3 for the ship, 13 for the booster) |
| C | chase camera / cinematic ground camera |
| G / F3 | render preset: Performance (High) or Cinematic (Epic) |
| Enter | in a mission: skip the timeline to the part you fly |
| R | restart the same scenario |
| M | back to the setup menu |
| Tab | credits and licences |

You can also launch straight into a scenario with URL options, for example from the editor console
(`` ` `` key): `open /Engine/Maps/Entry?Site=starbase?Pad=B?Vehicle=ship?Dest=earth`.
Values: `Site` = any id in Sites.json, `Pad` = a pad id, `Vehicle` = ship | booster, `Dest` = earth | moon | mars,
`Mission` = descent | full | any id in Missions.json (a mission sets its own destination).

## Physics (ported from the web build, PR #2)

`Source/StarshipLanding/{Public,Private}/FlightCore/` is plain C++17 with no Unreal headers, so the same code runs in
the game and in CI. Fixed 120 Hz step, semi-implicit Euler, quaternion attitude, exponential atmosphere,
mass flow from Isp, gimbal and RCS torques, suicide-burn autopilot, landing and catch scoring.

Block 3 figures: ship 52 m, 1,600 t propellant, 6 Raptors; booster 72 m, 3,650 t propellant, 33 Raptor 3 at
250 tf sea level and 275 tf vacuum; Isp 330 s SL, 350 s vac, 380 s for Raptor Vacuum; g 9.82 / 1.62 / 3.73 m/s²;
atmosphere Earth 8.5 km at 1.217 kg/m³, Mars 11.0 km at about 0.016 kg/m³. Each constant carries its source
URL in `FlightCore.cpp`; dry masses, landing tolerances and catch geometry are marked *game assumption*.
Catch rules: Super Heavy can be caught at any tower; the ship only at Starbase Pad B (OLP-2). No catches off
Earth or at pads without a tower (Illinois, LC-39B).

## Terrain

`tools/terrain/build_terrain.py` downloads free elevation and imagery and writes Unreal Landscape inputs to
`unreal/TerrainData/<id>/` (git-ignored): `heightmap.png` (16-bit), `heightmap.r16`, `color.jpg`, `preview.jpg` and
`landscape.json` with the exact import numbers. The small `landscape.json` files are also committed in
`Content/Data/Terrain/` (they feed the Credits screen) and previews are in `unreal/docs/terrain-previews/`.

```
python -m venv .venv && .venvScriptsactivate
pip install -r tools/terrain/requirements.txt
python tools/terrain/build_terrain.py --tiles all            # or --tiles starbase,lc39b
```

Outputs built on the box on Dec 15, 2026 (all reference points at their pad centre; no nodata left):

| Tile | Size | m/px | Elevation (m) | XY scale (cm) | Z scale (%) | Location Z (cm) |
|---|---|---|---|---|---|---|
| starbase | 4033 | 1 | -1.01 .. 9.22 | 100 | 1.998218 | 125.66 |
| lc39a | 2017 | 1 | -0.91 .. 14.25 | 100 | 2.960784 | 346.32 |
| lc39b | 2017 | 1 | -0.91 .. 15.81 | 100 | 3.26693 | 443.18 |
| slc37 | 2017 | 1 | -1.01 .. 10.11 | 100 | 2.170379 | 23.22 |
| moon_site01 | 2017 | 5 | 464.7 .. 1959.5 | 500 | 291.94659 | -73265.41 |
| mars_jezero | 4033 | 1 | -2579.4 .. -2410.4 | 100 | 33.000803 | -1931.36 |

**Build a site level** (repeat per site; level names come from `Sites.json`, e.g. `L_Starbase`, `L_LC39B`, `L_Moon`):
1. *File → New Level → Empty Open World* (or *Basic*), save as `/Game/Maps/L_Starbase`.
2. *Landscape mode → Manage → Import from File*, pick `TerrainData/starbase/heightmap.png`. Unreal fills in the
   matching resolution. Set **Location** to X 0, Y 0, Z = *Location Z*; **Scale** X/Y = *XY scale*, Z = *Z scale*,
   from the table or `landscape.json`. Import. The pad centre is now at world (0, 0, 0), which is where the
   game puts the pad.
3. Import `color.jpg` as a texture and make a landscape material that maps it with
   `LandscapeCoords` (mapping scale = landscape size), or project it in world XY over the footprint.
4. Delete nothing else; the game mode skips its fallback sky and ground once the level has a light and a landscape.
   Moon has no atmosphere: leave Sky Atmosphere out of `L_Moon`.
5. The menu now opens your level instead of the flat fallback. Missing levels still fall back to flat ground.

Sources and licences:
* Earth elevation: [USGS 3DEP](https://www.usgs.gov/3d-elevation-program) dynamic ImageServer (best available: 1 m lidar where flown, else 1/3 arc-second). Public domain; credit USGS.
* Earth imagery: [USGS NAIP Plus](https://imagery.nationalmap.gov/arcgis/rest/services/USGSNAIPPlus/ImageServer) (USDA FSA NAIP plus high-resolution orthoimagery). Public domain.
* Moon: [NASA GSFC PGDA high-resolution LOLA 5 m DEM, Site 01](https://pgda.gsfc.nasa.gov/products/78). NASA data, no copyright.
* Mars: [USGS Mars 2020 TRN HiRISE DTM mosaic, Jezero](https://doi.org/10.5066/P9REJ9JN) (CC0); colour from the USGS Viking colourised global mosaic (public domain), which is far coarser than the DTM, tinted by a hillshade. MOLA 463 m is the fallback (`--mars-source mola`).

Other free options (not used here):
* **Cesium for Unreal + Cesium World Terrain**: the free Cesium ion **Community** plan is "for individual projects and evaluation, personal and non-commercial use", 15 GB/month streaming ([pricing](https://cesium.com/platform/cesium-ion/pricing/), checked Dec 15, 2026). Monetised use needs the Commercial plan ($149/month individual). The plugin is listed in the `.uproject` but disabled; enable it in *Edit → Plugins* after installing it from Fab. Its imagery layers (Bing) have their own terms.
* NOAA coastal lidar (Digital Coast), OpenTopography, Copernicus GLO-30 (30 m) and Sentinel-2 (10 m, free with attribution).
* **Not used**: Google Photorealistic 3D Tiles.

## Media (photos, videos, models)

`tools/media/fetch_media.py` reads `tools/media/media_sources.json` (64 items: 28 SpaceX Flickr photos, NASA and
USGS images and textures, 15 video links, 3 Sketchfab models), re-checks each licence at the source, downloads
what is allowed into `unreal/ExternalMedia/` (git-ignored) and writes
`Content/Data/MediaManifest.json`, which the Credits screen reads.

```
pip install requests
python tools/media/fetch_media.py                     # all images, textures; models need a token
set SKETCHFAB_API_TOKEN=...  &&  python tools/media/fetch_media.py --only model
```

Rules it enforces: only open licences (public domain, US Government, CC0, CC BY, CC BY-SA, CC BY-NC, CC BY-NC-SA,
NASA media guidelines); no-derivatives and all-rights-reserved are rejected; **videos are link-only and are
never downloaded** (SpaceX and NASA YouTube videos alike). To add other internet media, add an item with an
explicit licence (Wikimedia Commons items can use `"fetch": "download", "verify": "commons", "commons_title": "File:..."`).

### 3D models

No NASA 3D Resources model of Starship was found. These Sketchfab models are **CC BY 4.0** (licence and UIDs
checked through the Sketchfab API on Dec 15, 2026). They are fan-made, not SpaceX assets.
* Ship: "SpaceX Starship Block 3" by clarence365 (913k faces) — https://sketchfab.com/3d-models/6f6c6f88a3eb4b4d822fdca66733fbb2
* Booster (game-friendly): "Super Heavy rocket stage for Starship" by Sharpraptor (44k faces) — https://sketchfab.com/3d-models/ee8644e6f8c94931b09d03b498be6fc6
* Booster (render-only, Nanite): "SpaceX Starship Superheavy V3" by Ijsz23 (3.8M faces) — https://sketchfab.com/3d-models/12c91924d743465aac22f29ad8ba2e45

The game now uses two of these models:
* Ship `/Game/Vehicles/SM_Starship`: "SpaceX Starship Block 3" by Clarence365, modified. The Sketchfab download is the
  full Block 3 stack, so only the ship part (body, flaps, cargo door and its Raptors) is kept.
* Booster `/Game/Vehicles/SM_SuperHeavy`: "SpaceX Starship Superheavy V3" by Ijsz23, modified (recentred, base at the
  pivot). It has about 3.8M triangles and is imported with Nanite, which built and rendered on the Mac mini.

Rebuild them (downloads stay in `unreal/ExternalMedia/`, generated `.uasset` files stay in the git-ignored
`Content/Vehicles/`; neither is committed):

    pip install requests numpy
    export SKETCHFAB_API_TOKEN=...            # your own token; read from the environment, never stored
    python tools/media/fetch_media.py --only model
    UnrealEditor-Cmd unreal/StarshipLanding/StarshipLanding.uproject -ExecutePythonScript=$PWD/tools/unreal/import_vehicles.py -unattended -nosplash -AllowCommandletRendering

`fetch_media.py --only model` calls `GET https://api.sketchfab.com/v3/models/{uid}/download` with the header
`Authorization: Token $SKETCHFAB_API_TOKEN` and downloads the glTF zip straight away, because that URL expires after
300 s. `prepare_sketchfab.py` then bakes each part into one GLB: world transforms applied, centred horizontally,
base at Y=0 (Unreal turns glTF Y-up into +Z up), textures embedded.

The pawn loads `/Game/Vehicles/SM_Starship` and `/Game/Vehicles/SM_SuperHeavy` if they exist, scales each mesh by its
bounding-box height to the sourced height (52 m / 72 m) and puts the base at the pivot. Without them it draws a
parametric placeholder (cylinder plus nose cone).

Fallback: the free npm package `@johnmorrisdotca/uchusen-rockets` (0.42.0) ships painted Block 3 meshes
`dist/assets/models/starship-v3-ship.glb` and `dist/assets/models/starship-v3-booster.glb`. Its `NOTICE.md` credits both
to "SpaceX Starship Block 3" by Clarence365, CC BY 4.0, reduced, logos and serial number removed, rescaled and
separated into booster and ship. They import with Unreal's glTF importer, but they are not used here.

### Niagara plume

Create `/Game/FX/NS_RaptorPlume` (start from the *Fountain* or *Simple Sprite Burst* template) with three float
**User** parameters the pawn sets every frame: `Throttle` (0–1), `Engines` (count lit) and
`AmbientDensity` (air density / Earth sea level: 1 at the pad on Earth, about 0.013 on Mars, 0 on the Moon).
Drive spawn rate and velocity from `Throttle × Engines`, and cone angle / sprite size up as `AmbientDensity` falls,
so the plume balloons in vacuum like a real one. Emit along local −Z. Until it exists, a grey cone stands in.

## Recording video (Sequencer and Movie Render Queue)

1. Fly the scenario once with the cinematic camera (C): it sits 450 m from the pad, follows the vehicle and
   zooms to keep it about a third of the frame high, with tracking focus.
2. To record, open *Window → Cinematics → Take Recorder*, add the player pawn and the `StarshipCinematicCamera`
   actor as sources, hit Record, then fly. This bakes the flight into a Level Sequence.
3. Open the sequence, add your own Cine Camera tracks if wanted (Sequencer *Camera Cuts*), and render with
   *Window → Cinematics → Movie Render Queue*: Deferred Rendering, anti-aliasing with 8–16 temporal samples,
   EXR or ProRes output, a console variable `r.MotionBlurQuality 4`.
4. Plugins needed (already enabled): Movie Render Pipeline, Niagara.

## Rendering the scenarios

Seven scenarios are set up as Movie Render Queue shots in `Content/Data/RenderScenarios.json`: Super Heavy
liftoff and the booster catch at Starbase Pad B, a liftoff down the row of pads at Starbase, Louisiana, the ship's
belly flop and catch at Pad B, a tanker flight's booster catch at LC-39A, and the crewed Moon and Mars landings
(22 shots, about 4 minutes; the Starbase liftoff and catches use the golden-hour look from Ram's references, Louisiana and
LC-39A the dusk site look; launch and catch shots follow Ram's two reference videos, see
[Render Scenarios](../docs/wiki/Render-Scenarios.md)). One command renders them all:

```
brew install ffmpeg                                     # once
zsh tools/mac/render_scenarios.sh                       # preview, 1280x720
zsh tools/mac/render_scenarios.sh final                 # 1920x1080, H.264 + ProRes 422 HQ
zsh tools/mac/render_scenarios.sh preview moon_crew_landing,mars_crew_landing
```

It creates the render sequences and configs in the editor (`tools/unreal/setup_render_scenarios.py`), runs one
command-line Movie Render Queue job per shot, and encodes the films to
`/Volumes/backuphome/starship/refs/video/renders/<preset>/`. Each job opens the level with the game's own options,
for example `/Game/Maps/L_Starbase?Site=starbase?Pad=B?Vehicle=booster?Mission=full?StartAt=398?Shot=tower?CamOffset=-240,265,60?Sync=seq`:

* `?SkipTimeline=1` starts a catalogue mission at its flyable end; `?StartAt=<s>` steps the flight ahead first.
* `?Shot=ground|tower|surface`, `?CamOffset=<east>,<south>,<up>` (metres from the pad), `?Fill=<0..1>` set the camera.
* `?Quality=cine` starts in the Cinematic preset; `?Hud=0` hides the HUD.
* `?Sync=seq` makes the flight follow the clock of the `LS_Render_*` sequence that Movie Render Queue plays, so
  loading, warm-up frames and temporal samples never shift it. The same options also go on the command line as
  `-StarshipOptions="?..."`, in case Movie Render Queue reloads the map.

`python3 tools/unreal/render_scenarios.py plan` prints every command. Previz films of the same shots, flown with live
FlightCore and no Unreal, come from `tools/verify/render_scenario_previews.py`; contact sheets are in
`docs/render-previews/`. The wiki's *Render Scenarios* page has the details.

## Licensing — read before publishing anything

* **SpaceX Flickr photos are CC BY-NC 2.0**: credit "SpaceX", and **no commercial use**. Any video that shows
  one (as a texture, loading screen or B-roll) **cannot be monetised** (no YouTube ads, sponsorships or sales).
  They are flagged **[NC]** on the Credits screen and `"noncommercial": true` in the manifest.
* SpaceX and NASA **YouTube videos are links only**. They are never downloaded or rehosted here.
* NASA media is generally not copyrighted, but NASA's name, logos and the "meatball" may not suggest endorsement,
  and some NASA pages carry third-party material (SpaceX concept art on NASA pages is credited as such).
* The Sketchfab models are CC BY 4.0 (commercial use allowed with credit), but SpaceX names and vehicle likeness
  may carry trademark rights separate from the model licence.
* Government terrain (USGS 3DEP, NAIP, NASA LOLA, USGS HiRISE CC0) can be used commercially; credit is on the
  Credits screen.
* Cesium ion Community is personal and non-commercial only.

## Tests

```
cmake -S unreal/tests/flightcore -B build && cmake --build build --config Release && ctest --test-dir build -C Release
python -m unittest discover -s tools/tests -v
```
`ctest` runs two programs: `flightcore_tests` (below) and `missioncore_tests` (129 checks: orbital mechanics against
known values such as a ~3.1 km/s TLI and a ~259-day Earth-Mars Hohmann transfer, payload to orbit, tanker campaigns
within the published 6 to 22 range, propellant transfer mass balance, every catalogue mission feasible with one
flyable end, the mission timeline, and the hand-over scenarios flown to a landing or catch on autopilot, including a
Louisiana pad).
The C++ harness checks constants, free fall, drag, mass flow, throttle floor, gimbal, scoring, catch rules, manual
throttle, and runs the autopilot for every pad × vehicle × destination (7 pads × 2 × 3 = 42 runs, LC-39B
included). The Python tests check Sites.json (only Starbase Pad B catches ships, Illinois fictional, LC-39B
hypothetical with no tower), that the C++ test table matches Sites.json, terrain sizes and encoding, media
licence rules (videos link-only, SpaceX flagged non-commercial) and that the committed manifest is in sync.
CI (`.github/workflows/unreal-ci.yml`) runs both, on Linux, Windows and macOS (Apple clang), plus a 50 MB / no-media guard.

## What is verified

Verified on the box: FlightCore builds with -Wall -Wextra -Wshadow -Wconversion -Werror; 75 checks pass,
42/42 autopilot runs land or catch. Python tests pass. All six terrain tiles downloaded and built, sizes and
elevation ranges checked, hillshades inspected (LC-39B shows the pad and flame trench at the centre).
Sketchfab licences and UIDs checked via API.

**Dec 19 additions (missions, Louisiana, Gigabays, cinematic look):** MissionCore builds with GCC and clang
(-Wall -Wextra -Wshadow -Wconversion -Wshorten-64-to-32 -Wimplicit-float-conversion -Werror); 129 mission checks
and the 42-run FlightCore matrix pass; 75 Python tests pass. The Unreal-side changes (menu, HUD mission panel, pawn
timeline, Gigabay prop, camera presets, render preset) were written against the UE 5.9 API but not compiled here.
They also fix two names in `SpawnSiteProps` that could not compile (`P` and `ProductionSite`).

**Not verified (no Unreal Editor here):** the Unreal module has never been compiled. Code was written against
the UE 5.x APIs as documented; the spots most likely to need a small fix on 5.9 are Enhanced Input built in code
(`UInputMappingContext::MapKey`, `UEnhancedPlayerInput::GetActionValue`), the Niagara `SetVariableFloat` names, and
the runtime sky/fog spawning. No level, landscape, material, Niagara system or imported mesh exists yet; those
are editor steps above. Visual quality, plume look, camera framing and frame rate are untested.
