import { defineSite } from "../siteTypes";

const OSM = "https://www.openstreetmap.org";
const WIKI = "https://en.wikipedia.org/wiki/Cape_Canaveral_Space_Launch_Complex_37";

/**
 * Cape Canaveral SLC-37. SpaceX lists "two orbital launch pads at SLC-37" (https://www.spacex.com/sites).
 * Only the SLC-37A tower is in OpenStreetMap; SLC-37B has no public coordinates, so it is schematic.
 */
export default defineSite({
  id: "slc37",
  order: 2,
  name: "Cape Canaveral SLC-37",
  short: "SLC-37",
  aliases: ["slc", "cape", "ccsfs", "37"],
  fictional: false,
  fictionalNote: "",
  origin: { lat: 28.5351387, lon: -80.5679417, source: `${OSM}/way/1533416748` },
  coast: true,
  // game assumption: schematic shoreline.
  shorelineX: 400,
  pads: [
    {
      id: "A",
      name: "SLC-37A",
      position: { x: -26, z: 0, note: "Mount placed next to the mapped SLC-37A tower (game assumption)" },
      tower: {
        position: { lat: 28.5351387, lon: -80.5679417, source: `${OSM}/way/1533416748` },
        heightM: 144.5,
        heightSource: `${OSM}/way/1533416748 (height tag)`,
      },
      status: "Under construction; future Starship",
      statusSource: WIKI,
    },
    {
      id: "B",
      name: "SLC-37B",
      position: { x: -700, z: -40, note: "SLC-37B has no public coordinates; spacing is schematic (game assumption)" },
      tower: {
        position: { x: 26, z: 0, note: "Tower offset from the mount (game assumption)" },
        heightM: 144.5,
        heightSource: "game assumption: same as the SLC-37A tower height tag",
      },
      status: "Undergoing renovation; future Starship",
      statusSource: WIKI,
    },
  ],
  tankFarm: { x: -330, z: 160, note: "Position not taken from a public map (game assumption)" },
  buildSite: null,
  blurb:
    "Cape Canaveral Space Force Station SLC-37. SpaceX plans two Starship pads with integration towers here. Pad A uses the mapped tower; Pad B's position is schematic.",
  sources: [WIKI, "https://www.spacex.com/sites"],
});
