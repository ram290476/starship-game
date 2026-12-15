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
    `ratios vy=${result.score.ratios.vertical.toFixed(2)} hs=${result.score.ratios.horizontal.toFixed(2)} tilt=${result.score.ratios.tilt.toFixed(2)} pos=${result.score.ratios.position.toFixed(2)} alt=${result.score.ratios.altitude.toFixed(2)}`,
    ...rows.map((row) => `${row.t}s h=${row.h} vy=${row.vy} hs=${row.horiz} tilt=${row.tilt} ${row.phase} eng=${row.engines} prop=${row.prop}`),
  ].join("\n");
}

describe("autopilot landings", () => {
  for (const vehicle of vehicles) {
    for (const dest of dests) {
      it(`${vehicle} on ${dest}`, () => {
        const scenario = makeScenario({
          vehicle,
          site: "starbase",
          pad: "A",
          dest,
          autopilot: true,
        });
        const result = runAutopilot(scenario);
        expect(result.success, tail(result)).toBe(true);
        expect(result.score.score).toBeGreaterThan(400);
      });
    }
  }
});

describe("illinois site", () => {
  it("is fictional and has ten pads", () => {
    expect(SITES.illinois.fictional).toBe(true);
    expect(SITES.illinois.pads).toHaveLength(10);
    expect(SITES.illinois.pads.every((pad) => pad.tower === false)).toBe(true);
    expect(SITES.illinois.fictionalNote.toLowerCase()).toContain("illinois");
  });
});
