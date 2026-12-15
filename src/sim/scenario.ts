import {
  CATCH_TOLERANCES,
  PAD_TOLERANCES,
  RAPTOR_VAC,
  VEHICLES,
  BODIES,
  catchBaseAltitude,
  type BodyId,
  type LandingTolerances,
  type VehicleConstants,
  type VehicleId,
} from "../data/constants";
import { SITES, findPad, type Selection } from "../game/sites";
import { quatAxisAngle, rotateVec } from "../physics/math";
import type { State } from "../physics/state";

export interface Scenario {
  selection: Selection;
  vehicle: VehicleConstants;
  bodyId: BodyId;
  catch: boolean;
  targetX: number;
  targetZ: number;
  targetBaseAlt: number;
  initial: State;
  padName: string;
  siteName: string;
  fictional: boolean;
  fictionalNote: string;
  briefing: string;
  tolerances: LandingTolerances;
  /** Propellant loaded at the start of the terminal descent, kg. */
  initialPropellant: number;
}

interface Start {
  /** Base altitude, m. */
  baseAlt: number;
  vy: number;
  vx: number;
  vz: number;
  offX: number;
  offZ: number;
  /** Nose tilt from vertical, degrees. Positive tilts the nose toward +X. */
  pitchDeg: number;
  /** Terminal-descent propellant, kg. // game assumption (tanks are not full). */
  propellant: number;
  briefing: string;
}

const STARTS: Record<VehicleId, Record<BodyId, Start>> = {
  ship: {
    earth: {
      baseAlt: 2800,
      vy: -45,
      vx: 6,
      vz: 2,
      offX: 16,
      offZ: -10,
      pitchDeg: 72,
      propellant: 140_000,
      briefing:
        "Earth return. Starship is in the belly-flop, nose near the horizon, and has to flip upright before the landing burn.",
    },
    moon: {
      baseAlt: 2200,
      vy: -28,
      vx: 3,
      vz: -2,
      offX: 12,
      offZ: 8,
      pitchDeg: 16,
      propellant: 50_000,
      briefing:
        "Lunar terminal descent. No air, so there is no belly-flop — a short flip, then a pulsed landing burn on the vacuum Raptors.",
    },
    mars: {
      baseAlt: 2600,
      vy: -36,
      vx: 4,
      vz: 2,
      offX: 14,
      offZ: 8,
      pitchDeg: 50,
      propellant: 110_000,
      briefing:
        "Mars arrival. Thin air takes a little energy out, then Starship flips and lights the sea-level Raptors for the landing burn.",
    },
  },
  booster: {
    earth: {
      baseAlt: 1500,
      vy: -38,
      vx: 6,
      vz: 3,
      offX: 22,
      offZ: 14,
      pitchDeg: 10,
      propellant: 200_000,
      briefing:
        "Super Heavy is back from boostback, nearly upright, lined up on a catch tower. The landing burn ends in the chopsticks.",
    },
    moon: {
      baseAlt: 1600,
      vy: -22,
      vx: 3,
      vz: 2,
      offX: 10,
      offZ: -8,
      pitchDeg: 8,
      propellant: 80_000,
      briefing:
        "A booster-class landing on the Moon. There is no tower, so it comes down on the pad. Real Super Heavy has no landing legs; the contact gear is a game stand-in.",
    },
    mars: {
      baseAlt: 1600,
      vy: -28,
      vx: 3,
      vz: -2,
      offX: 12,
      offZ: 6,
      pitchDeg: 8,
      propellant: 140_000,
      briefing:
        "Booster-class landing on Mars, propulsive, onto a pad. No catch tower. Legs are a game stand-in.",
    },
  },
};

export function makeScenario(sel: Selection): Scenario {
  const site = SITES[sel.site];
  const pad = findPad(site, sel.pad);
  if (!pad) throw new Error(`Unknown pad ${sel.pad} at ${sel.site}`);
  const body = BODIES[sel.dest];
  const baseVehicle = VEHICLES[sel.vehicle];
  const vehicle: VehicleConstants =
    sel.vehicle === "ship" && sel.dest === "moon" ? { ...baseVehicle, engine: RAPTOR_VAC } : baseVehicle;
  // Earth catches: Super Heavy at any tower; the ship only where a source says the tower can catch it.
  const catchLanding = sel.dest === "earth" && pad.tower && (sel.vehicle === "booster" || pad.shipCatch);
  const targetBaseAlt = catchLanding ? catchBaseAltitude(vehicle) : 0;
  const start = STARTS[sel.vehicle][sel.dest];
  const pitch = (-start.pitchDeg * Math.PI) / 180;
  const q = quatAxisAngle({ x: 0, y: 0, z: 1 }, pitch);
  const nose = rotateVec(q, { x: 0, y: 1, z: 0 });
  const half = vehicle.height / 2;
  const baseX = pad.x + start.offX;
  const baseY = start.baseAlt;
  const baseZ = pad.z + start.offZ;
  const initial: State = {
    px: baseX + nose.x * half,
    py: baseY + nose.y * half,
    pz: baseZ + nose.z * half,
    vx: start.vx,
    vy: start.vy,
    vz: start.vz,
    qw: q.w,
    qx: q.x,
    qy: q.y,
    qz: q.z,
    wx: 0,
    wy: 0,
    wz: 0,
    propellant: start.propellant,
  };
  const tolBase = catchLanding ? CATCH_TOLERANCES : PAD_TOLERANCES;
  const tolerances: LandingTolerances = { ...tolBase, altitude: targetBaseAlt };
  const where = catchLanding ? `catch at ${pad.name}` : `pad landing at ${pad.name}`;
  return {
    selection: sel,
    vehicle,
    bodyId: body.id,
    catch: catchLanding,
    targetX: pad.x,
    targetZ: pad.z,
    targetBaseAlt,
    initial,
    padName: pad.name,
    siteName: site.name,
    fictional: site.fictional,
    fictionalNote: site.fictionalNote,
    briefing: `${start.briefing} ${where}, ${body.name}.`,
    tolerances,
    initialPropellant: start.propellant,
  };
}
