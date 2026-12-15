import type { BodyId } from '../types';
import {
  DRAG_COEFFICIENT,
  DRAG_REF_AREA,
  RHO0_EARTH,
  RHO0_MARS,
  SCALE_HEIGHT_EARTH,
  SCALE_HEIGHT_MARS,
} from './constants';

export function airDensity(body: BodyId, altitudeM: number): number {
  const h = Math.max(0, altitudeM);
  if (body === 'moon') return 0;
  if (body === 'earth') {
    return RHO0_EARTH * Math.exp(-h / SCALE_HEIGHT_EARTH);
  }
  return RHO0_MARS * Math.exp(-h / SCALE_HEIGHT_MARS);
}

/** Drag acceleration vector opposing velocity (m/s²). */
export function dragAcceleration(
  body: BodyId,
  altitudeM: number,
  velocity: { x: number; y: number; z: number },
  massKg: number,
): { x: number; y: number; z: number } {
  const rho = airDensity(body, altitudeM);
  if (rho <= 0 || massKg <= 0) return { x: 0, y: 0, z: 0 };

  const speed = Math.hypot(velocity.x, velocity.y, velocity.z);
  if (speed < 1e-6) return { x: 0, y: 0, z: 0 };

  const q = 0.5 * rho * speed * speed;
  const force = q * DRAG_COEFFICIENT * DRAG_REF_AREA;
  const accel = force / massKg;
  return {
    x: (-velocity.x / speed) * accel,
    y: (-velocity.y / speed) * accel,
    z: (-velocity.z / speed) * accel,
  };
}