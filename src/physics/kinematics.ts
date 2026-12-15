import { clamp, cross, rotateVec } from "./math";
import { omegaOf, quatOf, type State } from "./state";

export interface Kinematics {
  noseX: number;
  noseY: number;
  noseZ: number;
  baseX: number;
  baseY: number;
  baseZ: number;
  bvx: number;
  bvy: number;
  bvz: number;
  tiltRad: number;
}

/** Nose axis, engine-base point, and base-point velocity for a vehicle of `length` metres. */
export function kinematics(state: State, length: number): Kinematics {
  const q = quatOf(state);
  const nose = rotateVec(q, { x: 0, y: 1, z: 0 });
  const half = length / 2;
  const omegaW = rotateVec(q, omegaOf(state));
  const r = { x: -nose.x * half, y: -nose.y * half, z: -nose.z * half };
  const spin = cross(omegaW, r);
  return {
    noseX: nose.x,
    noseY: nose.y,
    noseZ: nose.z,
    baseX: state.px + r.x,
    baseY: state.py + r.y,
    baseZ: state.pz + r.z,
    bvx: state.vx + spin.x,
    bvy: state.vy + spin.y,
    bvz: state.vz + spin.z,
    tiltRad: Math.acos(clamp(nose.y, -1, 1)),
  };
}
