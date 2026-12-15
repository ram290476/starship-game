/**
 * Vehicle and planetary constants for the landing sim.
 * Each value is either cited to a public page or marked `// game assumption`.
 * Derived quantities (areas, catch-base altitude, moments of inertia) are
 * computed from these values rather than copied as extra magic numbers.
 */

/** Conventional standard gravity, used only to turn Isp into mass flow. */
// CODATA / SI conventional value, exact by definition: 9.80665 m/s^2.
// https://physics.nist.gov/cgi-bin/cuu/Value?gn
export const G0 = 9.80665;

export const FIXED_DT = 1 / 120;

export type BodyId = "earth" | "moon" | "mars";
export type VehicleId = "ship" | "booster";

export interface BodyConstants {
  id: BodyId;
  name: string;
  /** Constant gravitational acceleration, m/s^2. Flat-surface model. */
  g: number;
  /** Sea-level / surface density, kg/m^3. Zero when there is no drag. */
  rho0: number;
  /** Exponential scale height, m. Ignored when `atmosphere` is false. */
  scaleHeight: number;
  atmosphere: boolean;
  sky: string;
}

/**
 * Mean surface gravity from the NASA planetary fact sheets:
 * - Earth 9.820 m/s^2: https://nssdc.gsfc.nasa.gov/planetary/factsheet/earthfact.html
 * - Moon 1.62 m/s^2: https://nssdc.gsfc.nasa.gov/planetary/factsheet/moonfact.html
 * - Mars 3.73 m/s^2: https://nssdc.gsfc.nasa.gov/planetary/factsheet/marsfact.html
 * Flat-surface, constant-g model (game assumption; fine over a few km of descent).
 */
export const BODIES: Record<BodyId, BodyConstants> = {
  earth: {
    id: "earth",
    name: "Earth",
    g: 9.82,
    // NASA Earth fact sheet: surface density 1.217 kg/m^3, scale height 8.5 km.
    // https://nssdc.gsfc.nasa.gov/planetary/factsheet/earthfact.html
    rho0: 1.217,
    scaleHeight: 8500,
    atmosphere: true,
    sky: "#9bb6d6",
  },
  moon: {
    id: "moon",
    name: "Moon",
    g: 1.62,
    // NASA Moon fact sheet gives a collisionless exosphere, not an atmosphere
    // that produces aerodynamic drag at landing speeds. Density is treated as 0.
    // https://nssdc.gsfc.nasa.gov/planetary/factsheet/moonfact.html
    rho0: 0,
    scaleHeight: 1,
    atmosphere: false,
    sky: "#000000",
  },
  mars: {
    id: "mars",
    name: "Mars",
    g: 3.73,
    // NASA Mars fact sheet: surface density ~0.016 kg/m^3, scale height 11.0 km.
    // https://nssdc.gsfc.nasa.gov/planetary/factsheet/marsfact.html
    rho0: 0.016,
    scaleHeight: 11000,
    atmosphere: true,
    sky: "#c46a45",
  },
};

export interface EngineConstants {
  name: string;
  /** Sea-level thrust of one engine, N. */
  thrustSL: number;
  /** Vacuum thrust of one engine, N. */
  thrustVac: number;
  ispSL: number;
  ispVac: number;
}

const tf = (tonnesForce: number) => tonnesForce * 1000 * G0;

/**
 * Raptor 3 sea-level thrust 250 tf is the figure on SpaceX's specification page.
 * https://www.spacex.com/vehicles/starship/technical-specifications
 * Vacuum thrust 275 tf and the Raptor 3 generation are from the Raptor article's
 * cited performance table.
 * https://en.wikipedia.org/wiki/SpaceX_Raptor
 * Block 3 Super Heavy specific impulse SL 330 s / vac 350 s:
 * https://en.wikipedia.org/wiki/SpaceX_Super_Heavy
 * (The Starship infobox lists 327 s at sea level; the ship's sea-level Raptors use
 * the Block 3 330 s figure here too. No Raptor 3-specific Isp is published.)
 * Raptor Vacuum specific impulse 380 s (upper-stage vacuum engines):
 * https://en.wikipedia.org/wiki/SpaceX_Starship
 */
