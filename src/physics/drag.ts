import type { BodyConstants } from "../data/constants";
import { len, scale, type Vec3 } from "./math";

/** Exponential atmosphere. Returns 0 for airless bodies and below the formula for h>=0. */
export function atmosphericDensity(body: BodyConstants, altitudeM: number): number {
  if (!body.atmosphere || body.rho0 <= 0 || body.scaleHeight <= 0) return 0;
  const h = Math.max(0, altitudeM);
  return body.rho0 * Math.exp(-h / body.scaleHeight);
}

export interface DragInput {
  body: BodyConstants;
  altitude: number;
  velocity: Vec3;
  /** Unit nose axis in world coordinates. */
  nose: Vec3;
  axialArea: number;
  broadsideArea: number;
  cdAxial: number;
  cdBroadside: number;
}

/**
 * Quadratic drag. The reference area and Cd blend between axial and broadside
 * by the angle between the nose and the velocity. Force opposes velocity.
 * No aerodynamic moment: flaps are not modeled (see README).
 */
export function aerodynamicDrag(input: DragInput): Vec3 {
  const speed = len(input.velocity);
  if (speed < 1e-6) return { x: 0, y: 0, z: 0 };
  const rho = atmosphericDensity(input.body, input.altitude);
  if (rho <= 0) return { x: 0, y: 0, z: 0 };
  const vHat = scale(input.velocity, 1 / speed);
  const cosA = Math.max(-1, Math.min(1, input.nose.x * vHat.x + input.nose.y * vHat.y + input.nose.z * vHat.z));
  const axial = Math.abs(cosA);
  const broad = Math.sqrt(Math.max(0, 1 - cosA * cosA));
  const area = input.axialArea * axial + input.broadsideArea * broad;
  const cd = input.cdAxial * axial + input.cdBroadside * broad;
  const mag = 0.5 * cd * rho * area * speed * speed;
  return scale(vHat, -mag);
}
