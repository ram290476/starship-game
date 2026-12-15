import { defineSite } from "../siteTypes";

const OSM = "https://www.openstreetmap.org";
const WIKI = "https://en.wikipedia.org/wiki/SpaceX_Starbase";

/**
 * Starbase, Boca Chica, Texas. Positions are OpenStreetMap centroids
 * (© OpenStreetMap contributors, ODbL), so treat them as approximate.
 * Origin is the Pad 1 flame trench, which stands in for the Pad 1 mount.
 */
export default defineSite({
  id: "starbase",
  order: 0,
  name: "Starbase, Boca Chica",
  short: "Starbase",
  aliases: ["boca", "bocachica", "texas", "tx"],
  fictional: false,
  fictionalNote: "",
  origin: { lat: 25.9960802, lon: -97.154419, source: `${OSM}/way/1549519359` },
  coast: true,
  // game assumption: schematic shoreline east of the pads.
  shorelineX: 260,
  pads: [
    {
      id: "A",
      name: "Pad A · OLP-1",
      position: { lat: 25.9960802, lon: -97.154419, source: `${OSM}/way/1549519359` },
      tower: {
        position: { lat: 25.9961423, lon: -97.1547385, source: `${OSM}/way/968227813` },
        heightM: 143,
        heightSource: `${OSM}/way/968227813 (height tag)`,
      },
      status: "Decommissioned Oct 2025 for a Block 3 / V3 upgrade; listed as under construction",
      statusSource: WIKI,
    },
    {
      id: "B",
      name: "Pad B · OLP-2",
      position: { lat: 25.9967422, lon: -97.1580566, source: `${OSM}/relation/20300851` },
      tower: {
        position: { lat: 25.9970605, lon: -97.1580701, source: `${OSM}/way/1207227015` },
        heightM: 144.5,
        heightSource: `${OSM}/way/1207227015 (height tag)`,
      },
      // "Currently only OLP-2 is capable of a Starship catch" (Wikipedia). First ship catch: Flight 15, Nov 14, 2026.
      shipCatchSource: WIKI,
      status: "Active; first launch Flight 12 (May 22, 2026)",
      statusSource: WIKI,
    },
  ],
  tankFarm: { lat: 25.9970821, lon: -97.1547039, source: `${OSM}/way/1002874668` },
  // Real Build Site is about 3.4 km WSW of Tower 1 (OSM relation 12405855); compressed here.
  buildSite: { x: -1250, z: -180, note: "Compressed from about 3.4 km so it reads from the pad (game assumption)" },
  blurb:
    "Orbital launch site at Boca Chica. Two pads with chopstick towers about 350 m apart, the shared tank farm north of Pad A, and the production site (compressed) to the west. Only Pad B (OLP-2) can catch the ship.",
  sources: [WIKI, "https://www.spacex.com/vehicles/starship/", `${OSM}/relation/12733792`],
});
