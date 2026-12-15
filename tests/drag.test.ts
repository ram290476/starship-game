import { describe, expect, it } from 'vitest';
import { airDensity, dragAcceleration } from '../src/physics/drag';

describe('drag', () => {
  it('moon has zero density', () => {
    expect(airDensity('moon', 500)).toBe(0);
    const a = dragAcceleration('moon', 500, { x: 100, y: -50, z: 0 }, 1000);
    expect(a.x).toBe(0);
  });

  it('earth drag opposes velocity', () => {
    const a = dragAcceleration('earth', 1000, { x: 50, y: 0, z: 0 }, 50_000);
    expect(a.x).toBeLessThan(0);
    expect(Math.abs(a.y)).toBeLessThan(1e-6);
  });
});