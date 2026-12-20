# Render Scenarios

Cinematic renders of the most common Starship scenarios, plus Louisiana's row of pads, as Movie Render Queue shots driven by the game
itself. Data: [`Content/Data/RenderScenarios.json`](https://github.com/ram290476/starship-game/blob/main/unreal/StarshipLanding/Content/Data/RenderScenarios.json).

## The scenarios

| Scenario | Level | Shots | Status | Why it is here |
|---|---|---|---|---|
| `liftoff_starbase_pad_b` | `L_Starbase` | ignition (ground, 360 m), climb (ground, 2.8 km) | flown | Every flight starts here; Starlink V3 launches are the most common mission |
| `louisiana_row_liftoff` | `L_StarbaseLouisiana` | avenue (looking down the row), across the water (from the marsh) | planned | Ram's reference for Louisiana: the lit row of stacked pads at dusk |
| `booster_catch_starbase_pad_b` | `L_Starbase` | landing burn (ground, 1.4 km), catch (tower level) | flown | Booster catches on most flights since Flight 5 |
| `ship_catch_starbase_pad_b` | `L_Starbase` | belly flop (ground, 1.1 km), catch (tower level) | planned | Pad B is the only tower described as able to catch a ship |
| `tanker_booster_catch_lc39a` | `L_LC39A` | descent (ground), catch (tower level) | planned | Tanker flights are the most numerous launches of a Moon campaign |
| `moon_crew_landing` | `L_Moon` | descent (surface, wide), touchdown (surface) | planned | The landing Starship HLS is contracted for |
| `mars_crew_landing` | `L_Mars` | descent (surface, wide), touchdown (surface) | conceptual | The game's farthest destination |

Not in the set: the in-orbit parts (Starlink deployment, propellant transfer at the depot, cruise). In the game
they play as a timeline panel with no 3D scene, so there is nothing for a camera to film yet.

Each shot is one Unreal run. The level opens with the game's URL options, the flight is stepped to the shot's start
time at FlightCore's fixed 120 Hz on autopilot, and `AStarshipCinematicCamera` follows the vehicle from the shot's
position with the named preset (`ground`, `tower`, `surface`).

## Rendering on the Mac mini

```zsh
brew install ffmpeg                                          # once
zsh tools/mac/render_scenarios.sh                            # preview: 1280x720, every scenario
zsh tools/mac/render_scenarios.sh final                      # 1920x1080, H.264 + ProRes 422 HQ
zsh tools/mac/render_scenarios.sh preview ship_catch_starbase_pad_b,moon_crew_landing
```

The script runs three steps of `tools/unreal/render_scenarios.py` (each can be run on its own):

1. **setup** runs `tools/unreal/setup_render_scenarios.py` in `UnrealEditor-Cmd`. It creates
   `/Game/Cinematics/Render/LS_Render_<scenario>__<shot>` (an empty Level Sequence as long as the shot) and
   `MRQ_Starship_<preset>` (deferred rendering, PNG, spatial and temporal samples, warm-up frames, cinematic
   console variables, Game Overrides with **no** game mode override so `AStarshipGameMode` runs). It also writes
   `Saved/RenderScenarios/levels.json`; a level that is not built yet renders on flat ground.
2. **render** runs one command-line Movie Render Queue job per shot:
   `UnrealEditor <uproject> "/Game/Maps/L_Starbase?Site=starbase?Pad=B?...?Sync=seq" -game -StarshipOptions=... -LevelSequence=... -MoviePipelineConfig=...`.
   `python3 tools/unreal/render_scenarios.py plan` prints every command.
3. **encode** turns each shot's PNGs into H.264, joins the shots into one film per scenario, adds a contact sheet
   and, for `final`, `film` and `uhd`, a ProRes 422 HQ master.

Output: `/Volumes/backuphome/starship/refs/video/renders/<preset>/<scenario>.mp4` (set `RENDER_OUT` to change it).

| Preset | Resolution | Samples per frame | Use |
|---|---|---|---|
| `preview` | 1280x720 | 1 spatial x 4 temporal | first look, timing |
| `final` | 1920x1080 | 2 x 8 | delivery |
| `film` | 1920x1080 | 4 x 16 | Photoreal look: high-quality Lumen, fine volumetric fog, 4096 shadows; several times slower than `final`, so try one scenario first |
| `uhd` | 3840x2160 | 2 x 8 | 4K; check memory first |

## Game options added for rendering

| Option | Effect |
|---|---|
| `?SkipTimeline=1` | a catalogue mission skips its timeline and starts at the flyable end |
| `?StartAt=<s>` | the flight is stepped ahead this many seconds before the shot starts |
| `?Shot=ground\|tower\|surface` | camera preset |
| `?CamOffset=<east>,<south>,<up>` | camera position in metres from the pad or landing site |
| `?Fill=<0..1>` | share of the frame height the vehicle fills |
| `?Quality=cine` | starts in the Cinematic render preset (as `G`) |
| `?Hud=0` | no telemetry overlay or HUD |
| `?Sync=seq` | the flight follows the clock of the `LS_Render_*` sequence Movie Render Queue plays, so loading, warm-up and temporal samples never shift it |
| `?Look=dusk\|day` | site look (default `dusk`, see [Site Look](Site-Look)); every Earth scenario renders with `dusk` |
| `-StarshipOptions="?..."` | the same options on the command line, in case Movie Render Queue reloads the map |

The cinematic camera's filmback is now Super 35 cropped to 16:9 (24.89 x 14.00 mm), so 16:9 renders are neither
pillarboxed nor framed tighter than `Fill`.

## Previz (no Unreal)

`tools/verify/render_scenario_previews.py` flies every scenario with live FlightCore
(`tools/verify/dump_scenario_trace.cpp`) and draws it through the same camera model (`scenario_previz.py` mirrors
`AStarshipCinematicCamera`): schematic sky and ground, tower and chopsticks, vehicle, plumes, steam and dust.
It checks shots, timing and framing; it is not a substitute for the Unreal renders.

```zsh
python3 tools/verify/render_scenario_previews.py               # -> /Volumes/backuphome/starship/refs/video/previews/render_scenarios/
python3 tools/verify/render_scenario_previews.py --stills-dir docs/render-previews
```

Contact sheets are committed in `docs/render-previews/`. The CI test `TestRenderScenarios` flies every scenario and
fails if a shot starts after its flight ends, if the vehicle leaves the frame, or if a render command uses an
option the game does not read.

## Not verified yet

The Unreal side (C++ changes, the setup script and the Movie Render Queue runs) has not been built or run: the
session that wrote it had no Unreal editor. Build on the Mac mini first (`zsh tools/mac/build_mac.sh`).
