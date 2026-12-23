# Render Scenarios

Cinematic renders of the most common Starship scenarios, plus Louisiana's row of pads, as Movie Render Queue shots driven by the game
itself. Data: [`Content/Data/RenderScenarios.json`](https://github.com/ram290476/starship-game/blob/main/unreal/StarshipLanding/Content/Data/RenderScenarios.json).

## The scenarios

| Scenario | Level | Shots | Status | Why it is here |
|---|---|---|---|---|
| `liftoff_starbase_pad_b` | `L_Starbase` | engines (close), ignition (low across the pad), rise (beside the booster), clear tower, climb; golden-hour look | flown | Every flight starts here; Starlink V3 launches are the most common mission |
| `louisiana_row_liftoff` | `L_StarbaseLouisiana` | ignition, rise, avenue (looking down the row), across the water (from the marsh) | planned | Ram's reference for Louisiana: the lit row of stacked pads at dusk |
| `booster_catch_starbase_pad_b` | `L_Starbase` | landing burn (ground), from the tower (looking down), catch (beside the arms, slow motion), held | flown | Booster catches on most flights since Flight 5 |
| `ship_catch_starbase_pad_b` | `L_Starbase` | belly flop (ground), from the tower, catch from above (slow motion) | planned | Pad B is the only tower described as able to catch a ship |
| `tanker_booster_catch_lc39a` | `L_LC39A` | descent (ground), catch (tower level) | planned | Tanker flights are the most numerous launches of a Moon campaign |
| `moon_crew_landing` | `L_Moon` | descent (surface, wide), touchdown (surface) | planned | The landing Starship HLS is contracted for |
| `mars_crew_landing` | `L_Mars` | descent (surface, wide), touchdown (surface) | conceptual | The game's farthest destination |

Not in the set: the in-orbit parts (Starlink deployment, propellant transfer at the depot, cruise). In the game
they play as a timeline panel with no 3D scene, so there is nothing for a camera to film yet.

Each shot is one Unreal run. The level opens with the game's URL options, the flight is stepped to the shot's start
time at FlightCore's fixed 120 Hz on autopilot, and `AStarshipCinematicCamera` follows the vehicle from the shot's
position with the named preset (`ground`, `tower`, `surface`).

## Matched to Ram's references (Dec 21, 2026)

Two videos Ram sent, watched without signing in to X:

* **Launch** ([@farzyness, Dec 20, 2026](https://x.com/farzyness/status/2134648967178686687)): fast cuts of a few
  seconds each; close on the engine bells, a low shot across the wet pad as water cannons spray and steam rolls out
  both sides with a low sun behind the tower, a camera beside the booster panning up as it lifts through the steam,
  and a low view as the stack clears the tower against a blue sky. Golden-hour light.
* **Catches** ([@Prograde_Space, Dec 20, 2026](https://x.com/Prograde_Space/status/2134688527665201175)): cameras on
  and above the tower looking down at the booster and ship coming in, slow heavy motion, the booster held with its
  engines glowing, a mission clock in the corner, and a tower lit with white lights on its corners and red beacons.

| From the references | In the game |
|---|---|
| Shot order and pacing | `liftoff_starbase_pad_b` is engines, ignition, rise, clear tower, climb (about 28 s); Louisiana opens with ignition and rise |
| Close-ups and fixed lenses | `aim` (base, center, nose) and `focalMm` per shot |
| Slow push-ins | `dollyMs` drifts the camera |
| Slow motion | `slowmo`: the flight runs at that fraction of the film's speed (0.25 to 0.6 on the launch and catch shots) |
| Camera shake near the engines | `shake`, strongest within about 150 m of the plume |
| Shallow focus | `fStop` |
| Golden-hour light | `?Look=golden`: the `launch_golden` look (low sun behind the tower, blue sky, wet pad, no avenue) |
| Steam rolling out at ignition | `launchSteam` in the look: local fog volumes around the pad that grow from the flight's own deluge start |
| Cameras on and above the tower | tower-top and top-down shots on both catches |
| Mission clock | `clock`: `T+hh:mm:ss` in the corner with the HUD hidden |
| Tower lights | white (golden) or amber (dusk) lights on the tower's four corners every 30 m, red corner beacons every 40 m |

Not matched yet: the gauge insert and the hot-staging shot in space (the mission timeline has no 3D scene yet), the
day-to-night time-lapse, the tower's own geometry detail (the tower comes from the kit in `tools/kit`; its truss is
not yet as fine as the reference's), and the Niagara plume's look, which still needs judging in an Unreal render.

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
| `?Look=dusk\|golden\|day` | site look (default `dusk`, see [Site Look](Site-Look)); the Starbase liftoff and catches render with `golden` (daylight, as in Ram's references), Louisiana and LC-39A with `dusk` |
| `?Aim=base\|center\|nose` | where in the vehicle the camera points |
| `?Focal=<mm>` | a fixed lens instead of the automatic framing |
| `?Dolly=<east>,<south>,<up>` | camera drift in m/s |
| `?Shake=<0..2>` | engine-noise shake near the plume |
| `?FStop=<f>` | aperture |
| `?Slowmo=<x>` | flight seconds per second of film (render shots only) |
| `?Clock=1` | mission clock in the corner with the HUD hidden |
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

## Blender stills (realistic previews and the engine model)

The previz above is a schematic for timing and framing. For a realistic look without Unreal,
`tools/blender/starship_scene.py` builds the scenes in Blender and renders them with Cycles (path traced):

- **Engines:** 33 Raptors on Super Heavy (3 centre, 10 middle, 20 outer) and 6 on Starship (3 sea-level in the
  middle, 3 vacuum bells around them). Each has a parabolic bell with a rolled lip, throat, combustion chamber,
  powerhead, two turbopumps with manifolds and feed lines, and gimbal actuators. The bells hang about 1.3 m (booster)
  and 0.9 m (ship) below the aft skirt, above a thrust puck and a hot-staging ring.
- **Plume:** a white-hot core per engine with Mach diamonds, inside a column of glowing gas (a Cycles volume) that
  is white at the engines, turns yellow then orange down its length, churns with animated noise and thins to smoke;
  it lights the pad.
- **Scene:** the 145 m lattice tower (4.5 m bays, each face X-braced in three panels) with truss chopsticks, work lights and beacons, the launch mount with 20 clamps,
  wet concrete, the sea, a physical sky (Nishita) with volumetric clouds, and billowing deluge steam.

```zsh
blender -b -P tools/blender/starship_scene.py -- --shot all --out /tmp/stills --samples 128 --res 1920x1080
python3 tools/blender/finish_stills.py /tmp/stills docs/render-previews/blender   # denoise and grade
blender -b -P tools/blender/starship_scene.py -- --export unreal/ExternalMedia/blender   # GLBs for Unreal
```

A realistic liftoff film, three shots cut together (ignition low across the pad, the rise past the tower, the
stack clearing the tower against the sky; 11 s of action), comes from `--film`:

```zsh
blender -b -P tools/blender/starship_scene.py -- --film /tmp/film --res 1280x720 --samples 64
python3 tools/blender/finish_stills.py /tmp/film docs/liftoff_blender.mp4 --film   # temporal denoise, grade, cut
```

The stack leaves the mount 2 s after ignition and climbs at 4.5 m/s² (a game assumption that clears the tower
about 8 s after liftoff); the steam rolls out from the mount and the plume grows as the engines start.

Shots: `engines`, `booster_aft`, `ship_engines`, `ignition`, `rise`, `clear_tower`, `booster_catch`, `ship_catch`. The committed
stills in `docs/render-previews/blender/` were rendered in the cloud at 960x540 with 48 samples (no GPU, no
OpenImageDenoise), so they are noisier than a Mac render. `tools/unreal/import_vehicles.py` imports the exported GLBs
as `/Game/Vehicles/SM_SuperHeavy` and `SM_Starship` when the Sketchfab models aren't there.

The Unreal procedural vehicles (`VehicleMeshBuilder`) now hang the same Raptors below the skirt too, with the
bells in their own mesh section (`M_RaptorBell`, bronze-tinted steel) and the powerheads in a fourth section.

## Flight 16 film (Blender)

`tools/blender/flight16_film.py` renders a whole flight matched to the Flight 16 broadcast (SpaceX webcast on X,
Dec 21, 2026, watched by replay without signing in): the water deluge seen from the trench under the launch mount,
ignition, liftoff with the 33 engines seen from below, clearing the tower, hot staging, the boostback burn on 13
engines, the landing burn on 13 then 5 engines, and the catch as the chopsticks close.

The launch site is rebuilt after Pad 2, from the broadcast, SpaceX's Booster 23 photos on X (Dec 22, 2026, seen
without signing in) and NASASpaceflight's "Starbase Pad 2: Design Advancements from Pad 1" (Aug 2025):

- **Tower:** 15 m square, on four thick pale round legs, every face braced in a 45-degree zigzag on 6 m bays,
  plan bracing, platforms, warm-lit stair flights and pipe runs inside, and the ribbed crown house on top. It stands closer to the mount than Pad 1's, so its chopsticks
  are about 10 m shorter.
- **Chopsticks:** mounted just under the crown on an open carriage frame, as in the photos; Pratt box trusses, deep
  at the root and shallow to the tip, with a tip frame and a pair of long braces and a gusset down to the carriage, an orange catch rail on the inner top
  chord with one catch sled each, and a telescopic pusher that steadies the booster.
- **Ship quick disconnect:** a separate box-truss arm below the chopsticks, carrying its valves in a housing on its
  first half, braced to the tower, with the QD plate hanging from its tip onto the ship.
- **Launch mount:** a 28 m square steel block standing on two side walls astride the trench, open at both
  trench ends, its deck with a round opening, 20 clamps and a railing, a sloped concrete berm against its side
  away from the tower, two booster quick disconnects with hoods on the far side from the tower, and their
  service building.
- **Flame trench and ground:** matched to the public-domain NOAA aerial of January 2026 on Wikimedia Commons
  (File:SpaceX_Starbase_Launch_Site_Early_2026.jpg). The ground is a flat concrete apron at grade. The trench is
  cut down through it on a NW-SE line about 40 degrees off the tower, some 115 m long and 18 to 26 m wide, with
  vertical walls, its floor 8 m below grade under the mount and ramping back up to grade at both ends. A
  two-sided flame bucket sits on its floor under the mount, with deluge water from the bucket and the mount's
  plate. The horizontal tank farm is north-east of the pad. Depth, widths and heights are estimates from the
  aerial's shadows and scale.

The booster is a V3 with three grid fins. Their shape follows SpaceX's photos of the first V3 fin (post of Aug 13,
2025): no outer frame, a lattice of large diamond cells whose thin webs have scalloped edges, so the outline is the
cut cells' wavy edge, widest at the root and rounding off to the tip, on a solid root plate with the catch point on
top; the shaft and actuator are inside the tank, so only a short collar shows on the hull. Their placement, centres
about 8.6 m below the booster's top and about 4.5 m out from the hull, follows SpaceX's Booster 23 photos (Dec 2026).
The ship's aft flaps are shaped plates on the line between its tiled and bare halves, with an
actuator cover above each; its smaller forward flaps sit high on the nose, about 22 degrees round toward the bare
leeward side. Both are tiled on the windward face and bare steel on the other. Widths, depths and the flaps'
outlines are estimates; `tools/blender/vehicle_stills.py` renders close-ups of them.

The booster is a V3 with three grid fins. At the catch the arms shut about 3 s before contact and the two grid fins
that face the arms come down onto the catch sleds; the booster hangs high on the tower, about 43 m above the mount
(`TestFlight16Film.test_catch_lands_the_grid_fins_on_the_sleds`). Heights and spacing are game assumptions. The
exhaust is tinted after the photos: white-yellow at the bells, then a translucent pink-violet column.

`tools/blender/pad2_stills.py` renders Pad 2 on its own, in the same model and a low morning sun: the tower and the
stack with the ship arm mated, the chopsticks and ship arm close up, the launch mount with the stack on it, the booster held in the closed arms, the empty
pad, an aerial view of the pad, a view from high overhead like the NOAA aerial, and a view up the flame trench
from its south-east end (`--views`, `--gpu --oidn` on the Mac).

`tools/blender/flight16_finish.py` denoises the frames over time, grades them and draws an overlay laid out like
the webcast's (our own drawing, no logos): Super Heavy on the left and Starship on the right, each with its engine
map (lit engines white), speed and altitude; the mission clock and the milestones (liftoff, max Q, stage sep,
boostback, Super Heavy landing) in the middle. Telemetry comes from `telemetry.json` beside each shot's frames:
read off the broadcast where it showed a figure (T+18: 252 km/h, 0.5 km; T+2:47: 6,159 km/h), game assumptions
elsewhere.

```zsh
zsh tools/mac/render_flight16_blender.sh 1080    # Mac mini GPU (Metal) + OpenImageDenoise, 1920x1080
zsh tools/mac/render_flight16_blender.sh         # 4K, 3840x2160, 128 samples: many hours
# anywhere: blender -b -P tools/blender/flight16_film.py -- --out /tmp/f16 --res 640x360 --samples 16
#           python3 tools/blender/flight16_finish.py /tmp/f16 flight16.mp4
```

The cloud render (no GPU) was 640x360 at 16 samples; 4K needs the Mac.

## Not verified yet

The Unreal side (C++ changes, the setup script and the Movie Render Queue runs) has not been built or run: the
session that wrote it had no Unreal editor. Build on the Mac mini first (`zsh tools/mac/build_mac.sh`).

### Booster and ship details from the X Pulse teardowns (Dec 2026)

Two fan-made 3D teardowns on X (X Pulse, Booster 23 on Dec 22 and the ship on Dec 23, 2026) are used alongside
SpaceX's own photos:

- **Grid fins:** three per booster, two directly opposite each other so they land on the two catch arms and one
  halfway between, leaving one side open (`BOOSTER_FIN_ANGLES`). Each is a rounded six-sided lattice panel, widest
  across its middle, on a short stalk.
- **Hot-staging ring:** an open V-truss between two rings, with the top dome showing through.
- **Ship aft flaps:** long, thin plates about 17 m long down the lower body, with a hinge fairing and actuator housing.
- **Ship forward flaps:** slim and swept back along the nose, 140 degrees apart on the leeward side.
- **Ship details:** a raceway up the leeward side and the payload door.

Sizes are estimates read from the videos; SpaceX publishes no drawings. `vehicle_stills.py` renders close-ups,
including the new `ship_leeward` and `booster_top` views.

### Ship heat shield tiles (Dec 2026)

The ship's windward half is covered in about 13,000 individual tiles, each its own slab with a gap round it so the
thin dark gap round it (`tile_ship_body` and `tile_flap` in `starship_scene.py`). Where the tile shapes change, the
small tiles sit a little lower and tuck under the larger ones, so no gap opens at the transitions:

- **Body:** black hexagons about 0.3 m across their flats, each a slightly different shade, with the odd paler
  replacement tile.
- **Seams:** small hexagons along the jagged edge where the tiles meet the bare steel, and in bands across the ring
  seams, as on Ship 43 rolling to the pad (Dec 19, 2026).
- **Flaps:** the body's hexagons edge to edge, with small ones filling the band round each flap's edges.
- **Nose tip:** rings of fitted four-sided tiles where hexagons would get too narrow.

Tile sizes and band spacing are estimates from video. `vehicle_stills.py` renders the close-ups: `tiles_windward`,
`tiles_body`, `tiles_seam`, `nose_tip`, `aft_flap_tiles` and `fwd_flap_tiles`.
