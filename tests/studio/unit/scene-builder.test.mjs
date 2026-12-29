import assert from "node:assert/strict";
import test from "node:test";
import { Box3, Raycaster, Vector3 } from "../../../frontend/node_modules/three/build/three.module.js";
import { buildStudioScene, disposeStudioScene } from "../../../frontend/src/features/studio/scene-builder.ts";
import { isWorkingGeometry } from "../../../frontend/src/shared/contracts/geometry-guard.ts";
import { editRoom } from "../../../frontend/src/features/studio/model/room-edits.ts";
import { measureZone } from "../../../frontend/src/features/studio/model/room-measurements.ts";

const fixture = {
  kind: "revision", planId: "plan-axo", projectId: "project-axo",
  revisionId: "revision-axo", briefVersionId: "brief-axo", candidateId: null,
  geometry: {
    schemaVersion: 1, units: "mm",
    plot: [[-2001, -1001], [4501, -1001], [4501, 4001], [-2001, 4001]],
    rooms: [{ id: "room-concave", type: "living",
      polygon: [[-1101, -501], [1201, -501], [1201, 1301], [301, 1301], [301, 401], [-1101, 401]] }],
    walls: [
      { id: "wall-reversed", start: [3001, 2003], end: [-999, 2003], thicknessMm: 201, heightMm: 3001 },
      { id: "wall-vertical", start: [-1301, -701], end: [-1301, 1801], thicknessMm: 101, heightMm: 2601 },
    ],
    openings: [
      { id: "door", kind: "door", wallId: "wall-reversed", offsetMm: 501, widthMm: 900, sillMm: 0, heightMm: 2101 },
      { id: "overlap", kind: "window", wallId: "wall-reversed", offsetMm: 1001, widthMm: 500, sillMm: 1701, heightMm: 701 },
      { id: "raised-window", kind: "window", wallId: "wall-vertical", offsetMm: 401, widthMm: 1301, sillMm: 901, heightMm: 701 },
    ],
  },
};

function hit(object, origin, direction) {
  return new Raycaster(new Vector3(...origin), new Vector3(...direction)).intersectObject(object).length > 0;
}

function near(actual, expected) {
  assert.deepEqual(actual.map(n => Math.round(n * 1e6) / 1e6), expected);
}

test("ResPlan footprints retain fractional points, islands, holes and entrance placement", () => {
  const snapshot = structuredClone(fixture);
  const outer = [[0.5, 0], [2000.5, 0], [2000.5, 2000], [0.5, 2000], [0.5, 0]];
  const hole = [[500, 500], [1500, 500], [1500, 1500], [500, 1500], [500, 500]];
  const island = [[2500, 0], [3000, 0], [3000, 1000], [2500, 1000], [2500, 0]];
  const room = { id: "learned-room", type: "living", geometry: { type: "MultiPolygon", coordinates: [[outer, hole], [island]] } };
  snapshot.geometry.rooms = [room];
  snapshot.geometry.walls = [];
  snapshot.geometry.openings = [];
  snapshot.geometry.entrances = [{ id: "entry", type: "front_door",
    geometry: { type: "Polygon", coordinates: [[[0, -150], [900, -150], [900, 0], [0, 0], [0, -150]]] } }];
  assert.ok(isWorkingGeometry(snapshot.geometry));
  assert.deepEqual(measureZone(room), { kind: "footprint", widthMm: 2999.5, depthMm: 2000, areaMm2: 3500000 });

  const shifted = editRoom(snapshot.geometry, { roomId: room.id }, [10, 20]);
  assert.deepEqual(shifted.rooms[0].geometry.coordinates[0][1][0], [510, 520]);
  assert.deepEqual(shifted.rooms[0].geometry.coordinates[1][0][0], [2510, 20]);
  assert.deepEqual(room.geometry.coordinates[0][0][0], [0.5, 0]);

  const model = buildStudioScene(snapshot);
  const parts = model.children.filter(element => element.name === room.id);
  assert.equal(parts.length, 2);
  assert.ok(hit(parts[0], [0.2, 1, -0.2], [0, -1, 0]));
  assert.equal(hit(parts[0], [1, 1, -1], [0, -1, 0]), false);
  assert.ok(hit(parts[1], [2.7, 1, -0.3], [0, -1, 0]));
  assert.ok(model.getObjectByName("entry"));
  disposeStudioScene(model);
});

