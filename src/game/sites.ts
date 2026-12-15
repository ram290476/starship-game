import type { BodyId, VehicleId } from "../data/constants";
import { isLatLon, toLocal, type Position, type SiteDef } from "../data/siteTypes";

/** Site ids come from the data files in src/data/sites/. */
export type SiteId = string;

/** A pad resolved into the local frame (x east, z south, metres from the site origin). */
export interface Pad {
  id: string;
  name: string;
  x: number;
  z: number;
  lat: number | null;
  lon: number | null;
  /** Earth catch tower with chopsticks. Ignored off Earth. */
  tower: boolean;
  towerX: number;
  towerZ: number;
  towerHeight: number;
  /** A public source says this tower can catch the Starship upper stage. */
  shipCatch: boolean;
  status: string;
}

export interface Site {
  id: SiteId;
  name: string;
  short: string;
  fictional: boolean;
  fictionalNote: string;
  lat: number | null;
  lon: number | null;
  coast: boolean;
  shorelineX: number;
  pads: Pad[];
  tankFarm: { x: number; z: number } | null;
  buildSite: { x: number; z: number } | null;
  blurb: string;
  sources: string[];
  aliases: string[];
}

/** game assumption: tower sits this far east of a pad whose tower has no public position. */
const DEFAULT_TOWER_OFFSET = { x: 26, z: 0 };
/** Fallback tower height when a tower has none. Starbase Tower 1 OSM height tag: https://www.openstreetmap.org/way/968227813 */
const DEFAULT_TOWER_HEIGHT_M = 143;

function place(def: SiteDef, p: Position): { x: number; z: number } {
  if (!isLatLon(p)) return { x: p.x, z: p.z };
  if (!def.origin) throw new Error(`Site ${def.id} has a lat/lon position but no origin`);
  return toLocal(def.origin, p);
}

export function resolveSite(def: SiteDef): Site {
  const pads: Pad[] = def.pads.map((pd) => {
    const at = place(def, pd.position);
    let towerAt = { x: at.x + DEFAULT_TOWER_OFFSET.x, z: at.z + DEFAULT_TOWER_OFFSET.z };
    if (pd.tower) {
      const tp = pd.tower.position;
      towerAt = isLatLon(tp) ? place(def, tp) : { x: at.x + tp.x, z: at.z + tp.z };
    }
    return {
      id: pd.id,
      name: pd.name,
      x: at.x,
      z: at.z,
      lat: isLatLon(pd.position) ? pd.position.lat : null,
      lon: isLatLon(pd.position) ? pd.position.lon : null,
      tower: pd.tower !== null,
      towerX: towerAt.x,
      towerZ: towerAt.z,
      towerHeight: pd.tower?.heightM ?? DEFAULT_TOWER_HEIGHT_M,
      shipCatch: pd.tower !== null && Boolean(pd.shipCatchSource),
      status: pd.status,
    };
  });
  return {
    id: def.id,
    name: def.name,
    short: def.short,
    fictional: def.fictional,
    fictionalNote: def.fictionalNote,
    lat: def.origin?.lat ?? null,
    lon: def.origin?.lon ?? null,
    coast: def.coast,
    shorelineX: def.shorelineX,
    pads,
    tankFarm: def.tankFarm ? place(def, def.tankFarm) : null,
    buildSite: def.buildSite ? { x: def.buildSite.x, z: def.buildSite.z } : null,
    blurb: def.blurb,
    sources: def.sources,
    aliases: def.aliases,
  };
}

const modules = import.meta.glob<{ default: SiteDef }>("../data/sites/*.ts", { eager: true });
const defs = Object.values(modules)
  .map((m) => m.default)
  .sort((a, b) => a.order - b.order);

/** Every site, keyed by id, in setup-screen order. Add a site by adding one file to src/data/sites/. */
export const SITES: Record<SiteId, Site> = Object.fromEntries(defs.map((d) => [d.id, resolveSite(d)]));

const norm = (s: string) => s.toLowerCase().replace(/[\s_-]/g, "");

export function resolveSiteId(raw: string): SiteId | undefined {
  const key = norm(raw);
  if (!key) return undefined;
  for (const site of Object.values(SITES)) {
    if (norm(site.id) === key || site.aliases.some((a) => norm(a) === key)) return site.id;
  }
  return undefined;
}

export function findPad(site: Site, padId: string): Pad | undefined {
  const key = padId.trim().toUpperCase();
  return site.pads.find((pad) => pad.id.toUpperCase() === key || pad.name.toUpperCase() === key);
}

export interface Selection {
  vehicle: VehicleId;
  site: SiteId;
  pad: string;
  dest: BodyId;
  autopilot: boolean;
}

const VEHICLE_ALIASES: Record<string, VehicleId> = {
  ship: "ship",
  starship: "ship",
  upper: "ship",
  upperstage: "ship",
  booster: "booster",
  superheavy: "booster",
  heavy: "booster",
};

const DEST_ALIASES: Record<string, BodyId> = {
  earth: "earth",
  terra: "earth",
  moon: "moon",
  luna: "moon",
  mars: "mars",
};

export function parseSelection(params: URLSearchParams): Partial<Selection> & { complete: boolean } {
  const vehicle = VEHICLE_ALIASES[(params.get("vehicle") ?? "").toLowerCase().replace(/[\s_-]/g, "")];
  const site = resolveSiteId(params.get("site") ?? "");
  const dest = DEST_ALIASES[(params.get("dest") ?? params.get("destination") ?? "").toLowerCase()];
  const padRaw = params.get("pad");
  const autoRaw = params.get("autopilot");
  const pad = padRaw && site && findPad(SITES[site], padRaw) ? findPad(SITES[site], padRaw)!.id : undefined;
  const autopilot = autoRaw === "1" || autoRaw === "true" || autoRaw === "on";
  const complete = Boolean(vehicle && site && dest && pad);
  return { vehicle, site, pad, dest, autopilot: autoRaw == null ? undefined : autopilot, complete };
}

export function selectionQuery(sel: Selection): string {
  const q = new URLSearchParams({
    vehicle: sel.vehicle,
    site: sel.site,
    pad: sel.pad,
    dest: sel.dest,
    autopilot: sel.autopilot ? "1" : "0",
  });
  return `?${q.toString()}`;
}
