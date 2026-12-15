import { describe, expect, it } from "vitest";
import { BODIES, VEHICLES, RAPTOR_SL, RAPTOR_VAC, G0 } from "../src/data/constants";
import { SITES, findPad, parseSelection, resolveSiteId } from "../src/game/sites";

describe("site data", () => {
  const sites = Object.values(SITES);
  it("loads every file in src/data/sites", () => {
    expect(sites.map((s) => s.id)).toEqual(["starbase", "lc39a", "slc37", "illinois"]);
  });
  it("has unique pad ids and at least one pad per site", () => {
    for (const s of sites) {
      expect(s.pads.length).toBeGreaterThan(0);
      expect(new Set(s.pads.map((p) => p.id)).size).toBe(s.pads.length);
    }
  });
  it("keeps Illinois fictional with ten tower-less pads", () => {
    const il = SITES.illinois;
    expect(il.fictional).toBe(true);
    expect(il.pads).toHaveLength(10);
    expect(il.pads.every((p) => !p.tower)).toBe(true);
    expect(il.fictionalNote).toMatch(/Louisiana/);
  });
  it("gives real sites a source and real coordinates", () => {
    for (const s of sites.filter((x) => !x.fictional)) {
      expect(s.sources.length).toBeGreaterThan(0);
      expect(s.lat).not.toBeNull();
    }
  });
  it("places Starbase towers about 348 m apart, matching the OSM-derived distance", () => {
    const [a, b] = SITES.starbase.pads;
    const d = Math.hypot(a.towerX - b.towerX, a.towerZ - b.towerZ);
    expect(d).toBeGreaterThan(338);
    expect(d).toBeLessThan(358);
    // Tower 2 is west-north-west of Tower 1 (bearing ~287 deg): x < 0, z < 0 (north is -z).
    expect(b.towerX).toBeLessThan(a.towerX);
    expect(b.towerZ).toBeLessThan(a.towerZ);
  });
  it("resolves site aliases and pads from query params", () => {
    expect(resolveSiteId("Boca Chica")).toBe("starbase");
    expect(resolveSiteId("KSC")).toBe("lc39a");
    expect(resolveSiteId("cape")).toBe("slc37");
    expect(resolveSiteId("nowhere")).toBeUndefined();
    const sel = parseSelection(new URLSearchParams("vehicle=superheavy&site=texas&pad=b&dest=earth&autopilot=1"));
    expect(sel).toMatchObject({ vehicle: "booster", site: "starbase", pad: "B", dest: "earth", autopilot: true, complete: true });
    expect(findPad(SITES.illinois, "10")?.name).toBe("Fictional pad 10");
  });
});

describe("constants match the grounding pack", () => {
  it("uses NASA fact-sheet gravity and atmospheres", () => {
    expect(BODIES.earth.g).toBe(9.82);
    expect(BODIES.moon.g).toBe(1.62);
    expect(BODIES.mars.g).toBe(3.73);
    expect(BODIES.earth.rho0).toBe(1.217);
    expect(BODIES.earth.scaleHeight).toBe(8500);
    expect(BODIES.mars.rho0).toBe(0.016);
    expect(BODIES.mars.scaleHeight).toBe(11000);
    expect(BODIES.moon.rho0).toBe(0);
  });
  it("uses Block 3 vehicle figures", () => {
    expect(VEHICLES.ship).toMatchObject({ height: 52, diameter: 9, propellantCapacity: 1_600_000, engineCount: 6 });
    expect(VEHICLES.booster).toMatchObject({ height: 72, diameter: 9, propellantCapacity: 3_650_000, engineCount: 33, maxLandingEngines: 13 });
    expect(RAPTOR_SL.thrustSL / (1000 * G0)).toBeCloseTo(250);
    expect(RAPTOR_SL.thrustVac / (1000 * G0)).toBeCloseTo(275);
    expect([RAPTOR_SL.ispSL, RAPTOR_SL.ispVac, RAPTOR_VAC.ispVac]).toEqual([330, 350, 380]);
  });
});
