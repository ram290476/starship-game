import { describe, expect, it } from 'vitest';
import { evaluateLanding } from '../src/physics/scoring';

describe('scoring', () => {
  it('accepts nominal landing', () => {
    const r = evaluateLanding(
      {
        verticalSpeedMps: 1,
        horizontalSpeedMps: 1,
        tiltDeg: 2,
        positionErrorM: 3,
      },
      { towerCatch: false },
    );
    expect(r.success).toBe(true);
    expect(r.score).toBeGreaterThan(50);
  });

  it('rejects hard vertical', () => {
    const r = evaluateLanding(
      {
        verticalSpeedMps: 20,
        horizontalSpeedMps: 0,
        tiltDeg: 0,
        positionErrorM: 0,
      },
      { towerCatch: false },
    );
    expect(r.success).toBe(false);
  });
});