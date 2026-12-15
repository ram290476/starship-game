import { describe, expect, it } from "vitest";
import type { BodyId, VehicleId } from "../src/data/constants";
import { SITES } from "../src/game/sites";
import { makeScenario } from "../src/sim/scenario";
import { runAutopilot } from "../src/sim/run";

const vehicles: VehicleId[] = ["ship", "booster"];
const dests: BodyId[] = ["earth", "moon", "mars"];

function tail(result: ReturnType<typeof runAutopilot>): string {
  const rows = result.trace.length > 16 ? [...result.trace.slice(0, 5), ...result.trace.slice(-10)] : result.trace;
  return [
    result.outcome,
    `t=${result.time.toFixed(1)} phase=${result.phase}`,
    `score=${result.score.score} reasons=${result.score.reasons.join(",") || "none"}`,
    ...rows.map((row) => `${row.t}s h=${row.h} vy=${row.vy} hs=${row.horiz} tilt=${row.tilt} ${row.phase} eng=${row.engines} prop=${row.prop}`),
  ].join("\n");
}

describe("autopilot lands every vehicle x destination from every site and pad", () => {
  for (const site of Object.values(SITES)) {
    for (const pad of site.pads) {
      for (const vehicle of vehicles) {
        for (const dest of dests) {
          it(`${vehicle} -> ${dest} from ${site.id}/${pad.id}`, () => {
            const scenario = makeScenario({ vehicle, site: site.id, pad: pad.id, dest, autopilot: true });
            const result = runAutopilot(scenario);
            expect(result.success, tail(result)).toBe(true);
            expect(result.score.score).toBeGreaterThan(400);
          });
        }
      }
    }
  }
});

describe("catch rules", () => {
  it("catches Super Heavy at a tower on Earth", () => {
    expect(makeScenario({ vehicle: "booster", site: "starbase", pad: "A", dest: "earth", autopilot: true }).catch).toBe(true);
  });
  it("catches the ship only at Starbase Pad B (OLP-2)", () => {
    expect(makeScenario({ vehicle: "ship", site: "starbase", pad: "B", dest: "earth", autopilot: true }).catch).toBe(true);
    expect(makeScenario({ vehicle: "ship", site: "starbase", pad: "A", dest: "earth", autopilot: true }).catch).toBe(false);
    expect(makeScenario({ vehicle: "ship", site: "lc39a", pad: "A", dest: "earth", autopilot: true }).catch).toBe(false);
  });
  it("never catches off Earth or without a tower", () => {
    expect(makeScenario({ vehicle: "booster", site: "starbase", pad: "A", dest: "mars", autopilot: true }).catch).toBe(false);
    expect(makeScenario({ vehicle: "booster", site: "illinois", pad: "1", dest: "earth", autopilot: true }).catch).toBe(false);
  });
});
