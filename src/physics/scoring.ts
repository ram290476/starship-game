import type { LandingResult } from '../types';
import { LANDING, TOWER_CATCH } from './constants';

export interface LandingMetrics {
  verticalSpeedMps: number;
  horizontalSpeedMps: number;
  tiltDeg: number;
  positionErrorM: number;
}

export function evaluateLanding(
  metrics: LandingMetrics,
  options: { towerCatch: boolean },
): LandingResult {
  const tol = options.towerCatch ? TOWER_CATCH : LANDING;
  const reasons: string[] = [];
  let success = true;

  const vz = Math.abs(metrics.verticalSpeedMps);
  const vh = metrics.horizontalSpeedMps;
  const tilt = Math.abs(metrics.tiltDeg);
  const pos = metrics.positionErrorM;

  if (vz > tol.maxVerticalSpeedMps) {
    success = false;
    reasons.push(`Vertical speed ${vz.toFixed(1)} m/s exceeds ${tol.maxVerticalSpeedMps} m/s`);
  }
  if (vh > tol.maxHorizontalSpeedMps) {
    success = false;
    reasons.push(`Horizontal speed ${vh.toFixed(1)} m/s exceeds ${tol.maxHorizontalSpeedMps} m/s`);
  }
  if (tilt > tol.maxTiltDeg) {
    success = false;
    reasons.push(`Tilt ${tilt.toFixed(1)}° exceeds ${tol.maxTiltDeg}°`);
  }
  if (pos > tol.maxPositionErrorM) {
    success = false;
    reasons.push(`Position error ${pos.toFixed(1)} m exceeds ${tol.maxPositionErrorM} m`);
  }

  let score = 100;
  const idealV = 'idealVerticalSpeedMps' in tol ? tol.idealVerticalSpeedMps : 2;
  score -= Math.max(0, vz - idealV) * 5;
  score -= vh * 3;
  score -= tilt * 2;
  score -= pos * 0.5;
  score = Math.max(0, Math.min(100, Math.round(score)));

  if (!success) score = Math.min(score, 40);
  if (success && reasons.length === 0) reasons.push('Nominal landing');

  return { success, score, reasons };
}

export function deriveTiltDeg(pitch: number, roll: number): number {
  return (Math.sqrt(pitch * pitch + roll * roll) * 180) / Math.PI;
}
