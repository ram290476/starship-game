import { BODIES, FIXED_DT } from "../data/constants";
import { Autopilot } from "../physics/autopilot";
import { kinematics } from "../physics/kinematics";
import { scoreLanding, type LandingSample, type LandingScore } from "../physics/landing";
import { stepVehicle } from "../physics/integrator";
import { deg } from "../physics/math";
import type { State } from "../physics/state";
import type { Scenario } from "./scenario";

export interface TraceRow {
  t: number;
  h: number;
  vy: number;
  horiz: number;
  tilt: number;
  prop: number;
  phase: string;
  engines: number;
}

export interface RunResult {
  success: boolean;
  score: LandingScore;
  time: number;
  state: State;
  phase: string;
  trace: TraceRow[];
  outcome: string;
}

const HARD_IMPACT = 8;

/**
 * Fixed-step autopilot run. Headless: no rendering. Stops on a scored pad
 * contact, a held catch window, a miss, or the time limit.
 */
export function runAutopilot(scenario: Scenario, maxTime = 180): RunResult {
  const body = BODIES[scenario.bodyId];
  const pilot = new Autopilot({
    body,
    vehicle: scenario.vehicle,
    targetX: scenario.targetX,
    targetZ: scenario.targetZ,
    targetBaseAlt: scenario.targetBaseAlt,
    catch: scenario.catch,
  });
  let state = scenario.initial;
  let t = 0;
  let hold = 0;
  let phase = "init";
  const trace: TraceRow[] = [];
  let nextTrace = 0;
  const dt = FIXED_DT;

  const sampleOf = (s: State, crashed: boolean): LandingSample => {
    const kin = kinematics(s, scenario.vehicle.height);
    return {
      verticalSpeed: kin.bvy,
      horizontalSpeed: Math.hypot(kin.bvx, kin.bvz),
      tiltDeg: deg(kin.tiltRad),
      positionError: Math.hypot(kin.baseX - scenario.targetX, kin.baseZ - scenario.targetZ),
      baseAltitude: kin.baseY,
      crashed,
    };
  };

  const finish = (sample: LandingSample, outcome: string): RunResult => ({
    success: scoreLanding(sample, scenario.tolerances).success,
    score: scoreLanding(sample, scenario.tolerances),
    time: t,
    state,
    phase,
    trace,
    outcome,
  });

  while (t < maxTime) {
    const cmd = pilot.act(state);
    phase = cmd.phase;
    state = stepVehicle(state, cmd.control, { body, vehicle: scenario.vehicle }, dt);
    t += dt;
    if (t + 1e-9 >= nextTrace) {
      const kin = kinematics(state, scenario.vehicle.height);
      trace.push({
        t: Math.round(t * 10) / 10,
        h: Math.round(kin.baseY),
        vy: Math.round(kin.bvy * 10) / 10,
        horiz: Math.round(Math.hypot(kin.bvx, kin.bvz) * 10) / 10,
        tilt: Math.round(deg(kin.tiltRad) * 10) / 10,
        prop: Math.round(state.propellant),
        phase,
        engines: cmd.control.engines,
      });
      nextTrace += 4;
    }

    const kin = kinematics(state, scenario.vehicle.height);
    if (scenario.catch) {
      const preview = sampleOf(state, false);
      const scored = scoreLanding(preview, scenario.tolerances);
      if (scored.success) hold += dt;
      else hold = 0;
      if (hold >= 0.45) return finish(preview, "catch");
      if (kin.baseY < scenario.targetBaseAlt - 25) {
        return finish(sampleOf(state, true), "missed the chopsticks");
      }
    } else if (kin.baseY <= 0.15 && kin.bvy <= 0.6) {
      const crashed = kin.bvy < -HARD_IMPACT;
      const sample = sampleOf(state, crashed);
      sample.baseAltitude = Math.max(0, sample.baseAltitude);
      return finish(sample, crashed ? "hard impact" : "touchdown");
    }
  }
  return finish(sampleOf(state, false), "timed out");
}
