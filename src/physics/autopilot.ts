import {
  pitchInertia,
  rollInertia,
  type BodyConstants,
  type VehicleConstants,
} from "../data/constants";
import { gimbalMoment } from "./integrator";
import { kinematics } from "./kinematics";
import {
  clamp,
  cross,
  dot,
  inverseRotateVec,
  len,
  normalize,
  scale,
  type Vec3,
} from "./math";
import { enginePerformance } from "./mass";
import { quatOf, type Control, type State } from "./state";

export interface GuidanceTarget {
  body: BodyConstants;
  vehicle: VehicleConstants;
  targetX: number;
  targetZ: number;
  /** Base altitude to arrive at, m. 0 for a pad, catch-base height for a tower. */
  targetBaseAlt: number;
  catch: boolean;
}

export interface GuidanceCommand {
  control: Control;
  phase: string;
}

/**
 * Suicide-burn guidance plus a rate-command attitude loop.
 * RCS points the nose. Thrust stays off until the nose is near the commanded
 * direction, so a half-finished flip cannot accelerate the wrong way.
 * Below the engine minimum throttle the burn is pulsed.
 */
export class Autopilot {
  private tick = 0;
  /** True only for the opening belly-flop. Never re-latches mid-burn. */
  private flipping: boolean | null = null;

  constructor(private readonly target: GuidanceTarget) {}

  act(state: State): GuidanceCommand {
    this.tick += 1;
    const { body, vehicle } = this.target;
    const mass = vehicle.dryMass + Math.max(0, state.propellant);
    const kin = kinematics(state, vehicle.height);
    const h = kin.baseY - this.target.targetBaseAlt;
    const bx = kin.baseX - this.target.targetX;
    const bz = kin.baseZ - this.target.targetZ;
    const perf = enginePerformance(vehicle.engine, body, Math.max(0, kin.baseY));
    const tPer = perf.thrust;
    const aMax = (vehicle.maxLandingEngines * tPer) / mass;
    const aNetMax = Math.max(0.3, aMax - body.g);
    const vy = state.vy;
    const aPlan = clamp(0.4 * aNetMax, 1.6, 6.5);
    const hStop = vy < 0 ? (vy * vy) / (2 * aPlan) : 0;
    const hIgnite = hStop * 1.15 + 40;
    const tilt = kin.tiltRad;
    const horizSpd = Math.hypot(state.vx, state.vz);

    if (this.flipping === null) this.flipping = tilt > 0.2;
    if (tilt < 0.07) this.flipping = false;

    const catchLanding = this.target.catch;
    let phase = "coast";
    let aNetY = -body.g;
    let aX = 0;
    let aZ = 0;
    let wantThrust = false;

    if (this.flipping && h > 45) {
      phase = "flip";
    } else if (h > hIgnite + 60 && horizSpd > 0.8) {
      phase = "divert";
      aNetY = clamp((Math.min(-6, vy * 0.15) - vy) / 2, -2, 3);
      aX = clamp(-state.vx / 0.7, -6, 6);
      aZ = clamp(-state.vz / 0.7, -6, 6);
      wantThrust = true;
    } else if (h > hIgnite) {
      phase = "coast";
    } else if (h > (catchLanding ? 16 : 24) || Math.abs(vy) > 6) {
      phase = "burn";
      const vDes = -Math.sqrt(2 * aPlan * Math.max(h, 0.4));
      aNetY = clamp(aPlan + (vDes - vy) / 0.45, -1, aNetMax * 0.88);
      const horiz = lateralAccel(bx, bz, state.vx, state.vz, h, catchLanding);
      aX = horiz.x;
      aZ = horiz.z;
      wantThrust = true;
    } else {
      phase = catchLanding ? "catch" : "flare";
      const vDes = catchLanding ? clamp(-0.28 * h, -1, 1.5) : -clamp(0.16 + 0.045 * Math.max(h, 0), 0.22, 1.6);
      aNetY = clamp((vDes - vy) / 0.32, -2.5, aNetMax * 0.85);
      const horiz = lateralAccel(bx, bz, state.vx, state.vz, h, catchLanding);
      aX = horiz.x;
      aZ = horiz.z;
      wantThrust = true;
    }

    const hFull = vy < 0 ? (vy * vy) / (2 * Math.max(0.4, aNetMax * 0.8)) : 0;
    if (vy < -5 && h > 0 && h < hFull * 1.08 && phase !== "flip") {
      phase = phase === "catch" || phase === "flare" ? phase : "burn";
      aNetY = Math.max(aNetY, Math.min(aPlan * 1.3, aNetMax * 0.8));
      wantThrust = true;
    }

    // Hold the body upright and steer with the gimbals. Gimbal is algebraic, so
    // horizontal accel does not wait for the airframe to rotate (that lag was
    // pumping the sideways speed).
    const desiredUp: Vec3 = { x: 0, y: 1, z: 0 };
    let engines = 0;
    let throttle = 0;
    let gimbalX = 0;
    let gimbalZ = 0;

    if (wantThrust && dot({ x: kin.noseX, y: kin.noseY, z: kin.noseZ }, desiredUp) > Math.cos(0.35)) {
      const aTy = Math.max(0, aNetY + body.g);
      const picked = this.pickThrottle(aTy * mass, tPer, vehicle);
      engines = picked.engines;
      throttle = picked.throttle;
      const tActual = engines * throttle * tPer;
      if (tActual > 200) {
        const aVert = Math.max(0.4, tActual / mass);
        const sinLim = (0.72 * vehicle.rcsTorque) / (tActual * (vehicle.height / 2));
        const gAllow = Math.min(vehicle.maxGimbal, Math.asin(clamp(sinLim, 0, 0.99)));
        const aCap = aVert * Math.sin(gAllow);
        const mag = Math.hypot(aX, aZ);
        const s = mag > aCap && mag > 0 ? aCap / mag : 1;
        const dirW = normalize({ x: aX * s, y: aVert, z: aZ * s });
        const dirB = inverseRotateVec(quatOf(state), dirW);
        gimbalX = Math.asin(clamp(dirB.z, -1, 1));
        gimbalZ = Math.atan2(-dirB.x, Math.max(0.2, dirB.y));
        const gMag = Math.hypot(gimbalX, gimbalZ);
        if (gMag > gAllow) {
          gimbalX *= gAllow / gMag;
          gimbalZ *= gAllow / gMag;
        }
      }
    }

    const nose: Vec3 = { x: kin.noseX, y: kin.noseY, z: kin.noseZ };
    const pd = this.rcsTorque(state, nose, desiredUp, mass);
    const moment = gimbalMoment(vehicle.height, engines * throttle * tPer, gimbalX, gimbalZ);
    const lim = vehicle.rcsTorque;
    const rcs = {
      x: clamp(pd.x - moment.x, -lim, lim),
      y: clamp(pd.y - moment.y, -lim, lim),
      z: clamp(pd.z - moment.z, -lim, lim),
    };
    return {
      phase,
      control: {
        engines,
        throttle,
        gimbalX,
        gimbalZ,
        rcsX: rcs.x,
        rcsY: rcs.y,
        rcsZ: rcs.z,
      },
    };
  }

