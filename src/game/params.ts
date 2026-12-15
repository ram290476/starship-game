import type { ScenarioConfig, SiteId, VehicleId, BodyId } from '../types';
import { SITES, defaultTowerCatch } from '../data/locations';

export function parseQueryParams(search: string): Partial<ScenarioConfig> {
  const q = new URLSearchParams(search);
  const out: Partial<ScenarioConfig> = {};
  const vehicle = q.get('vehicle');
  if (vehicle === 'starship' || vehicle === 'booster') out.vehicle = vehicle;
  const site = q.get('site') as SiteId | null;
  if (site && SITES[site]) out.site = site;
  const pad = q.get('pad');
  if (pad) out.pad = pad;
  const dest = q.get('dest') as BodyId | null;
  if (dest === 'earth' || dest === 'moon' || dest === 'mars') out.destination = dest;
  if (q.get('autopilot') === '1') out.autopilot = true;
  if (q.get('autopilot') === '0') out.autopilot = false;
  return out;
}

export function randomScenario(): ScenarioConfig {
  const sites = Object.keys(SITES) as SiteId[];
  const site = sites[Math.floor(Math.random() * sites.length)];
  const pads = SITES[site].pads;
  const pad = pads[Math.floor(Math.random() * pads.length)].id;
  const vehicles: VehicleId[] = ['starship', 'booster'];
  const vehicle = vehicles[Math.floor(Math.random() * vehicles.length)];
  const dests: BodyId[] = ['earth', 'moon', 'mars'];
  const destination = dests[Math.floor(Math.random() * dests.length)];
  return {
    vehicle,
    site,
    pad,
    destination,
    autopilot: false,
  };
}

export function resolveScenario(partial: Partial<ScenarioConfig>): ScenarioConfig {
  const base = randomScenario();
  const merged = { ...base, ...partial };
  const siteDef = SITES[merged.site];
  if (!siteDef.pads.some((p) => p.id === merged.pad)) {
    merged.pad = siteDef.pads[0].id;
  }
  return merged;
}

export function towerCatchForScenario(cfg: ScenarioConfig): boolean {
  return defaultTowerCatch(cfg.vehicle, cfg.site, cfg.pad);
}