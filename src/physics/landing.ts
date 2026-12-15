import type { LandingTolerances } from "../data/constants";

export interface LandingSample {
  /** Signed vertical speed of the base, m/s. Negative is downward. */
  verticalSpeed: number;
  horizontalSpeed: number;
  tiltDeg: number;
  positionError: number;
  baseAltitude: number;
  crashed: boolean;
}

export interface LandingScore {
  success: boolean;
  /** 0–1000. A success is the mean of the per-axis margins, times 1000. */
  score: number;
  crashed: boolean;
  reasons: string[];
  ratios: {
    vertical: number;
    horizontal: number;
    tilt: number;
    position: number;
    altitude: number;
  };
}

function quality(ratio: number): number {
  return Math.max(0, Math.min(1, 1 - ratio));
}

/**
 * Score a touchdown or a catch sample against a tolerance window.
 * Success requires every ratio ≤ 1 and no hard-impact flag.
 */
export function scoreLanding(sample: LandingSample, tol: LandingTolerances): LandingScore {
  const ratios = {
    vertical: Math.abs(sample.verticalSpeed) / tol.maxAbsVerticalSpeed,
    horizontal: sample.horizontalSpeed / tol.maxHorizontalSpeed,
    tilt: sample.tiltDeg / tol.maxTiltDeg,
    position: sample.positionError / tol.maxPositionError,
    altitude: Math.abs(sample.baseAltitude - tol.altitude) / tol.altitudeBand,
  };
  const reasons: string[] = [];
  if (sample.crashed) reasons.push("hard impact");
  if (ratios.vertical > 1) reasons.push("vertical speed");
  if (ratios.horizontal > 1) reasons.push("horizontal speed");
  if (ratios.tilt > 1) reasons.push("tilt");
  if (ratios.position > 1) reasons.push("position");
  if (ratios.altitude > 1) reasons.push("altitude");
  const mean =
    (quality(ratios.vertical) +
      quality(ratios.horizontal) +
      quality(ratios.tilt) +
      quality(ratios.position) +
      quality(ratios.altitude)) /
    5;
  const success = reasons.length === 0;
  const score = success ? Math.round(1000 * mean) : Math.round(250 * mean);
  return { success, score, crashed: sample.crashed, reasons, ratios };
}
