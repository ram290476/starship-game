/**
 * All simulation constants in one module. Each value has a source URL or // game assumption.
 */

// https://en.wikipedia.org/wiki/Standard_gravity
export const GRAVITY_EARTH = 9.80665;

// https://nssdc.gsfc.nasa.gov/planetary/factsheet/moonfact.html
export const GRAVITY_MOON = 1.62;

// https://nssdc.gsfc.nasa.gov/planetary/factsheet/marsfact.html
export const GRAVITY_MARS = 3.71;

export const GRAVITY_BY_BODY = {
  earth: GRAVITY_EARTH,
  moon: GRAVITY_MOON,
  mars: GRAVITY_MARS,
} as const;

// game assumption — terminal-descent start altitudes (m AGL)
export const INITIAL_ALTITUDE = {
  earth: 1200,
  moon: 800,
  mars: 1500,
} as const;

// game assumption — initial downward vertical speed (m/s)
export const INITIAL_VERTICAL_SPEED = {
  earth: -85,
  moon: -35,
  mars: -70,
} as const;

// game assumption — small horizontal residual (m/s)
export const INITIAL_HORIZONTAL_SPEED = 5;

// https://en.wikipedia.org/wiki/Specific_impulse — Raptor vacuum ~380 s; landing uses SL engines
// game assumption — sea-level Isp for landing burn
export const ISP_SEA_LEVEL = 330;

// https://www.spacex.com/vehicles/starship/
// game assumption — aggregate SL thrust for Starship (33 engines not all lit on landing)
export const STARSHIP = {
  dryMassKg: 100_000, // game assumption — varies by mission
  propellantKg: 150_000, // game assumption — residual at landing
  maxThrustN: 12_000_000, // game assumption — subset of Raptors for landing
  minThrottle: 0.4,
  maxThrottle: 1.0,
  gimbalMaxRad: 0.15, // game assumption
  lengthM: 50, // game assumption from public dimensions ~50 m
  diameterM: 9, // https://www.spacex.com/vehicles/starship/ ~9 m
  inertiaPitch: 3e6, // game assumption kg·m²
  inertiaRoll: 2.5e6,
  rcsTorqueNm: 350_000, // game assumption
} as const;

// https://www.spacex.com/vehicles/super-heavy/
export const BOOSTER = {
  dryMassKg: 200_000, // game assumption
  propellantKg: 300_000, // game assumption — landing with reserves
  maxThrustN: 72_000_000, // game assumption — 33× Raptor boost config, not all at catch
  minThrottle: 0.45,
  maxThrottle: 1.0,
  gimbalMaxRad: 0.12,
  lengthM: 71, // game assumption
  diameterM: 9,
  inertiaPitch: 8e6,
  inertiaRoll: 6e6,
  rcsTorqueNm: 900_000,
} as const;

// game assumption — reference area for drag (m²) ~ frontal πr²
export const DRAG_REF_AREA = Math.PI * (STARSHIP.diameterM / 2) ** 2;

// game assumption — dimensionless drag coefficient for blunt body descent
export const DRAG_COEFFICIENT = 0.8;

// https://en.wikipedia.org/wiki/Density_of_air — ρ0 at sea level ~1.225 kg/m³
export const RHO0_EARTH = 1.225;

// game assumption — Mars surface density ~0.02 kg/m³ (NASA fact sheets vary by altitude)
export const RHO0_MARS = 0.02;

// game assumption — scale height H (m); Earth ~8500, Mars ~11100
export const SCALE_HEIGHT_EARTH = 8500;
export const SCALE_HEIGHT_MARS = 11_000;

// Fixed timestep (game assumption — 120 Hz)
export const DT = 1 / 120;

export const MAX_SIM_TIME = 600;

// https://en.wikipedia.org/wiki/SpaceX_Starship#Booster_recovery — chopstick catch vs pad
// game assumption — landing tolerance envelopes
export const LANDING = {
  maxVerticalSpeedMps: 6.0,
  maxHorizontalSpeedMps: 8.0,
  maxTiltDeg: 8,
  maxPositionErrorM: 15,
  idealVerticalSpeedMps: 2.0,
} as const;

// Booster tower catch — tighter horizontal, slightly more tilt allowed
export const TOWER_CATCH = {
  maxVerticalSpeedMps: 4.0,
  maxHorizontalSpeedMps: 2.0,
  maxTiltDeg: 6,
  maxPositionErrorM: 3,
} as const;

// Exhaust plume visual only
export const PLUME_LENGTH_M = 40;