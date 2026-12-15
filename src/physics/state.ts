import type { Quat, Vec3 } from "./math";

/** CG position, world velocity, body-to-world quaternion, body angular velocity. */
export interface State {
  px: number;
  py: number;
  pz: number;
  vx: number;
  vy: number;
  vz: number;
  qw: number;
  qx: number;
  qy: number;
  qz: number;
  /** Body-frame rad/s. */
  wx: number;
  wy: number;
  wz: number;
  /** Remaining propellant, kg. */
  propellant: number;
}

export interface Control {
  /** How many landing engines are lit. */
  engines: number;
  /** Throttle of each lit engine, 0..1. Below min throttle the plant shuts down. */
  throttle: number;
  /** Gimbal, radians. See `thrustBodyDirection`. */
  gimbalX: number;
  gimbalZ: number;
  /** RCS torque command, body N·m. Clamped to the vehicle limit. */
  rcsX: number;
  rcsY: number;
  rcsZ: number;
}

export const ZERO_CONTROL: Control = {
  engines: 0,
  throttle: 0,
  gimbalX: 0,
  gimbalZ: 0,
  rcsX: 0,
  rcsY: 0,
  rcsZ: 0,
};

export function quatOf(state: State): Quat {
  return { w: state.qw, x: state.qx, y: state.qy, z: state.qz };
}

export function velOf(state: State): Vec3 {
  return { x: state.vx, y: state.vy, z: state.vz };
}

export function posOf(state: State): Vec3 {
  return { x: state.px, y: state.py, z: state.pz };
}

export function omegaOf(state: State): Vec3 {
  return { x: state.wx, y: state.wy, z: state.wz };
}
