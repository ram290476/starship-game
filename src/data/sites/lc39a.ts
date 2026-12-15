import { defineSite } from "../siteTypes";

const OSM = "https://www.openstreetmap.org";
const WIKI = "https://en.wikipedia.org/wiki/Kennedy_Space_Center_Launch_Complex_39A";

/** Kennedy Space Center LC-39A, Starship pad. OSM centroids (© OpenStreetMap contributors, ODbL). */
export default defineSite({
  id: "lc39a",
  order: 1,
  name: "KSC LC-39A",
  short: "LC-39A",
  aliases: ["39a", "ksc", "ksc39a", "florida"],
  fictional: false,
  fictionalNote: "",
  origin: { lat: 28.6082721, lon: -80.6008052, source: `${OSM}/relation/22914454` },
  coast: true,
  // game assumption: schematic shoreline.
  shorelineX: 340,
  pads: [
    {
      id: "A",
      name: "LC-39A Starship pad",
      position: { lat: 28.6082721, lon: -80.6008052, source: `${OSM}/relation/22914454` },
      tower: {
        position: { lat: 28.6082446, lon: -80.6011484, source: `${OSM}/way/1445875980` },
        heightM: 144.5,
        heightSource: `${OSM}/way/1445875980 (height tag)`,
      },
      status: "Starship pad built to a configuration equivalent to Starbase Pad B; tower ready for pre-flight testing (Nov 16, 2026)",
      statusSource: WIKI,
    },
  ],
  tankFarm: { x: -220, z: 80, note: "Position not taken from a public map (game assumption)" },
  buildSite: null,
  blurb:
    "Kennedy Space Center Launch Complex 39A. One Starship pad with a catch tower beside the Falcon pad. Scenery is a schematic of the Starship pad, not the whole Cape.",
  sources: [WIKI, "https://www.spacex.com/sites"],
});
