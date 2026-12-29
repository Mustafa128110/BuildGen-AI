import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { editRoom, resizeHandles, snapDisplacement } from "../../../frontend/src/features/studio/model/room-edits.ts";

const sample = () => JSON.parse(readFileSync(new URL(
  "../../../frontend/src/features/plan-revisions/data/two-room-plan.json", import.meta.url)));
const room = (id, left, bottom, right, top) => ({ id, type: "living",
  polygon: [[left, bottom], [right, bottom], [right, top], [left, top]] });

test("translate and resize by signed 10 mm displacement from existing odd coordinates", () => {
  assert.deepEqual([-15, -5, -4, 0, 4, 5, 15].map(snapDisplacement), [-20, -10, 0, 0, 0, 10, 20]);
  const model = sample();
  const isolated = room("isolated", 101, 7001, 2001, 7501);
  model.rooms.push(isolated);
  assert.equal(editRoom(model, { roomId: isolated.id }, [4, -4]), model);
  const moved = editRoom(model, { roomId: isolated.id }, [-15, 5]);
  assert.deepEqual(moved.rooms.at(-1), room("isolated", 81, 7011, 1981, 7511));
  const resized = editRoom(moved, { roomId: isolated.id, side: "north" }, [101, 15]);
  assert.deepEqual(resized.rooms.at(-1), room("isolated", 81, 7011, 1981, 7531));
  assert.equal(resized.walls, model.walls);
  assert.equal(resized.openings, model.openings);
  assert.deepEqual(model.rooms.at(-1), isolated);
});

test("resize a shared edge atomically and preserve a reversed wall and hosted door", () => {
  const model = sample();
  const original = model.walls[0];
  [original.end, original.start] = [original.start, original.end];
  const [left, right] = model.rooms;
  assert.ok(resizeHandles(model, left).some(handle => handle.side === "east"));
  const resized = editRoom(model, { roomId: left.id, side: "east" }, [105, -200]);
  assert.deepEqual(resized.rooms, [
    { ...left, polygon: [[500, 500], [5110, 500], [5110, 6500], [500, 6500]] },
    { ...right, polygon: [[5110, 500], [8500, 500], [8500, 6500], [5110, 6500]] },
  ]);
  assert.deepEqual(resized.walls[0], { ...original, start: [5110, 6500], end: [5110, 500] });
  assert.deepEqual(resized.openings, model.openings);
  assert.equal(resized.openings[0], model.openings[0]);
  assert.deepEqual(original.start, [5000, 6500]);
});

test("a free edge may move while preserving existing modeled attachments and reporting overlap through F03", () => {
  const model = sample();
  const [left] = model.rooms;
  model.rooms.push(room("unmodeled", 100, 500, 400, 6500));
  const resized = editRoom(model, { roomId: left.id, side: "west" }, [-200, 0]);
  assert.equal(resized.rooms[0].polygon[0][0], 300);
  assert.deepEqual(resized.walls, model.walls);
});

test("unsupported edits reject without changing any room, walls or opening data", () => {
  const model = sample();
  const east = { roomId: model.rooms[0].id, side: "east" };
  const wall = (id, start, end) => ({ ...model.walls[0], id, start, end });
  const cases = [
    [model, { roomId: east.roomId }, [10, 0], /attachment/],
    [model, east, [3500, 0], /coordinate limits/],
    [model, east, [-4500, 0], /coordinate limits/],
    [model, { roomId: east.roomId, side: "west" }, [-1001000, 0], /coordinate limits/],
    [{ ...model, rooms: [model.rooms[0], room("partial", 5000, 500, 8000, 5500)] }, east, [10, 0], /full edge/],
    [{ ...model, walls: [...model.walls, wall("joined", [5000, 500], [5500, 500])] }, east, [10, 0], /unjoined/],
    [{ ...model, walls: [...model.walls, wall("crossing", [4900, 3000], [5100, 3000])] }, east, [10, 0], /unjoined/],
    [{ ...model, walls: [...model.walls, wall("junction", [5100, 100], [5100, 500])] }, east, [100, 0], /meet another wall/],
    [{ ...model, openings: [{ ...model.openings[0], widthMm: 6001 }] }, east, [10, 0], /coordinate limits/],
  ];
  for (const [geometry, edit, displacement, reason] of cases) {
    const before = structuredClone(geometry);
    assert.throws(() => editRoom(geometry, edit, displacement), reason);
    assert.deepEqual(geometry, before);
  }
});

test("inspection of a nonrectangular room keeps geometry and dragging it is declined", () => {
  const model = sample();
  model.rooms[0].polygon = [[500, 500], [5000, 500], [5000, 6500], [1200, 6500], [1200, 4000], [500, 4000]];
  const change = { roomId: model.rooms[0].id };
  assert.deepEqual(resizeHandles(model, model.rooms[0]), []);
  assert.equal(editRoom(model, change, [0, 0]), model);
  assert.throws(() => editRoom(model, change, [20, 0]), /Select a rectangular room/);
});
