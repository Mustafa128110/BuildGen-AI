import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { deleteWall, emptyPlan, moveWall, reverseWall, slideOpening, splitWall, wallPoint } from
  "../../../frontend/src/features/plan-revisions/model/geometry-edits.ts";

const sample = () => JSON.parse(readFileSync(new URL(
  "../../../frontend/src/features/plan-revisions/data/two-room-plan.json", import.meta.url), "utf8"));

test("wall and opening identities survive move and slide without mutating the base", () => {
  const plan = sample();
  const wall = plan.walls[0];
  const moved = moveWall(plan, wall, 5300);
  assert.deepEqual(moved.walls[0], { ...wall, start: [5300, 500], end: [5300, 6500] });
  assert.deepEqual(moved.rooms.map(room => room.id), plan.rooms.map(room => room.id));
  assert.deepEqual(moved.rooms[0].polygon[1], [5300, 500]);
  assert.deepEqual(moved.rooms[1].polygon[0], [5300, 500]);
  assert.deepEqual(moved.openings, plan.openings);
  const slid = slideOpening(moved, "door-kitchen", 1800);
  assert.deepEqual(slid.openings[0], { ...plan.openings[0], offsetMm: 1800 });
  assert.throws(() => slideOpening(moved, "door-kitchen", 5999), /within its wall/);
  assert.deepEqual(plan, sample());
});

test("reversing keeps the door span and splitting gives segments new identities", () => {
  const plan = sample();
  const wall = plan.walls[0];
  const reversed = reverseWall(plan, wall);
  const reversedDoor = reversed.openings[0];
  assert.equal(reversedDoor.id, plan.openings[0].id);
  assert.deepEqual(wallPoint(reversed.walls[0], reversedDoor.offsetMm + reversedDoor.widthMm), [5000, 1550]);
  assert.throws(() => splitWall(plan, wall, 1200), /Move or remove the opening/);
  const result = splitWall(plan, wall, 500);
  assert.equal(new Set([wall.id, ...result.walls.map(item => item.id)]).size, 3);
  assert.deepEqual(result.openings[0], { ...plan.openings[0], wallId: result.walls[1].id, offsetMm: 550 });
  assert.deepEqual(result.rooms, plan.rooms);
  assert.throws(() => moveWall(result, result.walls[0], 5300), /without a junction/);
  const deleted = deleteWall(result, result.walls[1]);
  assert.deepEqual(deleted.walls, [result.walls[0]]);
  assert.deepEqual(deleted.openings, []);
  assert.deepEqual(emptyPlan(10000, 8000).plot, plan.plot);
});
