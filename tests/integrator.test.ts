import { describe, expect, it } from 'vitest';
import { createInitialState, physicsStep } from '../src/physics/integrator';
import { DT } from '../src/physics/constants';

describe('integrator', () => {
  it('falls under gravity with zero thrust', () => {
    let state = createInitialState('moon', 'starship');
    const ctx = {
      body: 'moon' as const,
      vehicle: 'starship' as const,
      targetX: 0,
      targetZ: 0,
      groundY: 0,
      towerCatch: false,
    };
    const y0 = state.position.y;
    for (let i = 0; i < 60; i++) {
      ({ state } = physicsStep(
        state,
        { throttle: 0, gimbalPitch: 0, rcsPitch: 0, rcsRoll: 0 },
        ctx,
      ));
    }
    expect(state.position.y).toBeLessThan(y0);
    expect(state.time).toBeCloseTo(60 * DT, 5);
  });
});