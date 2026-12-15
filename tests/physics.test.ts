import { describe, expect, it } from "vitest";
import {
  BODIES,
  FIXED_DT,
  G0,
  VEHICLES,
  axialArea,
} from "../src/data/constants";
import { aerodynamicDrag, atmosphericDensity } from "../src/physics/drag";
import { stepVehicle } from "../src/physics/integrator";
import { scoreLanding } from "../src/physics/landing";
import { consumePropellant, massFlowRate } from "../src/physics/mass";
import type { State } from "../src/physics/state";

function resting(partial: Partial<State> = {}): State {
  return {
    px: 0,
    py: 1000,
    pz: 0,
    vx: 0,
    vy: 0,
    vz: 0,
    qw: 1,
    qx: 0,
    qy: 0,
    qz: 0,
    wx: 0,
    wy: 0,
    wz: 0,
    propellant: 0,
    ...partial,
  };
}

describe("integrator", () => {
  it("free-falls on the Moon with the symplectic Euler offset", () => {
    const body = BODIES.moon;
    const vehicle = VEHICLES.ship;
    const dt = FIXED_DT;
    const t = 2;
    const steps = Math.round(t / dt);
    let state = resting({ propellant: 0 });
    for (let i = 0; i < steps; i += 1) {
      state = stepVehicle(state, { engines: 0, throttle: 0, gimbalX: 0, gimbalZ: 0, rcsX: 0, rcsY: 0, rcsZ: 0 }, { body, vehicle }, dt);
    }
    const g = body.g;
    expect(state.vy).toBeCloseTo(-g * t, 9);
    const analytic = 1000 - 0.5 * g * t * t;
    const symplectic = analytic + 0.5 * (-g) * t * dt;
    expect(state.py).toBeCloseTo(symplectic, 6);
    expect(state.px).toBeCloseTo(0, 8);
  });

  it("applies a gimbal moment that spins the vehicle", () => {
    const body = BODIES.moon;
    const vehicle = VEHICLES.ship;
    let state = resting({ py: 200, propellant: 50_000 });
    const dt = FIXED_DT;
    for (let i = 0; i < 30; i += 1) {
      state = stepVehicle(
        state,
        { engines: 1, throttle: 1, gimbalX: 0.08, gimbalZ: 0, rcsX: 0, rcsY: 0, rcsZ: 0 },
        { body, vehicle },
        dt,
      );
    }
    expect(Math.abs(state.wx)).toBeGreaterThan(0.005);
    expect(state.propellant).toBeLessThan(50_000);
  });
});

describe("drag", () => {
  it("halves every scale height and is zero on the Moon", () => {
    const earth = BODIES.earth;
    expect(atmosphericDensity(earth, 0)).toBeCloseTo(earth.rho0, 8);
    expect(atmosphericDensity(earth, earth.scaleHeight)).toBeCloseTo(earth.rho0 / Math.E, 8);
    expect(atmosphericDensity(earth, earth.scaleHeight * Math.LN2)).toBeCloseTo(earth.rho0 / 2, 8);
    const mars = BODIES.mars;
    expect(atmosphericDensity(mars, mars.scaleHeight)).toBeCloseTo(mars.rho0 / Math.E, 8);
    expect(atmosphericDensity(BODIES.moon, 0)).toBe(0);
  });

  it("opposes velocity with the axial quadratic force when tail-first", () => {
    const body = BODIES.earth;
    const vehicle = VEHICLES.ship;
    const speed = 100;
    const drag = aerodynamicDrag({
      body,
      altitude: 0,
      velocity: { x: 0, y: -speed, z: 0 },
      nose: { x: 0, y: 1, z: 0 },
      axialArea: axialArea(vehicle),
      broadsideArea: vehicle.diameter * vehicle.height,
      cdAxial: vehicle.cdAxial,
      cdBroadside: vehicle.cdBroadside,
    });
    const expected = 0.5 * vehicle.cdAxial * body.rho0 * axialArea(vehicle) * speed * speed;
    expect(drag.y).toBeCloseTo(expected, 4);
    expect(drag.x).toBeCloseTo(0, 8);
    expect(drag.z).toBeCloseTo(0, 8);
    const moon = aerodynamicDrag({
      body: BODIES.moon,
      altitude: 0,
      velocity: { x: 0, y: -speed, z: 0 },
      nose: { x: 0, y: 1, z: 0 },
      axialArea: 60,
      broadsideArea: 400,
      cdAxial: 0.5,
      cdBroadside: 1.2,
    });
    expect(moon).toEqual({ x: 0, y: 0, z: 0 });
  });
});

describe("mass depletion", () => {
  it("matches T / (Isp g0) and cuts thrust when the tanks run dry", () => {
    const thrust = 2_000_000;
    const isp = 330;
    const dt = 0.5;
    const flow = massFlowRate(thrust, isp);
    expect(flow).toBeCloseTo(thrust / (isp * G0), 8);
    const full = consumePropellant(10_000, thrust, isp, dt);
    expect(full.thrust).toBe(thrust);
    expect(full.propellant).toBeCloseTo(10_000 - flow * dt, 6);
    const dry = consumePropellant(20, thrust, isp, dt);
    expect(dry.propellant).toBe(0);
    expect(dry.thrust).toBeCloseTo((20 * isp * G0) / dt, 4);
    expect(dry.thrust).toBeLessThan(thrust);
  });
});

describe("landing score", () => {
  const tol = {
    maxAbsVerticalSpeed: 2.5,
    maxHorizontalSpeed: 2,
    maxTiltDeg: 5,
    maxPositionError: 15,
    altitude: 0,
    altitudeBand: 1.5,
  };
  const perfect = {
    verticalSpeed: 0,
    horizontalSpeed: 0,
    tiltDeg: 0,
    positionError: 0,
    baseAltitude: 0,
    crashed: false,
  };

  it("scores an in-tolerance touchdown as a success near 1000", () => {
    const scored = scoreLanding(perfect, tol);
    expect(scored.success).toBe(true);
    expect(scored.score).toBe(1000);
    const soft = scoreLanding({ ...perfect, verticalSpeed: -1, tiltDeg: 1, positionError: 3 }, tol);
    expect(soft.success).toBe(true);
    expect(soft.score).toBeGreaterThan(600);
    expect(soft.score).toBeLessThan(1000);
  });

  it("fails when a tolerance is broken or the impact is hard", () => {
    const fast = scoreLanding({ ...perfect, verticalSpeed: -6 }, tol);
    expect(fast.success).toBe(false);
    expect(fast.reasons).toContain("vertical speed");
    const crash = scoreLanding({ ...perfect, crashed: true, verticalSpeed: -20 }, tol);
    expect(crash.success).toBe(false);
    expect(crash.crashed).toBe(true);
    const missedCatch = scoreLanding(
      { ...perfect, baseAltitude: 40, positionError: 12 },
      { ...tol, altitude: 32, altitudeBand: 3, maxPositionError: 5 },
    );
    expect(missedCatch.success).toBe(false);
    expect(missedCatch.reasons).toEqual(expect.arrayContaining(["altitude", "position"]));
  });
});
