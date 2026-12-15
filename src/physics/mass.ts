import { ISP_SEA_LEVEL } from './constants';
import type { VehicleId } from '../types';
import { STARSHIP, BOOSTER } from './constants';

const G0 = 9.80665;

export function vehicleConfig(vehicle: VehicleId) {
  return vehicle === 'starship' ? STARSHIP : BOOSTER;
}

export function totalMassKg(vehicle: VehicleId, propellantKg: number): number {
  const cfg = vehicleConfig(vehicle);
  return cfg.dryMassKg + Math.max(0, propellantKg);
}

/** Propellant consumption rate (kg/s) from thrust (N) and Isp. */
export function propellantFlowKgPerS(thrustN: number): number {
  if (thrustN <= 0) return 0;
  return thrustN / (ISP_SEA_LEVEL * G0);
}

export function thrustFromThrottle(vehicle: VehicleId, throttle: number): number {
  const cfg = vehicleConfig(vehicle);
  if (throttle <= 0.001) return 0;
  const t = Math.max(cfg.minThrottle, Math.min(cfg.maxThrottle, throttle));
  return cfg.maxThrustN * t;
}