test("projects exact canonical coordinates and fills a concave room with upward winding", () => {
  assert.ok(isWorkingGeometry(fixture.geometry));
  const model = buildStudioScene(fixture);
  const outline = model.getObjectByName("plot").geometry.getAttribute("position");
  assert.equal(outline.count, 4);
  near(Array.from(outline.array.slice(0, 6)), [-2.001, 0, 1.001, 4.501, 0, 1.001]);
  const room = model.getObjectByName("room-concave");
  const normal = room.geometry.getAttribute("normal");
  for (let i = 0; i < normal.count; i++) near([normal.getX(i), normal.getY(i), normal.getZ(i)], [0, 1, 0]);
  assert.ok(hit(room, [0, 1, 0], [0, -1, 0]));
  assert.ok(hit(room, [0.5, 1, -1], [0, -1, 0]));
  assert.equal(hit(room, [0, 1, -1], [0, -1, 0]), false);
  disposeStudioScene(model);
  assert.equal(model.children.length, 0);
});

test("builds centered wall solids on both axes and subtracts the union of hosted voids", () => {
  const model = buildStudioScene(fixture);
  const reversed = model.getObjectByName("wall-reversed");
  const bounds = new Box3().setFromObject(reversed, true);
  near(bounds.min.toArray(), [-0.999, 0, -2.1035]);
  near(bounds.max.toArray(), [3.001, 3.001, -1.9025]);
  const throughReversed = (x, y) => hit(reversed, [x, y, 0], [0, 0, -1]);
  for (const x of [1.599, 2.501]) assert.ok(throughReversed(x, 0.5));
  for (const x of [1.601, 2.499]) assert.equal(throughReversed(x, 0.5), false);
  assert.equal(throughReversed(1.8, 2), false);
  assert.equal(throughReversed(1.55, 2.2), false);
  assert.ok(throughReversed(1.55, 1));
  assert.ok(throughReversed(1.8, 2.5));
  assert.equal(hit(reversed, [1.8, 2, -3], [0, 0, 1]), false);

  const vertical = model.getObjectByName("wall-vertical");
  const upright = new Box3().setFromObject(vertical, true);
  near(upright.min.toArray(), [-1.3515, 0, -1.801]);
  near(upright.max.toArray(), [-1.2505, 2.601, 0.701]);
  const throughVertical = (y, z) => hit(vertical, [-3, y, z], [1, 0, 0]);
  assert.equal(throughVertical(1.2, 0), false);
  assert.ok(throughVertical(0.9, 0));
  assert.ok(throughVertical(1.603, 0));
  assert.ok(throughVertical(1.2, -1.002));
  disposeStudioScene(model);
});

test("keeps available flat geometry for a wall-free plan and rejects missing dimensions at the revision guard", () => {
  const flat = structuredClone(fixture);
  flat.geometry.walls = [];
  flat.geometry.openings = [];
  assert.ok(isWorkingGeometry(flat.geometry));
  const model = buildStudioScene(flat);
  near(new Box3().setFromObject(model, true).getSize(new Vector3()).toArray(), [6.502, 0, 5.002]);
  assert.equal(model.children.length, 3);
  disposeStudioScene(model);
  for (const [collection, field] of [["walls", "thicknessMm"], ["walls", "heightMm"],
    ["openings", "sillMm"], ["openings", "heightMm"], ["openings", "offsetMm"], ["openings", "widthMm"]]) {
    const unreadable = structuredClone(fixture.geometry);
    delete unreadable[collection][0][field];
    assert.equal(isWorkingGeometry(unreadable), false);
  }
});
