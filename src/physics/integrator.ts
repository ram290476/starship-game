import {
  axialArea,
  broadsideArea,
  pitchInertia,
  rollInertia,
  type BodyConstants,
  type VehicleConstants,
} from "../data/constants";
import { aerodynamicDrag } from "./drag";
import {
  add,
  clamp,
  cross,
  integrateQuat,
  rotateVec,
  scale,
  type Vec3,
} from "./math";
import { consumePropellant, enginePerformance } from "./mass";
import { ZERO_CONTROL, omegaOf, posOf, quatOf, velOf, type Control, type State } from "./state";

export interface StepEnv {
  body: BodyConstants;
  vehicle: VehicleConstants;
}

/** Moment about the CG from a gimbaled engine at the base. */
export function gimbalMoment(height: number, thrust: number, gimbalX: number, gimbalZ: number): Vec3 {
  const dir = thrustBodyDirection(gimbalX, gimbalZ);
  const force = scale(dir, thrust);
  return cross({ x: 0, y: -height / 2, z: 0 }, force);
}

/** Unit thrust direction in the body frame. +Y is through the nose when gimbal is zero. */
export function thrustBodyDirection(gimbalX: number, gimbalZ: number): Vec3 {
  const cx = Math.cos(gimbalX);
  const sx = Math.sin(gimbalX);
  const cz = Math.cos(gimbalZ);
  const sz = Math.sin(gimbalZ);
  return {
    x: -cx * sz,
    y: cx * cz,
    z: sx,
  };
}

/**
 * One fixed-step rigid-body update. Semi-implicit Euler on translation and
 * angular velocity, exponential map on the quaternion. Does not handle the
 * ground; the scenario runner does.
 */
export function stepVehicle(state: State, control: Control, env: StepEnv, dt: number): State {
  const { body, vehicle } = env;
  const mass = vehicle.dryMass + Math.max(0, state.propellant);
  const q = quatOf(state);
  const nose = rotateVec(q, { x: 0, y: 1, z: 0 });
  const altitude = state.py;

  const perf = enginePerformance(vehicle.engine, body, Math.max(0, altitude));
  let engines = Math.max(0, Math.min(vehicle.maxLandingEngines, Math.round(control.engines)));
  let throttle = clamp(control.throttle, 0, 1);
  if (throttle < vehicle.minThrottle) {
    throttle = 0;
    engines = 0;
  }
  let thrust = engines * throttle * perf.thrust;
  const burned = consumePropellant(state.propellant, thrust, perf.isp, dt);
  thrust = burned.thrust;

  const gimbalX = clamp(control.gimbalX, -vehicle.maxGimbal, vehicle.maxGimbal);
  const gimbalZ = clamp(control.gimbalZ, -vehicle.maxGimbal, vehicle.maxGimbal);
  const dirB = thrustBodyDirection(gimbalX, gimbalZ);
  const forceB = scale(dirB, thrust);
  const forceW = rotateVec(q, forceB);

  const dragW = aerodynamicDrag({
    body,
    altitude,
    velocity: velOf(state),
    nose,
    axialArea: axialArea(vehicle),
    broadsideArea: broadsideArea(vehicle),
    cdAxial: vehicle.cdAxial,
    cdBroadside: vehicle.cdBroadside,
  });
  const gravity: Vec3 = { x: 0, y: -mass * body.g, z: 0 };
  const accel = scale(add(add(forceW, dragW), gravity), 1 / mass);

  // Engines sit L/2 below the CG. Gimbaled thrust about that point makes a moment.
  const rEngine: Vec3 = { x: 0, y: -vehicle.height / 2, z: 0 };
  const gimbalTorque = cross(rEngine, forceB);
  const rcs: Vec3 = {
    x: clamp(control.rcsX, -vehicle.rcsTorque, vehicle.rcsTorque),
    y: clamp(control.rcsY, -vehicle.rcsTorque, vehicle.rcsTorque),
    z: clamp(control.rcsZ, -vehicle.rcsTorque, vehicle.rcsTorque),
  };
  const torque = add(gimbalTorque, rcs);
  const iPitch = pitchInertia(vehicle, mass);
  const iRoll = rollInertia(vehicle, mass);
  const alpha: Vec3 = {
    x: torque.x / iPitch,
    y: torque.y / iRoll,
    z: torque.z / iPitch,
  };

  const vx = state.vx + accel.x * dt;
  const vy = state.vy + accel.y * dt;
  const vz = state.vz + accel.z * dt;
  const wx = state.wx + alpha.x * dt;
  const wy = state.wy + alpha.y * dt;
  const wz = state.wz + alpha.z * dt;
  const nq = integrateQuat(q, { x: wx, y: wy, z: wz }, dt);

  return {
    px: state.px + vx * dt,
    py: state.py + vy * dt,
    pz: state.pz + vz * dt,
    vx,
    vy,
    vz,
    qw: nq.w,
    qx: nq.x,
    qy: nq.y,
    qz: nq.z,
    wx,
    wy,
    wz,
    propellant: burned.propellant,
  };
}

export function coast(state: State, env: StepEnv, dt: number): State {
  return stepVehicle(state, ZERO_CONTROL, env, dt);
}

export function position(state: State): Vec3 {
  return posOf(state);
}

export function bodyRates(state: State): Vec3 {
  return omegaOf(state);
}
