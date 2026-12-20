# Site Look: Spaceport Dusk

Every Earth launch site is now dressed and lit the way Ram's reference for **Starbase, Louisiana** shows it: an
artist's video posted on X by @The_Serge_Ekofo on Dec 19, 2026 (three of its frames were checked; the rest was
not watched). It is art direction, not a record of what exists: every value is a game assumption, and each site keeps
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

## Materials

`tools/unreal/build_look_materials.py` makes `/Game/Materials/Look/M_LookEmissive` (Color x Intensity),
`M_LookWetGround` (Color, Roughness) and `M_LookVapor` (translucent, Opacity). The render setup runs it; without them
the look falls back to the engine's plain material (no glow, no wet sheen, no vapour).

## Previz

```zsh
python3 tools/verify/render_site_look_preview.py        # avenue, aerial and water (or far) views of every site
```

Stills are in `docs/render-previews/look_*.jpg`. The render scenario `louisiana_row_liftoff` (see
[Render Scenarios](Render-Scenarios)) launches from Louisiana pad C3A with the row lined up behind it, from the avenue
and from across the marsh.

## Not verified yet

The C++ (`ASpaceportLookActor`, the lighting changes) and the material script have not been built or run in Unreal.
The cost of the lights (about 3 movable lights per tower, 30 at Louisiana, plus instanced emissive studs) has not
been measured on the Mac mini.
