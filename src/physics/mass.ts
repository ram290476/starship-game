import { G0, type BodyConstants, type EngineConstants } from "../data/constants";
import { atmosphericDensity } from "./drag";

/** kg/s of propellant for a given thrust and specific impulse. */
export function massFlowRate(thrustN: number, ispSeconds: number): number {
  if (thrustN <= 0 || ispSeconds <= 0) return 0;
  return thrustN / (ispSeconds * G0);
}

/**
 * Burn propellant for one step. If the tanks cannot supply the commanded
 * thrust, thrust is scaled down so Δm = T / (Isp g0) * dt still holds and
 * the tanks end empty.
 */
export function consumePropellant(
  propellantKg: number,
  thrustN: number,
  ispSeconds: number,
  dt: number,
): { propellant: number; thrust: number } {
  if (thrustN <= 0 || dt <= 0 || propellantKg <= 0) {
    return { propellant: Math.max(0, propellantKg), thrust: propellantKg <= 0 ? 0 : thrustN };
  }
  const want = massFlowRate(thrustN, ispSeconds) * dt;
  if (want <= propellantKg) {
    return { propellant: propellantKg - want, thrust: thrustN };
  }
  const thrust = (propellantKg * ispSeconds * G0) / dt;
  return { propellant: 0, thrust };
}

/**
 * Blend sea-level and vacuum thrust/Isp by how thin the air is.
 * // game assumption: linear in density between the two published endpoints.
 * Airless bodies use the vacuum endpoint.
 */
export function enginePerformance(
  engine: EngineConstants,
  body: BodyConstants,
  altitudeM: number,
): { thrust: number; isp: number } {
  const rho = atmosphericDensity(body, altitudeM);
  const vacFrac = body.atmosphere && body.rho0 > 0 ? Math.max(0, Math.min(1, 1 - rho / body.rho0)) : 1;
  return {
    thrust: engine.thrustSL + (engine.thrustVac - engine.thrustSL) * vacFrac,
    isp: engine.ispSL + (engine.ispVac - engine.ispSL) * vacFrac,
  };
}
