/**
 * Types for launch-site data files in `src/data/sites/`.
 *
 * To add a site, drop one file in `src/data/sites/` that default-exports
 * `defineSite({...})`. The registry in `src/game/sites.ts` picks it up with
 * `import.meta.glob`; nothing else needs editing.
 */

/** A WGS84 position with the page it came from. */
export interface LatLon {
  lat: number;
  lon: number;
  source: string;
}

/** A position with no public coordinates. Metres in the local frame, labelled as a game assumption. */
export interface Schematic {
  /** Metres east. */
  x: number;
  /** Metres south (three.js -Z is north). */
  z: number;
  /** Why this is schematic. Shown in docs, kept next to the number. */
  note: string;
}

export type Position = LatLon | Schematic;

export interface TowerDef {
  /** Absolute tower position, or an offset from the pad (Schematic, metres). */
  position: Position;
  heightM: number;
  heightSource: string;
}

export interface PadDef {
  id: string;
  name: string;
  /** Launch mount position. A Schematic pad is relative to the site origin. */
  position: Position;
  /** Catch tower with chopsticks. `null` = no tower; Super Heavy lands on the pad. */
  tower: TowerDef | null;
  /** Set when a public source says this tower can catch the Starship upper stage. */
  shipCatchSource?: string;
  /** Build status in public reporting. */
  status: string;
  statusSource: string;
}

export interface SiteDef {
  id: string;
  /** Sort order in the setup screen. */
  order: number;
  name: string;
  short: string;
  /** Extra spellings accepted by the `?site=` query parameter. */
  aliases: string[];
  fictional: boolean;
  /** Shown in the UI and README. Empty when the site is real. */
  fictionalNote: string;
  /** Local-frame origin. `null` for fictional sites (all positions are Schematic). */
  origin: LatLon | null;
  coast: boolean;
  /** World +X is seaward when `coast` is set. Shoreline x of the water, metres (schematic). */
  shorelineX: number;
  pads: PadDef[];
  tankFarm: Position | null;
  /** Production site. Always schematic: real distances (km) are compressed so it reads from the pad. */
  buildSite: Schematic | null;
  blurb: string;
  sources: string[];
}

export function defineSite(site: SiteDef): SiteDef {
  return site;
}

export function isLatLon(p: Position): p is LatLon {
  return "lat" in p;
}

/** Mean Earth radius, 6371.0 km. https://nssdc.gsfc.nasa.gov/planetary/factsheet/earthfact.html */
const EARTH_RADIUS_M = 6_371_000;

/** Equirectangular projection around `origin`: x east, z south, metres. Good to well under 1 m over a few km. */
export function toLocal(origin: LatLon, p: LatLon): { x: number; z: number } {
  const rad = Math.PI / 180;
  const x = (p.lon - origin.lon) * rad * Math.cos(origin.lat * rad) * EARTH_RADIUS_M;
  const north = (p.lat - origin.lat) * rad * EARTH_RADIUS_M;
  return { x, z: -north };
}
