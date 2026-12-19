# Local Setup (Mac mini + external drive)

Everything large for this project lives on the external drive `/Volumes/backuphome`, so the Mac's internal disk stays free.
This page was checked on the Mac mini on Dec 19, 2026 against `main` `476542d`.

## Installed versions (verified)

| Component | Version | Location |
|---|---|---|
| macOS | 27.3 | — |
| Unreal Engine | **5.9.0** (Release-5.9, changelist 61469031); `.uproject` `EngineAssociation` = `5.9` | `/Volumes/backuphome/EpicGames/UE_5.9` (about 45 GB) |
| Xcode | **26.1.1** (build 17B100) | `/Volumes/backuphome/Applications/Xcode.app` (about 3.9 GB) |
| Apple clang | **17.0.0** (clang-1700.4.4.1), arm64 | Xcode toolchain |
| macOS SDK | `MacOSX.sdk` (also `MacOSX26.sdk`, `MacOSX26.1.sdk`) | `…/Xcode.app/Contents/Developer/Platforms/MacOSX.platform/Developer/SDKs/` |
| Python (project venv) | **3.15.2**; numpy 2.5.5, pillow 13.0.0, tifffile 2026.12.12, imagecodecs 2026.11.11, pyproj 3.8.0, requests 2.34.2 | `/Volumes/backuphome/starship/venv/bin/python` |
| ffmpeg / ffprobe | **9.0.2** | `/opt/homebrew/bin/ffmpeg`, `/opt/homebrew/bin/ffprobe` |
| git | 2.50.1 (Apple Git-155), credential helper `osxkeychain` | — |

Epic recommends Xcode 26.1.1 for UE 5.9 on macOS and lists Xcode 26.4 as incompatible (see `unreal/README.md`).

## External drive layout

| Path | What |
|---|---|
| `/Volumes/backuphome/EpicGames/UE_5.9` | Unreal Engine 5.9 |
| `/Volumes/backuphome/Applications/Xcode.app` | Xcode 26.1.1, `clang++` and the `MacOSX.sdk` used to compile pure-C++17 FlightCore |
| `/Volumes/backuphome/starship/starship-game` | Repository clone (`unreal/StarshipLanding/StarshipLanding.uproject`) |
| `/Volumes/backuphome/starship/venv` | Python virtualenv for terrain, media, kit, verification and preview scripts |
| `/Volumes/backuphome/starship/UE-Cache/{Zen/Data,DDC,XcodeDerivedData}` | Unreal Zen cache, local DDC and Xcode DerivedData, kept off the internal disk |
| `/Volumes/backuphome/starship/build-flightcore/flightcore_tests` | Compiled FlightCore test binary from the setup script |
| `/Volumes/backuphome/starship/build-logs/` | Unreal build/import/capture logs |
| `/Volumes/backuphome/starship/refs/` | Local SpaceX/Commons reference photos and frames, silhouette masks, overlays, plume frames, preview videos (about 1.5 GB) |
| `/Volumes/backuphome/starship/terrain-cache/` | Downloaded USGS 3DEP / NAIP / OSM / NOAA data and Moon/Mars DEMs (about 2.2 GB) |
| `/Volumes/backuphome/starship/terrain-out/` | Built landscape tiles: `starbase`, `starbase_production`, `lc39a`, `lc39b`, `slc37`, `illinois` (about 270 MB) |
| `/Volumes/backuphome/starship/terrain-summary/` | Per-tile `landscape.json` summaries |
| `/Volumes/backuphome/starship/videos/` | Local UE capture videos and frames |
| `…/starship-game/unreal/ExternalMedia/` | Downloaded media, Sketchfab models (`sketchfab/`), generated kit GLBs (`kit/`), generated PBR textures (`PBRTextures/`) — git-ignored |
| `…/StarshipLanding/Content/Vehicles/` | Imported Sketchfab vehicle meshes (`SM_Starship`, `SM_SuperHeavy`) — git-ignored |

## One-time setup

```zsh
cd /Volumes/backuphome/starship/starship-game

# Clone/update repo, create venv, install requirements, build terrain tiles,
# point UE/Xcode caches at the external drive, build and run FlightCore tests
zsh tools/mac/setup_backuphome.sh          # ROOT defaults to /Volumes/backuphome; SKIP_TERRAIN=1 to skip terrain

# Generate the Xcode workspace and build the editor target
zsh tools/mac/build_mac.sh                 # UE_ROOT defaults to /Volumes/backuphome/EpicGames/UE_5.9
```

Xcode must be selected from the external drive:

```zsh
sudo xcode-select -s /Volumes/backuphome/Applications/Xcode.app/Contents/Developer
```

