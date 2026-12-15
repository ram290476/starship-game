import type { LandingResult, ScenarioConfig, SimControls, SimState } from '../types';
import { SITES } from '../data/locations';
import { towerCatchForScenario } from './params';
import { createInitialState, physicsStep, type WorldContext } from '../physics/integrator';
import { autopilotControls } from '../physics/autopilot';
import { deriveTiltDeg, evaluateLanding } from '../physics/scoring';
import { vehicleConfig } from '../physics/mass';
import { DT, MAX_SIM_TIME } from '../physics/constants';

export class LandingSimulator {
  state: SimState;
  ctx: WorldContext;
  config: ScenarioConfig;
  lastThrustN = 0;
  lastMassKg = 0;
  manual: SimControls = { throttle: 0, gimbalPitch: 0, rcsPitch: 0, rcsRoll: 0 };
  landingResult: LandingResult | null = null;

  constructor(config: ScenarioConfig) {
    this.config = config;
    const site = SITES[config.site];
    const pad = site.pads.find((p) => p.id === config.pad) ?? site.pads[0];
    const towerCatch = towerCatchForScenario(config);
    this.ctx = {
      body: config.destination,
      vehicle: config.vehicle,
      targetX: pad.x,
      targetZ: pad.z,
      groundY: 0,
      towerCatch,
    };
    this.state = createInitialState(
      config.destination,
      config.vehicle,
      pad.x,
      pad.z,
    );
  }

  step(): void {
    if (this.landingResult) return;
    if (this.state.time > MAX_SIM_TIME) {
      this.state.crashed = true;
    }
    const controls = this.config.autopilot
      ? autopilotControls(this.state, this.ctx)
      : this.manual;
    const { state, thrustN, massKg } = physicsStep(this.state, controls, this.ctx);
    this.state = state;
    this.lastThrustN = thrustN;
    this.lastMassKg = massKg;
    if (this.state.landed) {
      this.finalizeLanding();
    }
    if (this.state.crashed) {
      this.landingResult = { success: false, score: 0, reasons: ['Hard impact or instability'] };
    }
  }

  finalizeLanding(): void {
    const pad = SITES[this.config.site].pads.find((p) => p.id === this.config.pad)!;
    const metrics = {
      verticalSpeedMps: this.state.velocity.y,
      horizontalSpeedMps: Math.hypot(this.state.velocity.x, this.state.velocity.z),
      tiltDeg: deriveTiltDeg(this.state.pitch, this.state.roll),
      positionErrorM: Math.hypot(
        this.state.position.x - pad.x,
        this.state.position.z - pad.z,
      ),
    };
    this.landingResult = evaluateLanding(metrics, {
      towerCatch: this.ctx.towerCatch,
    });
  }

  getHud() {
    const cfg = vehicleConfig(this.config.vehicle);
    const alt = this.state.position.y - this.ctx.groundY;
    const vVert = this.state.velocity.y;
    const vHoriz = Math.hypot(this.state.velocity.x, this.state.velocity.z);
    const tilt = deriveTiltDeg(this.state.pitch, this.state.roll);
    const propPct = (this.state.propellantKg / cfg.propellantKg) * 100;
    const throttle =
      this.config.autopilot
        ? autopilotControls(this.state, this.ctx).throttle
        : this.manual.throttle;
    const tw = this.lastThrustN / (this.lastMassKg * 9.81);
    return { alt, vVert, vHoriz, tilt, propPct, throttle, tw };
  }

  fixedStepsPerFrame = 2;

  tick(): void {
    for (let i = 0; i < this.fixedStepsPerFrame; i++) {
      this.step();
      if (this.landingResult || this.state.crashed) break;
    }
  }
}

export { DT };