export const RAPTOR_SL: EngineConstants = {
  name: "Raptor 3",
  thrustSL: tf(250),
  thrustVac: tf(275),
  ispSL: 330,
  ispVac: 350,
};

/**
 * // game assumption: no Raptor Vacuum thrust figure is in the grounding pack.
 * 275 tf matches Raptor 3 vacuum thrust; SpaceX's ship total of 1,614 tf over
 * 6 engines is about 269 tf each (https://www.spacex.com/vehicles/starship/).
 */
export const RAPTOR_VAC: EngineConstants = {
  name: "Raptor Vacuum",
  // game assumption: sea-level thrust of the vacuum nozzle is not separately
  // published; lunar runs use the vacuum endpoint only.
  thrustSL: tf(200),
  thrustVac: tf(275),
  ispSL: 330, // game assumption, unused on the Moon (vacuum endpoint is used)
  ispVac: 380,
};

export interface VehicleConstants {
  id: VehicleId;
  name: string;
  /** Metres. */
  height: number;
  /** Metres. */
  diameter: number;
  /** Kilograms. Structural mass without propellant. */
  dryMass: number;
  /** Kilograms. Full-tank capacity, not the terminal-descent load. */
  propellantCapacity: number;
  /** Total engines on the vehicle (sourced). */
  engineCount: number;
  /** How many engines the landing burn may light. */
  maxLandingEngines: number;
  engine: EngineConstants;
  /**
   * Steady-state minimum throttle of a lit engine.
   * // game assumption — public Raptor deep-throttle floor is not a single
   * official number; discussions cluster near 40%. Below this the controller
   * pulse-width-modulates instead of holding a forbidden throttle.
   */
  minThrottle: number;
  /** Maximum gimbal angle, radians. // game assumption (about 15°). */
  maxGimbal: number;
  /** Peak RCS torque about each body axis, N·m. // game assumption. */
  rcsTorque: number;
  /** Axial drag coefficient, tail-first or nose-first. // game assumption. */
  cdAxial: number;
  /** Broadside drag coefficient. // game assumption. */
  cdBroadside: number;
}

/**
 * Dimensions, propellant capacity, engine count and booster dry mass are public.
 * Ship dry mass is the 2021 "roughly 100 t" statement cited by Wikipedia; SpaceX's
 * current specification page does not list a Block 3 ship dry mass.
 * - Specs (ship 52 m / 9 m / 1,600 t, booster 72 m / 9 m / 3,650 t, 33 Raptors
 *   of which 13 are maneuverable, ship is 3 sea-level + 3 vacuum):
 *   https://www.spacex.com/vehicles/starship/technical-specifications
 * - Booster Block 2 empty mass 275 t (gross 3,675 t − propellant 3,400 t).
 *   Block 3 empty mass is not on the SpaceX spec page; 275 t is the published figure used here:
 *   https://en.wikipedia.org/wiki/SpaceX_Super_Heavy
 * - Ship dry mass roughly 100 t, Elon Musk, 2021, via:
 *   https://en.wikipedia.org/wiki/SpaceX_Starship
 */
