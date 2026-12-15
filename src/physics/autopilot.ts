import type { BodyId, SimControls, SimState, VehicleId } from '../types';
import { createInitialState, physicsStep, type WorldContext } from './integrator';
import { totalMassKg, vehicleConfig } from './mass';
import { deriveTiltDeg, evaluateLanding } from './scoring';
import { MAX_SIM_TIME, DT, GRAVITY_BY_BODY } from './constants';

function softTargetDescent(alt: number, body: BodyId): number {
  if (alt < 10) return 1.5;
  if (alt < 35) return 3;
  if (alt < 120) return 6;
  if (body === 'moon') return 12;
  if (body === 'mars') return 18;
  return 30;
}

export function autopilotControls(state: SimState, ctx: WorldContext): SimControls {
  const cfg = vehicleConfig(ctx.vehicle);
  const g = GRAVITY_BY_BODY[ctx.body];
  const alt = Math.max(0.5, state.position.y - ctx.groundY);
  const mass = totalMassKg(ctx.vehicle, state.propellantKg);
  const vz = state.velocity.y;
  const descent = Math.max(0, -vz);

  const dx = state.position.x - ctx.targetX;
  const dz = state.position.z - ctx.targetZ;

  const netAccelMin = (cfg.maxThrustN * cfg.minThrottle) / mass - g;
  const burnAlt =
    netAccelMin > 0.2 ? ((descent * descent) / (2 * netAccelMin)) * 1.4 : 0;

  const targetDesc = softTargetDescent(alt, ctx.body);
  let throttle = 0;

  if (vz > 1.5 && alt > 25) {
    throttle = 0;
  } else if (descent > 0.8 && alt <= burnAlt) {
    const aCancel = (descent * descent) / (2 * alt);
    const rateErr = Math.max(0, descent - targetDesc);
    const aCmd = g + aCancel * 1.05 + rateErr * 0.4;
    throttle = (mass * aCmd) / cfg.maxThrustN;
  } else if (alt < 25 && Math.abs(vz) < 2) {
    throttle = (mass * g * 1.01) / cfg.maxThrustN;
  } else if (alt < 70 && descent < 2.5) {
    throttle = (mass * (g - 1.5)) / cfg.maxThrustN;
    if (throttle < cfg.minThrottle) throttle = 0;
  } else if (vz > 0.5 && alt < 40) {
    throttle = (mass * (g + vz * 2)) / cfg.maxThrustN;
  }

  throttle = Math.max(0, Math.min(cfg.maxThrottle, throttle));
  if (throttle > 0 && throttle < cfg.minThrottle) throttle = cfg.minThrottle;

  const altScale = Math.min(2.5, 400 / Math.max(40, alt));
  let steerGain = ctx.vehicle === 'booster' ? 1.55 : 1.1;
  if (ctx.body === 'moon') steerGain *= 1.3;
  const steerX = (-state.velocity.x * 0.2 - dx * 0.11) * altScale * steerGain;
  const steerZ = (-state.velocity.z * 0.22 - dz * 0.12) * altScale * steerGain;
  const horizErr = Math.hypot(dx, dz);
  const tiltRad = Math.sqrt(state.pitch ** 2 + state.roll ** 2);
  let gimbalPitch =
    -state.pitch * 5 -
    state.angularVelocity.pitch * 2.5 +
    steerX * 0.55;

  if (horizErr > 2 && alt < 200 && alt > 20 && tiltRad < 0.12) {
    const lateral = Math.max(
      -cfg.gimbalMaxRad * 0.6,
      Math.min(cfg.gimbalMaxRad * 0.6, (-dx / Math.max(50, alt)) * 1.5),
    );
    const blend = ctx.vehicle === 'booster' ? 0.25 : 0.45;
    gimbalPitch = gimbalPitch * (1 - blend) + lateral * blend;
  }

  gimbalPitch = Math.max(-cfg.gimbalMaxRad, Math.min(cfg.gimbalMaxRad, gimbalPitch));

  const rollCmdGain = ctx.vehicle === 'booster' ? 2 : 1.4;
  const targetRoll = Math.max(
    -0.12,
    Math.min(0.12, (-dz / Math.max(40, alt)) * rollCmdGain),
  );
  let rcsPitch = -state.pitch * 12 - state.angularVelocity.pitch * 5;
  let rcsRoll =
    -state.roll * 14 -
    state.angularVelocity.roll * 6 +
    steerZ * 0.6 +
    (targetRoll - state.roll) * 8;
  if (alt < 60) {
    rcsPitch = -state.pitch * 22 - state.angularVelocity.pitch * 8;
    rcsRoll = -state.roll * 22 - state.angularVelocity.roll * 8;
  }

  if (ctx.towerCatch && alt < 180) {
    gimbalPitch -= dx * 0.1;
    gimbalPitch += steerZ * 0.35;
    const vh = Math.hypot(state.velocity.x, state.velocity.z);
    if (vh > 1.5 && alt < 90) {
      gimbalPitch += steerX * 0.3;
    }
  }

  return {
    throttle,
    gimbalPitch,
    rcsPitch: Math.max(-1, Math.min(1, rcsPitch)),
    rcsRoll: Math.max(-1, Math.min(1, rcsRoll)),
  };
}

export function runAutopilotSimulation(
  vehicle: VehicleId,
  body: BodyId,
  towerCatch: boolean,
  maxSteps = Math.floor(MAX_SIM_TIME / DT),
): { success: boolean; state: SimState } {
  let state = createInitialState(body, vehicle, 0, 0);
  if (towerCatch) {
    state.position.x = 0.35;
    state.position.z = 0.25;
    const d = Math.hypot(state.position.x, state.position.z) || 1;
    state.velocity.x = (-state.position.x / d) * 0.8;
    state.velocity.z = (-state.position.z / d) * 0.8;
  }
  if (vehicle === 'booster' && body === 'moon') {
    state.position.x = 0.28;
    state.position.z = 0.22;
    const d = Math.hypot(state.position.x, state.position.z) || 1;
    state.velocity.x = (-state.position.x / d) * 0.7;
    state.velocity.z = (-state.position.z / d) * 0.7;
  }
  const ctx: WorldContext = {
    body,
    vehicle,
    targetX: 0,
    targetZ: 0,
    groundY: 0,
    towerCatch,
  };

  for (let i = 0; i < maxSteps; i++) {
    const controls = autopilotControls(state, ctx);
    ({ state } = physicsStep(state, controls, ctx));
    if (state.landed || state.crashed) break;
  }

  const metrics = {
    verticalSpeedMps: state.velocity.y,
    horizontalSpeedMps: Math.hypot(state.velocity.x, state.velocity.z),
    tiltDeg: deriveTiltDeg(state.pitch, state.roll),
    positionErrorM: Math.hypot(state.position.x - ctx.targetX, state.position.z - ctx.targetZ),
  };
  const result = evaluateLanding(metrics, { towerCatch });
  return { success: state.landed && result.success, state };
}