## Build and run FlightCore tests (C++17, warnings as errors)

`xcode-select` currently points Xcode at the external drive, but plain `clang++` on this Mac still looks for the
Command Line Tools SDK under `/Library/Developer/CommandLineTools`, which is not installed. Pass the Xcode SDK
explicitly (the verification scripts do this themselves with `-isysroot`):

```zsh
cd /Volumes/backuphome/starship/starship-game
mkdir -p /Volumes/backuphome/starship/build-flightcore
clang++ -std=c++17 -O2 -Wall -Wextra -Wshadow -Wshorten-64-to-32 -Wimplicit-float-conversion -Werror \
  -isysroot /Volumes/backuphome/Applications/Xcode.app/Contents/Developer/Platforms/MacOSX.platform/Developer/SDKs/MacOSX.sdk \
  -I unreal/StarshipLanding/Source/StarshipLanding/Public \
  unreal/tests/flightcore/test_flightcore.cpp \
  unreal/StarshipLanding/Source/StarshipLanding/Private/FlightCore/FlightCore.cpp \
  -o /Volumes/backuphome/starship/build-flightcore/flightcore_tests
/Volumes/backuphome/starship/build-flightcore/flightcore_tests
# -> autopilot runs: 42
# -> 187 checks, 0 failures
```

With CMake (as CI does on Linux, Windows and macOS):

```zsh
cmake -S unreal/tests/flightcore -B unreal/tests/flightcore/build -DCMAKE_BUILD_TYPE=Release
cmake --build unreal/tests/flightcore/build
ctest --test-dir unreal/tests/flightcore/build --output-on-failure
```

