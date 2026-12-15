import type { BodyId, SiteId, VehicleId } from '../types';

export interface PadDef {
  id: string;
  label: string;
  x: number;
  z: number;
  hasTowerCatch: boolean;
}

export interface SiteDef {
  id: SiteId;
  name: string;
  fictional?: boolean;
  body: BodyId;
  pads: PadDef[];
  description: string;
}

export const SITES: Record<SiteId, SiteDef> = {
  starbase: {
    id: 'starbase',
    name: 'Starbase, Texas',
    body: 'earth',
    description: 'Orbital launch mount, tank farm, build site, and chopstick towers.',
    pads: [
      { id: 'A', label: 'OLM Pad A', x: 0, z: 0, hasTowerCatch: true },
      { id: 'B', label: 'Sanchez Site B', x: 180, z: -120, hasTowerCatch: false },
      { id: 'C', label: 'Massey Test C', x: -140, z: 90, hasTowerCatch: false },
    ],
  },
  ksc39a: {
    id: 'ksc39a',
    name: 'KSC LC-39A',
    body: 'earth',
    description: 'Kennedy Space Center LC-39A — Starship launch integration planned.',
    pads: [{ id: 'A', label: 'LC-39A', x: 0, z: 0, hasTowerCatch: false }],
  },
  slc37: {
    id: 'slc37',
    name: 'Cape Canaveral SLC-37',
    body: 'earth',
    description: 'Space Launch Complex 37 — future Starship east-coast capability.',
    pads: [{ id: 'A', label: 'SLC-37', x: 0, z: 0, hasTowerCatch: false }],
  },
  illinois: {
    id: 'illinois',
    name: 'Illinois Plains Spaceport',
    fictional: true,
    body: 'earth',
    description:
      '**Fictional** — no public SpaceX pad complex in Illinois; Louisiana Starbase has 10 planned pads.',
    pads: Array.from({ length: 10 }, (_, i) => ({
      id: String.fromCharCode(65 + i),
      label: `Pad ${String.fromCharCode(65 + i)}`,
      x: (i % 5) * 120 - 240,
      z: Math.floor(i / 5) * 150 - 75,
      hasTowerCatch: i === 0,
    })),
  },
};

export function defaultTowerCatch(vehicle: VehicleId, site: SiteId, padId: string): boolean {
  if (vehicle !== 'booster') return false;
  const siteDef = SITES[site];
  const pad = siteDef.pads.find((p) => p.id === padId);
  return Boolean(pad?.hasTowerCatch);
}

export const DESTINATIONS: { id: BodyId; label: string }[] = [
  { id: 'earth', label: 'Earth return' },
  { id: 'moon', label: 'Moon' },
  { id: 'mars', label: 'Mars' },
];