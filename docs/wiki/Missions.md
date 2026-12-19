# Missions

> *(in [PR #63](https://github.com/ram290476/starship-game/pull/63), not merged yet)*. Data: [`Content/Data/Missions.json`](https://github.com/ram290476/starship-game/blob/feat/missions-louisiana-gigabays/unreal/StarshipLanding/Content/Data/Missions.json) · Planner: `FlightCore/MissionCore.{h,cpp}` (plain C++17, no Unreal headers).

Every mission plays a **time-warped mission timeline** (about 3 s on screen per phase; **Enter** skips) and then hands over to the part you fly with FlightCore: the landing on the Moon or Mars, the ship's return (pad landing, or tower catch at Starbase Pad B), or the **booster catch** at the launch pad. Pick a mission on the menu's **Mission** row, or start one with the URL option `?Mission=<id>`.

## The ten missions

| Mission (`id`) | Status | Ship variant | What happens | You fly |
|---|---|---|---|---|
| Starlink V3 (`starlink_v3`) | **flown** (Flights 13 and 14) | PEZ dispenser | 26 Starlink V3 (~44 t) to 275 km, one every 68 s | ship return or booster catch |
| Rideshare (`rideshare`) | planned | cargo door | 12 customer payloads (24 t) to 550 km | ship return or booster catch |
| Starlab (`station_starlab`) | planned (2029) | cargo door | single-launch station, Voyager with European partner Airbus, 400 km | ship return or booster catch |
| Vast Haven-2 (`station_vast_haven2`) | planned (2030) | cargo door | core module to 425 km | ship return or booster catch |
| NASA observatory (`observatory_l2`) | conceptual | cargo door | 2 tankers, then a 3.2 km/s Sun-Earth L2 injection; the ship is not recovered | booster catch |
| Tanker (`tanker_to_depot`) | planned (Q1 2027 demo) | tanker | docks with the depot, transfers its spare propellant, comes home | ship return or booster catch |
| HLS refuel (`hls_refuel`) | planned (2027) | HLS | 12 tankers fill the depot; the depot fills HLS | booster catch |
| Crewed Moon (`moon_crew`) | planned (Artemis IV, 2028) | HLS (crew) | refuel, trans-lunar injection, NRHO, descent, landing, 6.5-day stay, ascent to NRHO | the lunar landing |
| Cargo Moon (`moon_cargo`) | planned | HLS (cargo) | 6 tankers, 50 t one way to the surface | the lunar landing |
| Crewed Mars (`mars_crew`) | conceptual | Mars crew | 5 tankers top up the ship, trans-Mars injection, 259-day Hohmann cruise, entry, landing | the Mars landing at Jezero |

*flown* = done on a real flight; *planned* = announced or contracted; *conceptual* = studied or invented here. Sources per mission are in `Missions.json` (checked Dec 19, 2026), mainly Wikipedia's [List of Starship launches](https://en.wikipedia.org/wiki/List_of_Starship_launches) and [Starship Propellant Transfer Demonstration](https://en.wikipedia.org/wiki/Starship_Propellant_Transfer_Demonstration).

## How the planner works

* **Orbital mechanics:** vis-viva, Hohmann and patched-conic transfers with NASA fact-sheet GM and radii. Checks: TLI from LEO ~3.1 km/s, ~5-day coast to the Moon, Earth-Mars Hohmann ~259 days, trans-Mars injection ~3.6 km/s.
* **Ascent model:** hot staging at 1.5 km/s, 600 m/s upper-stage losses, 365 s blended Isp, insertion at 200 km then a Hohmann raise. A reusable ship lifts about **125 t** to 275 km (SpaceX: "100+ t").
* **Every burn** uses the rocket equation (Raptor Vacuum 380 s in space, 350 s for landings), worked backwards from the end of the mission so each burn carries the propellant the later burns need.
* **Tanker campaigns** are simulated: per-tanker delivery from the tanker's own ascent, one tanker every 6 days, 1% transfer loss, 0.1% boil-off per day. HLS missions fill a **depot**, which then fills HLS; Mars and the observatory top up directly. The crewed Moon mission comes out at **12 tankers**, inside the 6 to 22 that Wikipedia's launch list carries for the uncrewed lunar demo.
* **Propellant transfer:** 10 s of settling thrust, then 500 kg/s pressure-fed flow; mass is conserved with losses.
* **Honesty:** every unpublished number (dry masses, payload masses, losses, boil-off, cadence, NRHO and landing delta-v) is marked `game assumption` in `MissionCore.cpp` and listed under `assumptions` in `Missions.json`. An impossible mission (for example 250 t of Starlinks) is refused with the reason on screen.

## On screen

The mission panel shows the mission clock, every phase with its duration, delta-v and propellant, a progress bar, the tanker ledger (tankers × delivered, boil-off, transfer losses, ship after refill) and the payloads deployed so far. Then the telemetry overlay takes over for the flyable end.

## Payload models

* Starlink V3: from [wjacobs20301/Starship-Simulator](https://github.com/wjacobs20301/Starship-Simulator) (MIT), pinned to commit `10bff7d`.
* Observatory stand-ins: JWST, Nancy Grace Roman and Hubble from [NASA 3D Resources](https://github.com/nasa/NASA-3D-Resources), pinned to commit `11ebb4e`. No NASA telescope is contracted on Starship.

Download with `tools/media/fetch_media.py --only model`; import is an editor step (not done yet).

## Tests

`ctest` runs `missioncore_tests` (**129 checks**): orbital mechanics against known values, payload to orbit, tanker campaigns, transfer mass balance, every mission feasible with exactly one flyable end, the timeline, and every hand-over flown to a landing or catch on autopilot (a Louisiana pad included). Python checks that `Missions.json` and `MissionCore.cpp` agree.