With [PR #63](https://github.com/ram290476/starship-game/pull/63), `ctest` also runs `missioncore_tests` (mission planner, 129 checks). To build it by hand with Apple clang, add
`unreal/StarshipLanding/Source/StarshipLanding/Private/FlightCore/MissionCore.cpp` and `unreal/tests/flightcore/test_missioncore.cpp`
to the `clang++` line above in place of `test_flightcore.cpp`.

## Python pipeline tests

```zsh
/Volumes/backuphome/starship/venv/bin/python -m unittest discover -s tools/tests -v
# -> Ran 63 tests ... OK   (75 with PR #63)
```

## Terrain

```zsh
PY=/Volumes/backuphome/starship/venv/bin/python
# Default output: unreal/TerrainData/<id>/ (git-ignored)
$PY tools/terrain/build_terrain.py --tiles all \
    --cache /Volumes/backuphome/starship/terrain-cache \
    --summary /Volumes/backuphome/starship/terrain-summary
# Built copies used by the verification scripts live in /Volumes/backuphome/starship/terrain-out/<id>/
# PR #63 adds the 'louisiana' tile (Starbase, Louisiana): --tiles louisiana builds just that one
```

Each tile folder holds `heightmap.png` (16-bit), `heightmap.r16`, `color.jpg`, `preview.jpg` and `landscape.json`
(the Landscape import numbers).

## Environment kit, vehicles and levels

```zsh
PY=/Volumes/backuphome/starship/venv/bin/python
UE=/Volumes/backuphome/EpicGames/UE_5.9/Engine/Binaries/Mac/UnrealEditor-Cmd
PROJ=$PWD/unreal/StarshipLanding/StarshipLanding.uproject

# Generate kit GLBs from kit_dims.json -> unreal/ExternalMedia/kit/ (add --only SM_Gigabay for one part)
$PY tools/kit/build_kit.py

# Download Sketchfab models (needs your own SKETCHFAB_API_TOKEN in the environment; never store it in the repo)
$PY tools/media/fetch_media.py --only model

# Import into Unreal (generated .uasset files are git-ignored)
$UE $PROJ -ExecutePythonScript=$PWD/tools/unreal/import_vehicles.py -unattended -nosplash -AllowCommandletRendering
$UE $PROJ -ExecutePythonScript=$PWD/tools/unreal/import_kit.py -unattended -nosplash -AllowCommandletRendering
$UE $PROJ -ExecutePythonScript=$PWD/tools/unreal/build_levels.py -unattended -nosplash -AllowCommandletRendering
```

Open the editor:

```zsh
open /Volumes/backuphome/EpicGames/UE_5.9/Engine/Binaries/Mac/UnrealEditor.app --args \
  /Volumes/backuphome/starship/starship-game/unreal/StarshipLanding/StarshipLanding.uproject
```

Start straight into a scenario with URL options, for example
`/Game/Maps/L_Starbase?Site=starbase?Pad=B?Vehicle=booster?Dest=earth?Cam=cine`.
Headless captures seen in the local build logs run the editor in `-game -windowed -ResX=1280 -ResY=720 -FPS=30 -DUMPMOVIE`
mode; frames are then encoded with ffmpeg.

## Rendering the common scenarios

```zsh
brew install ffmpeg                                          # once
zsh tools/mac/render_scenarios.sh                            # preview: 1280x720, all six scenarios
zsh tools/mac/render_scenarios.sh final                      # 1920x1080, H.264 + ProRes 422 HQ
zsh tools/mac/render_scenarios.sh preview moon_crew_landing  # one scenario
python3 tools/unreal/render_scenarios.py plan                # print every Unreal command without running it
```

Films land in `/Volumes/backuphome/starship/refs/video/renders/<preset>/`. See [Render Scenarios](Render-Scenarios).

## Verification scripts

```zsh
PY=/Volumes/backuphome/starship/venv/bin/python
$PY tools/verify/check_dims.py                 # #17 tower heights / offsets
$PY tools/verify/check_terrain_alignment.py    # #18 terrain alignment
$PY tools/verify/check_production_site.py      # #19 production site
$PY tools/verify/check_gigabay.py              # #20 Gigabay
$PY tools/verify/check_florida_pads.py         # #21 Florida pads
$PY tools/verify/check_illinois_pads.py        # #22 fictional 10-pad array
$PY tools/verify/check_pad_fidelity.py         # #23 pad surface styles
$PY tools/verify/check_tower_olm_fidelity.py   # #24 tower / OLM fidelity
$PY tools/verify/check_telemetry_overlay.py    # #25 telemetry overlay
$PY tools/verify/check_raptor_plumes.py        # #26 per-engine plumes
$PY tools/verify/check_ship_full_flight.py     # #27 Ship full flight
$PY tools/verify/check_booster_full_flight.py  # #28 Booster full flight
```

Most verification scripts default to `/Volumes/backuphome/starship/terrain-cache`, `terrain-out` and `refs/masks/issueNN/`.
Reports are committed under `docs/env-checks/`; overlay images go to git-ignored `docs/env-checks/local/` and are mirrored to `refs/masks/`.

## Preview renders

```zsh
$PY tools/verify/render_ship_full_flight_preview.py
$PY tools/verify/render_booster_full_flight_preview.py
$PY tools/verify/render_raptor_plumes_preview.py
$PY tools/verify/render_aerial_preview.py \
    --out /Volumes/backuphome/starship/refs/video/previews/issue43_full_aerial_launch_to_landing.mp4
```

Preview clips (720p H.264) are written to `/Volumes/backuphome/starship/refs/video/previews/` and are never committed.

## Git-ignored files

From `.gitignore` and `unreal/.gitignore`:

* Unreal build products: `Binaries/`, `Intermediate/`, `Saved/`, `DerivedDataCache/`, `.vs/`, `*.sln`, `*.xcworkspace/`
* Per-machine overrides: `StarshipLanding/Config/UserEngine.ini`
* Downloaded or generated data: `unreal/TerrainData/`, `unreal/ExternalMedia/`, `unreal/tests/flightcore/build/`
* Generated editor assets: `Content/Maps/`, `Content/Terrain/`, `Content/Materials/`, `Content/FX/`, `Content/Vehicles/`, `Content/EnvKit/`
* Local verification overlays: `docs/env-checks/local/`
* Python caches: `__pycache__/`, `*.pyc`, `.venv/`

CI also fails if any tracked file is over 50 MB or if `.mp4`, `.mov`, `.webm`, `.r16`, `.zip`, `.glb` or `.fbx` files are committed.

## Media and licensing rules

* **SpaceX Flickr photos** are **CC BY-NC 2.0**: credit SpaceX, non-commercial only. They are local reference only.
* **SpaceX (and NASA) YouTube videos** are link-only in the media manifest. Frames extracted locally for reference stay on the external drive.
* **NASA** media is generally not copyrighted, but NASA names and logos must not suggest endorsement.
* **USGS 3DEP**, **USDA/USGS NAIP** and **NOAA** shoreline data are public domain; credit the agencies.
* **OpenStreetMap** data is © OpenStreetMap contributors, [ODbL 1.0](https://www.openstreetmap.org/copyright).
* **Sketchfab** vehicle models are **CC BY 4.0**: credit the author; this does not imply SpaceX endorsement.
* Never commit media, GLBs, `.uasset`/`.umap` files, raw GeoTIFFs or tiles, reference-derived overlays, or credentials/tokens.
* Illinois is always labelled **"Fictional — inspired by SpaceX's Louisiana concept"**; LC-39B is labelled **HYPOTHETICAL**.
