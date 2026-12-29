import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { isWorkingGeometry } from "../../../frontend/src/features/plan-revisions/generation/geometry.ts";

const geometry = JSON.parse(readFileSync(new URL(
  "../../../frontend/src/features/plan-revisions/data/two-room-plan.json", import.meta.url)));

test("the adoption guard rejects extra canonical fields before a report can return", () => {
  assert.ok(isWorkingGeometry(geometry));
  for (const select of [value => value, value => value.rooms[0], value => value.walls[0], value => value.openings[0]]) {
    const edited = structuredClone(geometry);
    select(edited).unexpected = true;
    assert.equal(isWorkingGeometry(edited), false);
  }

  const empty = { ...geometry, rooms: [], walls: [], openings: [] };
  assert.ok(isWorkingGeometry(empty));
});