export const VEHICLES: Record<VehicleId, VehicleConstants> = {
  ship: {
    id: "ship",
    name: "Starship",
    height: 52,
    diameter: 9,
    // game assumption: no official Block 3 ship dry mass is published. 100 t is Musk's 2021
    // "roughly 100 t" for an early ship: https://en.wikipedia.org/wiki/SpaceX_Starship
    dryMass: 100_000,
    // Block 3 ship propellant 1,600 t: https://www.spacex.com/vehicles/starship/
    propellantCapacity: 1_600_000,
    // 6 Raptors: three sea-level Raptors and three Raptor Vacuum: https://www.spacex.com/vehicles/starship/
    engineCount: 6,
    // game assumption: Earth and Mars landing burns light the three sea-level
    // engines. The lunar case swaps in the three vacuum engines (see scenario).
    maxLandingEngines: 3,
    engine: RAPTOR_SL,
    minThrottle: 0.4,
    maxGimbal: (15 * Math.PI) / 180,
    // game assumption. Aero flap moments are not modeled, so RCS is sized to
    // flip the ship from a belly-flop in a few seconds on its own.
    rcsTorque: 22_000_000,
    cdAxial: 0.5,
    cdBroadside: 1.28,
  },
  booster: {
    id: "booster",
    name: "Super Heavy",
    height: 72,
    diameter: 9,
    // game assumption: no official Block 3 booster dry mass. 275 t is the Wikipedia infobox figure
    // (listed under Block 2; a note there says 200 t): https://en.wikipedia.org/wiki/SpaceX_Super_Heavy
    dryMass: 275_000,
    // Block 3 booster propellant 3,650 t: https://www.spacex.com/vehicles/starship/
    propellantCapacity: 3_650_000,
    // 33 Raptors, 13 maneuverable in the center: https://www.spacex.com/vehicles/starship/
    engineCount: 33,
    // 13 center engines are the maneuverable set (SpaceX spec page above).
    maxLandingEngines: 13,
    engine: RAPTOR_SL,
    minThrottle: 0.4,
    maxGimbal: (15 * Math.PI) / 180,
    // game assumption. Same reason as the ship: flip authority without aero moments.
    rcsTorque: 45_000_000,
    cdAxial: 0.5,
    cdBroadside: 1.15,
  },
};

/**
 * Tower heights are per pad, from OpenStreetMap height tags (143 m to 144.5 m);
 * see src/data/sites/*.ts.
 *
 * // game assumption: height of the chopstick pin line on a ~144 m tower.
 * Real catch photos show the arms well above the mount and below the tower top.
 */
export const CHOPSTICK_ALTITUDE_M = 100;

/** // game assumption: lift pins sit this far below the nose. */
export const PIN_BELOW_NOSE_M = 4;

export function axialArea(vehicle: VehicleConstants): number {
  const r = vehicle.diameter / 2;
  return Math.PI * r * r;
}

export function broadsideArea(vehicle: VehicleConstants): number {
  return vehicle.diameter * vehicle.height;
}

/** Uniform-cylinder pitch inertia about the CG. // game assumption: uniform mass. */
export function pitchInertia(vehicle: VehicleConstants, mass: number): number {
  const r = vehicle.diameter / 2;
  const length = vehicle.height;
  return mass * ((r * r) / 4 + (length * length) / 12);
}

/** Uniform-cylinder roll inertia about the long axis. // game assumption. */
export function rollInertia(vehicle: VehicleConstants, mass: number): number {
  const r = vehicle.diameter / 2;
  return mass * ((r * r) / 2);
}

/**
 * Base-of-engines altitude when the lift pins are in the chopsticks.
 * // game assumption geometry, using the public tower and vehicle heights above.
 */
export function catchBaseAltitude(vehicle: VehicleConstants): number {
  const pinAboveBase = vehicle.height - PIN_BELOW_NOSE_M;
  return CHOPSTICK_ALTITUDE_M - pinAboveBase;
}

export interface LandingTolerances {
  /** Absolute vertical speed, m/s. */
  maxAbsVerticalSpeed: number;
  maxHorizontalSpeed: number;
  maxTiltDeg: number;
  /** Horizontal miss from the pad / catch center, m. */
  maxPositionError: number;
  /** Target base altitude, m. */
  altitude: number;
  /** Allowed |altitude error|, m. */
  altitudeBand: number;
}

/**
 * Playable success windows.
 * // game assumption. SpaceX publishes no catch or landing tolerances
 * (position, speed, tilt); see grounding/GROUNDING.md section 3c. Public catch footage is a precision task; these bands are
 * wider than a real chopstick window so a keyboard landing is possible, and
 * still tight enough that a crash or a miss fails.
 */
export const PAD_TOLERANCES: Omit<LandingTolerances, "altitude"> = {
  maxAbsVerticalSpeed: 2.5,
  maxHorizontalSpeed: 2,
  maxTiltDeg: 5,
  maxPositionError: 15,
  altitudeBand: 1.5,
};

export const CATCH_TOLERANCES: Omit<LandingTolerances, "altitude"> = {
  maxAbsVerticalSpeed: 1.2,
  maxHorizontalSpeed: 1,
  maxTiltDeg: 3,
  maxPositionError: 5,
  altitudeBand: 3.5,
};
