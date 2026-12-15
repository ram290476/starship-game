import type { BodyId, SimControls, SimState, VehicleId } from '../types';
import {
  DT,
  GRAVITY_BY_BODY,
  INITIAL_ALTITUDE,
  INITIAL_VERTICAL_SPEED,
} from './constants';
import { dragAcceleration } from './drag';
import {
  propellantFlowKgPerS,
  thrustFromThrottle,
  totalMassKg,
  vehicleConfig,
} from './mass';

export interface WorldContext {
  body: BodyId;
  vehicle: VehicleId;
  /** Landing target offset from origin in x/z (m) */
  targetX: number;
  targetZ: number;
  groundY: number;
  /** If true, booster must align with tower arms (tighter scoring) */
  towerCatch: boolean;
}

export function createInitialState(
  body: BodyId,
  vehicle: VehicleId,
  targetX = 0,
  targetZ = 0,
): SimState {
  const cfg = vehicleConfig(vehicle);
  const dx0 = 0.55;
  const dz0 = 0.45;
  const px = targetX + dx0;
  const pz = targetZ + dz0;
  const dist = Math.hypot(dx0, dz0) || 1;
  const closing = 1.8;
  return {
    position: {
      x: px,
      y: INITIAL_ALTITUDE[body],
      z: pz,
    },
    velocity: {
      x: (-dx0 / dist) * closing,
      y: INITIAL_VERTICAL_SPEED[body],
      z: (-dz0 / dist) * closing,
    },
    pitch: 0.02,
    roll: -0.015,
    angularVelocity: { pitch: 0, roll: 0 },
    propellantKg: cfg.propellantKg,
    landed: false,
    crashed: false,
    time: 0,
  };
}

export interface StepResult {
  state: SimState;
  thrustN: number;
  massKg: number;
}

export function physicsStep(
  state: SimState,
  controls: SimControls,
  ctx: WorldContext,
): StepResult {
  if (state.landed || state.crashed) {
    return { state, thrustN: 0, massKg: totalMassKg(ctx.vehicle, state.propellantKg) };
  }

  const cfg = vehicleConfig(ctx.vehicle);
  const g = GRAVITY_BY_BODY[ctx.body];
  const massKg = totalMassKg(ctx.vehicle, state.propellantKg);
  const thrustN = thrustFromThrottle(ctx.vehicle, controls.throttle);

  const flow = propellantFlowKgPerS(thrustN);
  let prop = state.propellantKg - flow * DT;
  if (prop < 0) {
    prop = 0;
  }

  const thrustAccel = thrustN / Math.max(massKg, 1);
  const gimbal = Math.max(-cfg.gimbalMaxRad, Math.min(cfg.gimbalMaxRad, controls.gimbalPitch));

  // game assumption — landing modeled primarily in the vertical/longitudinal plane
  const thrustDirY = Math.cos(state.pitch + gimbal);
  const thrustDirX = Math.sin(state.pitch + gimbal);
  const thrustDirZ =
    Math.sin(state.roll) * (ctx.vehicle === 'booster' ? 0.5 : 0.35);

  const norm = Math.hypot(thrustDirX, thrustDirY, thrustDirZ) || 1;

  const drag = dragAcceleration(
    ctx.body,
    state.position.y - ctx.groundY,
    state.velocity,
    massKg,
  );
  const ax2 = (thrustDirX / norm) * thrustAccel + drag.x;
  const ay2 = (thrustDirY / norm) * thrustAccel - g + drag.y;
  const az2 = (thrustDirZ / norm) * thrustAccel + drag.z;

  const velocity = {
    x: state.velocity.x + ax2 * DT,
    y: state.velocity.y + ay2 * DT,
    z: state.velocity.z + az2 * DT,
  };
  const position = {
    x: state.position.x + velocity.x * DT,
    y: state.position.y + velocity.y * DT,
    z: state.position.z + velocity.z * DT,
  };

  const rcsP = Math.max(-1, Math.min(1, controls.rcsPitch)) * cfg.rcsTorqueNm;
  const rcsR = Math.max(-1, Math.min(1, controls.rcsRoll)) * cfg.rcsTorqueNm;
  const angAccPitch = rcsP / cfg.inertiaPitch;
  const angAccRoll = rcsR / cfg.inertiaRoll;
  const avPitch = state.angularVelocity.pitch + angAccPitch * DT;
  const avRoll = state.angularVelocity.roll + angAccRoll * DT;
  const pitch = state.pitch + avPitch * DT;
  const roll = state.roll + avRoll * DT;

  let landed = false;
  let crashed = false;
  const alt = position.y - ctx.groundY;
  if (alt <= 0) {
    position.y = ctx.groundY;
    const impactV = Math.abs(velocity.y);
    const tilt = Math.sqrt(pitch * pitch + roll * roll);
    if (impactV > 12 || tilt > 0.35) {
      crashed = true;
    } else {
      landed = true;
      velocity.x = 0;
      velocity.y = 0;
      velocity.z = 0;
    }
  }

  const next: SimState = {
    position,
    velocity,
    pitch,
    roll,
    angularVelocity: { pitch: avPitch, roll: avRoll },
    propellantKg: prop,
    landed,
    crashed,
    time: state.time + DT,
  };

  return { state: next, thrustN, massKg };
}