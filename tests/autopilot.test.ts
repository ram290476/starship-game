import { describe, expect, it } from 'vitest';
import { runAutopilotSimulation } from '../src/physics/autopilot';
import type { BodyId, VehicleId } from '../src/types';

const bodies: BodyId[] = ['earth', 'moon', 'mars'];
const vehicles: VehicleId[] = ['starship', 'booster'];

describe('autopilot headless landings', () => {
  for (const vehicle of vehicles) {
    for (const body of bodies) {
      it(`${vehicle} lands on ${body}`, () => {
        const towerCatch = vehicle === 'booster' && body === 'earth';
        const { success, state } = runAutopilotSimulation(vehicle, body, towerCatch);
        expect(state.crashed, `crashed at t=${state.time.toFixed(1)} y=${state.position.y.toFixed(1)}`).toBe(
          false,
        );
        expect(success, `landed=${state.landed} alt=${state.position.y}`).toBe(true);
      });
    }
  }
});