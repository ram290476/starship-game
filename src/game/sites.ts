import type { BodyId, VehicleId } from "../data/constants";

export type SiteId = "starbase" | "lc39a" | "slc37" | "illinois";

export interface Pad {
  id: string;
  name: string;
  /** Metres east of the site origin. */
  x: number;
  /** Metres north of the site origin. */
  z: number;
  /** Earth catch tower. Ignored off Earth. */
  tower: boolean;
}

export interface Site {
  id: SiteId;
  name: string;
  short: string;
  fictional: boolean;
  /** Shown in the UI and README. Empty when the site is real. */
  fictionalNote: string;
  coast: boolean;
  /** World +X is seaward when `coast` is set. Shoreline x of the water. */
  shorelineX: number;
  pads: Pad[];
  /** Schematic scenery hints, metres. Not a survey. */
  tankFarm: { x: number; z: number } | null;
  buildSite: { x: number; z: number } | null;
  blurb: string;
}

/**
 * Pad positions are a playable schematic, not a survey.
 * Real sites:
 * - Starbase, Boca Chica, has two orbital pads (Pad 1 / A and Pad 2 / B),
 *   both with catch towers in current public reporting.
 *   https://www.nasaspaceflight.com/2026/01/starship-foundations-2026/
 * - LC-39A at Kennedy Space Center has a Starship tower and chopsticks.
 *   https://www.universetoday.com/articles/spacex-is-now-constructing-the-starship-launch-tower-at-cape-canaveral
 * - SLC-37 at Cape Canaveral Space Force Station: SpaceX said on 1 Dec 2025
 *   it had approval to develop the complex, and public reporting describes two
 *   Starship towers there.
 *   https://www.nasaspaceflight.com/2026/01/starship-foundations-2026/
 * Illinois is fictional. See `ILLINOIS_FINDING`.
 */
export const ILLINOIS_FINDING =
  "No public source found confirms a SpaceX Starship launch site in Illinois, or a 10-pad Illinois plan. Scot Forge in Spring Grove, Illinois, has been described as a Starship/Super Heavy supplier, not a launch site (https://austinio.com/spacex-starbase-cluster.php). A 10-pad figure shows up in reporting on a proposed Starbase Louisiana — five complexes of two pads — which is not Illinois (same article). These 10 pads are a fictional scenario.";

export const SITES: Record<SiteId, Site> = {
  starbase: {
    id: "starbase",
    name: "Starbase, Boca Chica",
    short: "Starbase",
    fictional: false,
    fictionalNote: "",
    coast: true,
    shorelineX: 260,
    pads: [
      { id: "A", name: "Pad A · Pad 1", x: 0, z: 0, tower: true },
      { id: "B", name: "Pad B · Pad 2", x: -480, z: 70, tower: true },
    ],
    tankFarm: { x: -190, z: -150 },
    buildSite: { x: -1250, z: 180 },
    blurb:
      "Orbital launch site at Boca Chica. Two pads with catch towers, a tank farm, and the production site to the west. Layout is compressed so the whole site reads from the pad.",
  },
  lc39a: {
    id: "lc39a",
    name: "KSC LC-39A",
    short: "LC-39A",
    fictional: false,
    fictionalNote: "",
    coast: true,
    shorelineX: 340,
    pads: [{ id: "A", name: "LC-39A", x: 0, z: 0, tower: true }],
    tankFarm: { x: -220, z: -80 },
    buildSite: null,
    blurb:
      "Kennedy Space Center Launch Complex 39A. One Starship pad and catch tower beside the historic Apollo/Shuttle complex. Scenery is a schematic of the Starship pad, not the whole Cape.",
  },
  slc37: {
    id: "slc37",
    name: "Cape Canaveral SLC-37",
    short: "SLC-37",
    fictional: false,
    fictionalNote: "",
    coast: true,
    shorelineX: 400,
    pads: [
      { id: "A", name: "SLC-37A", x: 0, z: 0, tower: true },
      { id: "B", name: "SLC-37B", x: -700, z: 40, tower: true },
    ],
    tankFarm: { x: -280, z: -160 },
    buildSite: null,
    blurb:
      "Cape Canaveral Space Force Station SLC-37. Public plans describe two Starship launch-and-catch towers sharing a tank farm. Pad spacing here is schematic.",
  },
  illinois: {
    id: "illinois",
    name: "Illinois",
    short: "Illinois",
    fictional: true,
    fictionalNote: ILLINOIS_FINDING,
    coast: false,
    shorelineX: 10_000,
    pads: Array.from({ length: 10 }, (_, i) => {
      const col = i % 5;
      const row = Math.floor(i / 5);
      return {
        id: String(i + 1),
        name: `Fictional pad ${i + 1}`,
        x: (col - 2) * 280,
        z: (row - 0.5) * 360,
        tower: false,
      };
    }),
    tankFarm: { x: -860, z: 0 },
    buildSite: { x: -1100, z: 220 },
    blurb:
      "Fictional ten-pad prairie site. There is no confirmed SpaceX Starship launch site in Illinois. Boosters land on the pad here; there is no catch tower.",
  },
};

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

const SITE_ALIASES: Record<string, SiteId> = {
  starbase: "starbase",
  boca: "starbase",
  bocachica: "starbase",
  texas: "starbase",
  lc39a: "lc39a",
  "39a": "lc39a",
  ksc: "lc39a",
  florida: "lc39a",
  slc37: "slc37",
  slc: "slc37",
  cape: "slc37",
  ccsfs: "slc37",
  illinois: "illinois",
  il: "illinois",
};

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
  const site = SITE_ALIASES[(params.get("site") ?? "").toLowerCase().replace(/[\s_-]/g, "")];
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
