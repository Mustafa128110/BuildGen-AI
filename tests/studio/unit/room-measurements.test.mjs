import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { measureRoom } from "../../../frontend/src/features/studio/model/room-measurements.ts";
import { formatRoomMeasurements } from "../../../frontend/src/features/studio/room-measurement-display.ts";

const fixture = JSON.parse(readFileSync(new URL(
  "../../../frontend/src/features/plan-revisions/data/two-room-plan.json", import.meta.url,
)));

test("measures rectangle axes and polygon area in canonical units before formatting", () => {
  const living = measureRoom(fixture.rooms[0].polygon);
  assert.deepEqual(living, { kind: "rectangle", widthMm: 4500, depthMm: 6000, areaMm2: 27000000 });
  assert.deepEqual(formatRoomMeasurements(living), { width: "4.50 m", depth: "6.00 m", area: "27.00 m²" });

  const rectangle = measureRoom([[-125, -90], [1, -90], [4400, -90], [4400, 5921], [-125, 5921]]);
  assert.deepEqual(rectangle, { kind: "rectangle", widthMm: 4525, depthMm: 6011, areaMm2: 27199775 });
  assert.deepEqual(formatRoomMeasurements(rectangle), { width: "4.53 m", depth: "6.01 m", area: "27.20 m²" });
});

test("reports polygon area and rectangular-only dimensions for a concave room", () => {
  const room = measureRoom([[0, 0], [4000, 0], [4000, 1000], [2000, 1000], [2000, 3000], [0, 3000]]);
  assert.deepEqual(room, { kind: "polygon", areaMm2: 8000000 });
  assert.deepEqual(formatRoomMeasurements(room), {
    width: "Rectangular rooms only", depth: "Rectangular rooms only", area: "8.00 m²",
  });
});

test("invalid rings yield unavailable measurements", () => {
  const crossing = [[0, 0], [3000, 0], [3000, 3000], [1000, 3000],
    [1000, -1000], [2000, -1000], [2000, 1000], [0, 1000]];
  const degenerate = [[0, 0], [1000, 0], [2000, 0], [3000, 0]];
  const diagonal = [[0, 0], [3000, 0], [2000, 3000], [0, 3000]];
  for (const ring of [crossing, degenerate, diagonal]) {
    const measurements = measureRoom(ring);
    assert.deepEqual(measurements, { kind: "unsupported" });
    assert.deepEqual(formatRoomMeasurements(measurements), {
      width: "Unavailable", depth: "Unavailable", area: "Unavailable",
    });
  }
});
