# Site Look: Spaceport Dusk

Every Earth launch site is now dressed and lit the way Ram's reference for **Starbase, Louisiana** shows it: an
artist's video posted on X by @The_Serge_Ekofo on Dec 19, 2026 (five of its frames were checked, watched without
signing in to X). It is art direction, not a record of what exists: every value is a game assumption, and each site keeps
its status label (**PLANNED**, **FUTURE PAD**, **HYPOTHETICAL**, **FICTIONAL**). The artist shows dozens of pads; the
game keeps the 10 pads of the announced plan.

Data: [`Content/Data/SiteLook.json`](https://github.com/ram290476/starship-game/blob/main/unreal/StarshipLanding/Content/Data/SiteLook.json) ·
Code: `ASpaceportLookActor` (`SpaceportLook.{h,cpp}`) · Same layout in Python: `tools/verify/site_look.py`.

## What the reference shows, and what the game places

| In the reference | In the game (`spaceport_dusk`) |
|---|---|
| Low sun behind cloud banks, orange sky | Sun 5° up, warm colour, denser warm fog, exposure +0.7, white balance 5200 K |
| Wet, reflective concrete | A wet apron (150 m) under every pad and a wet avenue (`M_LookWetGround`, roughness 0.12) |
| A full stack beside every tower | A Super Heavy with the ship on top at every pad, except the one you fly from |
| Towers lit with amber lights, red beacon on top | Amber work lights every 30 m, one amber light washing the stack, a flood on the pad, a red beacon blinking at 0.5 Hz |
| Vapour venting | Venting puffs at the booster top and the ship's quick disconnect (`M_LookVapor`) |
| A wide road with blue edge lights along the row | An avenue 40 m wide, 110 m from the pads on the side away from the towers, blue edge lights every 20 m, dashed amber centre line |
| Service trucks with headlights | Two vehicles per pad with headlights |
| A stack riding a lit transporter | A full stack on a lit transporter driving along the avenue at 3 m/s |
| Gigabays | A red roof beacon and amber work lights on every Gigabay on the tile |

The same look applies at Starbase (Pads A and B), LC-39A, LC-39B, SLC-37 (37A and 37B), all ten Louisiana pads and
the fictional Illinois pads. `?Look=day` brings back the plain daylight sites; `?Look=<name>` picks another look added
to the file.

## Photoreal layer

Ram's note on the first version: it looked cartoonish next to the reference. The previz stills are drawings and never
will match it; the realism has to come from Unreal. This layer is what does that:

| What | How |
|---|---|
| Real surfaces | `tools/unreal/build_look_materials.py` builds physically based materials: `M_LookWetGround` (wet concrete), `M_LookWetAsphalt` (the avenue), `M_LookStainless` (the display stacks), `M_LookTowerSteel` (towers, trucks, transporter deck). World-space mapping at real tile sizes, large-scale stains and streaks, and puddles that turn to near-mirrors (roughness 0.03, flat normal). `Wetness` and `PuddleAmount` come from `SiteLook.json`. |
| Textures | `tools/media/fetch_look_textures.py` downloads 2k diffuse, roughness and DirectX normal maps from [Poly Haven](https://polyhaven.com) (CC0 1.0; credited although no attribution is required) into `unreal/ExternalMedia/textures/look/` (git-ignored). Slots and candidate assets are in `Content/Data/LookTextures.json`. `tools/mac/render_scenarios.sh` fetches them once. Without them the materials build untextured. |
| Haze and light shafts | Volumetric fog on the height fog; every look light scatters in it (`volumetricScattering` 3), and the pad floods cast volumetric shadows, which gives the glow and shafts seen in the reference. |
| Vapour | A local fog volume (UE 5.3+) at the booster top and the ship's quick disconnect, lit by the floods; engines without them fall back to the old translucent puffs. |
| Sky | The sun drives the sky atmosphere, so a 5° sun is reddened and dimmed physically. |
| Detailed stacks | The display stacks use the imported vehicle models (`/Game/Vehicles/SM_SuperHeavy`, `SM_Starship`, from `tools/unreal/import_vehicles.py`) when they exist, else the procedural meshes in `M_LookStainless`. |
| Camera | Film grain, vignette, slight lens fringing, and local exposure that keeps detail in the bright lights. |
| Render quality | New `film` render preset: 1920x1080, 4 spatial x 16 temporal samples (64 renders a frame), long warm-up for Lumen, finer volumetric fog grid, higher-quality Lumen lighting and reflections, 4096 shadow maps, full view distance. `zsh tools/mac/render_scenarios.sh film louisiana_row_liftoff` |

Engine settings that changed across 5.x releases (local fog volumes, film grain, local exposure, volumetric fog
albedo) are set by name, so the code builds on any 5.x engine and skips what the engine lacks.

## Previz

```zsh
python3 tools/verify/render_site_look_preview.py        # avenue, aerial and water (or far) views of every site
```

Stills are in `docs/render-previews/look_*.jpg`. They are supersampled and get a camera finish (bloom, filmic
highlights, fringing, vignette, grain), but they remain drawings: no real materials, volumetric light or shadows. The render scenario `louisiana_row_liftoff` (see
[Render Scenarios](Render-Scenarios)) launches from Louisiana pad C3A with the row lined up behind it, from the avenue
and from across the marsh.

## Not verified yet

None of the Unreal side has been built or run here (no Unreal in this environment): the C++
(`ASpaceportLookActor`, the lighting), the material script and the texture fetcher's downloads. To judge on the Mac
mini: the overall exposure and light intensities (starting values, tune in `SiteLook.json`), the vapour volumes' size
(the code assumes a local fog volume is 5 m in radius at scale 1), how the textures tile, and the cost of the lights
(about 3 movable lights per tower plus shadowed floods, 30 at Louisiana) and of the `film` preset.

## Launch look (`launch_golden`)

`?Look=golden` picks the golden-hour light from Ram's launch reference (an X post by @farzyness, Dec 20, 2026): a
sun 8° up behind the tower as seen from the ignition camera, blue sky, a wetter pad, only the launching stack, no
avenue, transporter or service vehicles, and white tower lights. Both looks have `launchSteam`: local fog volumes
around the flown pad that appear when the flight's deluge starts and roll outward over about 7 to 8 s. Both looks
also light the tower the way Ram's catch reference (an X post by @Prograde_Space, Dec 20, 2026) shows it: lights on
the four corners every 30 m and red corner beacons every 40 m.
