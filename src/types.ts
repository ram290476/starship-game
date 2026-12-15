export type VehicleId = 'starship' | 'booster';
export type BodyId = 'earth' | 'moon' | 'mars';
export type SiteId = 'starbase' | 'ksc39a' | 'slc37' | 'illinois';

export interface Vec3 {
  x: number;
  y: number;
  z: number;
}

export interface SimState {
  position: Vec3;
  velocity: Vec3;
  /** Pitch (rad), roll (rad) — simplified 2-D attitude in landing plane */
  pitch: number;
  roll: number;
  angularVelocity: { pitch: number; roll: number };
  propellantKg: number;
  landed: boolean;
  crashed: boolean;
  time: number;
}

export interface SimControls {
  throttle: number;
  gimbalPitch: number;
  rcsPitch: number;
  rcsRoll: number;
}

export interface LandingResult {
  success: boolean;
  score: number;
  reasons: string[];
}

export interface ScenarioConfig {
  vehicle: VehicleId;
  site: SiteId;
  pad: string;
  destination: BodyId;
  autopilot: boolean;
}