import { describe, expect, it } from 'vitest';
import { propellantFlowKgPerS, totalMassKg, thrustFromThrottle } from '../src/physics/mass';

describe('mass depletion', () => {
  it('total mass includes propellant', () => {
    expect(totalMassKg('starship', 0)).toBeLessThan(totalMassKg('starship', 10_000));
  });

  it('flow increases with thrust', () => {
    const low = propellantFlowKgPerS(1e6);
    const high = propellantFlowKgPerS(5e6);
    expect(high).toBeGreaterThan(low);
  });

  it('throttle clamps', () => {
    expect(thrustFromThrottle('starship', 0)).toBe(0);
    const t = thrustFromThrottle('starship', 0.5);
    expect(t).toBeGreaterThan(0);
  });
});