  private pickThrottle(
    desiredThrust: number,
    thrustPerEngine: number,
    vehicle: VehicleConstants,
  ): { engines: number; throttle: number } {
    if (desiredThrust <= 50) return { engines: 0, throttle: 0 };
    let n = 1;
    while (n < vehicle.maxLandingEngines && n * thrustPerEngine < desiredThrust) n += 1;
    const full = n * thrustPerEngine;
    const minT = vehicle.minThrottle * full;
    if (desiredThrust >= minT) {
      return { engines: n, throttle: clamp(desiredThrust / full, vehicle.minThrottle, 1) };
    }
    const duty = desiredThrust / minT;
    const period = 8;
    const onSteps = Math.max(1, Math.round(clamp(duty, 0, 1) * period));
    const on = this.tick % period < onSteps;
    if (!on) return { engines: 0, throttle: 0 };
    return { engines: 1, throttle: vehicle.minThrottle };
  }

  /** Rate-command PD. Tracks a limited angular rate along the error axis. */
  private rcsTorque(state: State, nose: Vec3, desiredUp: Vec3, mass: number): Vec3 {
    const vehicle = this.target.vehicle;
    const errB = inverseRotateVec(quatOf(state), rotationVector(nose, desiredUp));
    const angle = len(errB);
    const axis = angle > 1e-6 ? scale(errB, 1 / angle) : { x: 0, y: 0, z: 0 };
    const rateMag = Math.min(angle > 0.35 ? 0.85 : 0.5, angle * 2.6);
    const wCmd = scale(axis, rateMag);
    const wErr = {
      x: wCmd.x - state.wx,
      y: wCmd.y - state.wy,
      z: wCmd.z - state.wz,
    };
    const iPitch = pitchInertia(vehicle, mass);
    const iRoll = rollInertia(vehicle, mass);
    const maxAlpha = (0.95 * vehicle.rcsTorque) / iPitch;
    let alpha = scale(wErr, 5.5);
    // Nose-up error does not see yaw. Damp it so the body axes stay put.
    alpha.y = -4.5 * state.wy;
    const aLen = len(alpha);
    if (aLen > maxAlpha) alpha = scale(alpha, maxAlpha / aLen);
    return {
      x: alpha.x * iPitch,
      y: alpha.y * iRoll,
      z: alpha.z * iPitch,
    };
  }
}

/**
 * Horizontal accel that tracks a speed-limited crawl toward the pad.
 * The speed cap shrinks near the surface so touchdown is inside tolerance.
 */
function lateralAccel(
  bx: number,
  bz: number,
  vx: number,
  vz: number,
  h: number,
  catchLanding: boolean,
): Vec3 {
  const vMax = catchLanding
    ? h < 22
      ? 0.4
      : h < 90
        ? 2.2
        : 5
    : h < 28
      ? 0.65
      : h < 90
        ? 3
        : h < 280
          ? 7
          : 9;
  const vDesX = clamp(-bx / 4.5, -vMax, vMax);
  const vDesZ = clamp(-bz / 4.5, -vMax, vMax);
  return {
    x: clamp((vDesX - vx) / 1.1, -4, 4),
    y: 0,
    z: clamp((vDesZ - vz) / 1.1, -4, 4),
  };
}

function rotationVector(from: Vec3, to: Vec3): Vec3 {
  const c = cross(from, to);
  const s = len(c);
  const d = clamp(dot(from, to), -1, 1);
  const angle = Math.atan2(s, d);
  if (s < 1e-8) {
    if (d > 0) return { x: 0, y: 0, z: 0 };
    const axis = Math.abs(from.y) < 0.85 ? cross(from, { x: 0, y: 1, z: 0 }) : cross(from, { x: 1, y: 0, z: 0 });
    return scale(normalize(axis), Math.PI);
  }
  return scale(c, angle / s);
}
