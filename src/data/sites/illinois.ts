import { defineSite } from "../siteTypes";

/**
 * FICTIONAL. No public source found for a SpaceX launch site in Illinois.
 * The real 10-pad site is Starbase Louisiana (Pecan Island, 29.6467N 92.4531W, 5 complexes x 2 pads,
 * announced Aug 25, 2026): https://en.wikipedia.org/wiki/SpaceX_Starbase,_Louisiana
 * It is not modelled yet; see the README.
 */
export default defineSite({
  id: "illinois",
  order: 3,
  name: "Illinois",
  short: "Illinois",
  aliases: ["il"],
  fictional: true,
  fictionalNote:
    "No public source found for a SpaceX Starship launch site in Illinois. The real ten-pad plan is Starbase Louisiana near Pecan Island, announced Aug 25, 2026 (https://en.wikipedia.org/wiki/SpaceX_Starbase,_Louisiana). These ten pads are a fictional scenario.",
  origin: null,
  coast: false,
  shorelineX: 10_000,
  pads: Array.from({ length: 10 }, (_, i) => ({
    id: String(i + 1),
    name: `Fictional pad ${i + 1}`,
    position: { x: ((i % 5) - 2) * 280, z: (Math.floor(i / 5) - 0.5) * 360, note: "Fictional layout" },
    tower: null,
    status: "Fictional",
    statusSource: "",
  })),
  tankFarm: { x: -860, z: 0, note: "Fictional" },
  buildSite: { x: -1100, z: -220, note: "Fictional" },
  blurb:
    "Fictional ten-pad prairie site. There is no confirmed SpaceX launch site in Illinois. Boosters land on the pad here; there is no catch tower.",
  sources: ["https://www.spacex.com/sites"],
});
