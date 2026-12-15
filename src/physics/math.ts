export interface Vec3 {
  x: number;
  y: number;
  z: number;
}

export interface Quat {
  w: number;
  x: number;
  y: number;
  z: number;
}

export const V3_ZERO: Vec3 = { x: 0, y: 0, z: 0 };
export const Q_ID: Quat = { w: 1, x: 0, y: 0, z: 0 };

export function clamp(v: number, lo: number, hi: number): number {
  return Math.max(lo, Math.min(hi, v));
}

export function v3(x = 0, y = 0, z = 0): Vec3 {
  return { x, y, z };
}

export function add(a: Vec3, b: Vec3): Vec3 {
  return { x: a.x + b.x, y: a.y + b.y, z: a.z + b.z };
}

export function sub(a: Vec3, b: Vec3): Vec3 {
  return { x: a.x - b.x, y: a.y - b.y, z: a.z - b.z };
}

export function scale(a: Vec3, s: number): Vec3 {
  return { x: a.x * s, y: a.y * s, z: a.z * s };
}

export function dot(a: Vec3, b: Vec3): number {
  return a.x * b.x + a.y * b.y + a.z * b.z;
}

export function cross(a: Vec3, b: Vec3): Vec3 {
  return {
    x: a.y * b.z - a.z * b.y,
    y: a.z * b.x - a.x * b.z,
    z: a.x * b.y - a.y * b.x,
  };
}

export function len(a: Vec3): number {
  return Math.hypot(a.x, a.y, a.z);
}

export function normalize(a: Vec3): Vec3 {
  const l = len(a);
  if (l < 1e-12) return { x: 0, y: 1, z: 0 };
  return scale(a, 1 / l);
}

export function mulQuat(a: Quat, b: Quat): Quat {
  return {
    w: a.w * b.w - a.x * b.x - a.y * b.y - a.z * b.z,
    x: a.w * b.x + a.x * b.w + a.y * b.z - a.z * b.y,
    y: a.w * b.y - a.x * b.z + a.y * b.w + a.z * b.x,
    z: a.w * b.z + a.x * b.y - a.y * b.x + a.z * b.w,
  };
}

export function normalizeQuat(q: Quat): Quat {
  const l = Math.hypot(q.w, q.x, q.y, q.z);
  if (l < 1e-12) return { w: 1, x: 0, y: 0, z: 0 };
  return { w: q.w / l, x: q.x / l, y: q.y / l, z: q.z / l };
}

export function quatAxisAngle(axis: Vec3, angle: number): Quat {
  const n = normalize(axis);
  const h = angle * 0.5;
  const s = Math.sin(h);
  return { w: Math.cos(h), x: n.x * s, y: n.y * s, z: n.z * s };
}

/** Rotate a world-from-body vector. `q` maps body coordinates into world. */
export function rotateVec(q: Quat, v: Vec3): Vec3 {
  const tx = 2 * (q.y * v.z - q.z * v.y);
  const ty = 2 * (q.z * v.x - q.x * v.z);
  const tz = 2 * (q.x * v.y - q.y * v.x);
  return {
    x: v.x + q.w * tx + (q.y * tz - q.z * ty),
    y: v.y + q.w * ty + (q.z * tx - q.x * tz),
    z: v.z + q.w * tz + (q.x * ty - q.y * tx),
  };
}

export function inverseRotateVec(q: Quat, v: Vec3): Vec3 {
  return rotateVec({ w: q.w, x: -q.x, y: -q.y, z: -q.z }, v);
}

/** Integrate a body-frame angular velocity. */
export function integrateQuat(q: Quat, w: Vec3, dt: number): Quat {
  const mag = len(w);
  const angle = mag * dt;
  let dq: Quat;
  if (angle < 1e-8) {
    dq = { w: 1, x: w.x * dt * 0.5, y: w.y * dt * 0.5, z: w.z * dt * 0.5 };
  } else {
    const s = Math.sin(angle * 0.5) / mag;
    dq = { w: Math.cos(angle * 0.5), x: w.x * s, y: w.y * s, z: w.z * s };
  }
  return normalizeQuat(mulQuat(q, dq));
}

export function deg(rad: number): number {
  return (rad * 180) / Math.PI;
}

export function rad(degrees: number): number {
  return (degrees * Math.PI) / 180;
}
