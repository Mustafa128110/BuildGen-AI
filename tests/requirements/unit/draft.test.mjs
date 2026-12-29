import test from "node:test";
import assert from "node:assert/strict";
import {
  blankDraft, draftFromVersion, formatMetric, newRoom, parseMetric, removeRoom, reviewDraft, summarizeDraft,
} from "../../../frontend/src/features/requirements/model/draft.ts";
import { readRecovery, writeRecovery } from "../../../frontend/src/features/requirements/model/recovery.ts";
import { briefFixture } from "../fixtures/read.mjs";

const canonical = briefFixture("canonical");
const fromFixture = (brief = canonical) => draftFromVersion({ brief });

test("an entrance target survives brief review and clears when that room is removed", () => {
  const draft = fromFixture({ ...canonical, entranceRoomId: "bedroom-east" });
  assert.equal(reviewDraft(draft).brief.entranceRoomId, "bedroom-east");
  assert.equal(removeRoom(draft, "bedroom-east").entranceRoomId, undefined);
  const invalid = { ...draft, entranceRoomId: "removed-room" };
  assert.ok(reviewDraft(invalid).issues.some(issue => issue.path === "entranceRoomId"));
});

test("F02-01 blank drafts are isolated and room counts derive from distinct instances", () => {
  const empty = blankDraft();
  assert.deepEqual(reviewDraft(empty).issues.map(issue => issue.path), ["name", "plotWidthMm", "plotDepthMm", "rooms"]);
  empty.rooms.push(newRoom("invalid"));
  assert.deepEqual(blankDraft().rooms, []);
  assert.ok(reviewDraft(empty).issues.some(issue => issue.path === "rooms.0.type"));
  const draft = fromFixture();
  const { counts, labels } = summarizeDraft(draft);
  assert.deepEqual([...counts], [["bedroom", 2], ["bath", 1]]);
  assert.equal(labels.get("bedroom-west"), "Bedroom 2");
  assert.deepEqual(reviewDraft(draft), { brief: canonical, issues: [] });
  draft.rooms = Array.from({ length: 101 }, (_, index) => newRoom("living", `room-${index}`));
  assert.ok(reviewDraft(draft).issues.some(issue => issue.path === "rooms"));
});

test("F02-02 precision fixture normalizes without rounding and prints exact values", () => {
  for (const { raw, kind, accepted } of briefFixture("decimals")) {
    const result = parseMetric(raw, kind === "area");
    assert.equal(Number.isNaN(result) ? null : result, accepted, raw);
    if (kind === "area" && accepted !== null) assert.equal(parseMetric(formatMetric(accepted), true), accepted);
  }
  assert.equal(formatMetric(10001, 3), "10.001");
  assert.equal(parseMetric(""), undefined);
});

test("F02-03 bounds validate by field, allow equal and one-sided endpoints", () => {
  const draft = fromFixture();
  assert.deepEqual(reviewDraft(draft).brief, canonical);
  draft.rooms[0].minWidthMm = "4000";
  draft.rooms[0].minAreaMm2 = "12.3456789";
  draft.rooms[0].maxDepthMm = "-2000";
  const result = reviewDraft(draft);
  assert.equal(result.brief, null);
  assert.deepEqual(result.issues.map(issue => issue.path).sort(), [
    "rooms.0.maxDepthMm", "rooms.0.minAreaMm2", "rooms.0.minWidthMm",
  ]);
});

test("F02-04 removing the first bedroom preserves the second endpoint and invalid pairs are diagnosed", () => {
  const draft = fromFixture();
  const reduced = removeRoom(draft, "bedroom-east");
  assert.deepEqual(reviewDraft(reduced).brief.relationships, [canonical.relationships[0]]);
  assert.equal(reduced.rooms[0].id, "bedroom-west");
  for (const variant of [
    { roomA: "bedroom-west", roomB: "bath-main" },
    { roomA: "bedroom-west", roomB: "bath-main", strength: "preferred" },
    { roomA: "bath-main", roomB: "bath-main" },
    { roomA: "bedroom-west", roomB: "missing" },
  ]) {
    const sample = fromFixture();
    sample.relationships.push({ ...sample.relationships[0], ...variant, id: "variant" });
    assert.equal(reviewDraft(sample).brief, null);
    assert.ok(reviewDraft(sample).issues.some(issue => issue.path.startsWith("relationships.2")));
  }
});

test("F02-09 recovery preserves raw fields and operation only for the account and project", t => {
  const storage = new Map();
  const descriptor = Object.getOwnPropertyDescriptor(globalThis, "sessionStorage");
  Object.defineProperty(globalThis, "sessionStorage", { configurable: true, value: {
    setItem: (key, value) => storage.set(key, value),
    getItem: key => storage.get(key),
    removeItem: key => storage.delete(key),
  } });
  t.after(() => {
    if (descriptor) Object.defineProperty(globalThis, "sessionStorage", descriptor);
    else delete globalThis.sessionStorage;
  });
  const scope = { accountId: "first", projectId: "project" };
  const draft = fromFixture();
  draft.rooms[0].minWidthMm = "still typing";
  const source = "44eab49b-bac0-4413-870e-96df12846750";
  const recovery = { draft, sourceId: source, operation: { id: source, fingerprint: "reviewed" } };
  assert.equal(writeRecovery(scope, recovery), true);
  assert.deepEqual(readRecovery(scope), recovery);
  assert.equal(readRecovery({ ...scope, accountId: "second" }), null);
  assert.equal(readRecovery({ ...scope, projectId: "other" }), null);
  const [key] = storage.keys();
  storage.set(key, JSON.stringify({ version: 1, accountId: "second", projectId: scope.projectId, ...recovery }));
  assert.equal(readRecovery(scope), null);
  storage.set(key, "not JSON");
  assert.equal(readRecovery(scope), null);
  assert.equal(writeRecovery(scope, null), true);
  assert.equal(storage.size, 0);
  Object.defineProperty(globalThis, "sessionStorage", { configurable: true, get() { throw new Error("disabled"); } });
  assert.equal(readRecovery(scope), null);
  assert.equal(writeRecovery(scope, recovery), false);
});

test("F02-10 a legacy copy preserves repeated and unsupported types until edited", () => {
  const legacy = briefFixture("legacy");
  const draft = fromFixture(legacy);
  assert.deepEqual([...summarizeDraft(draft).counts], [["bedroom", 2], ["utility", 1]]);
  assert.equal(reviewDraft(draft).issues[0].path, "rooms.2.type");
  draft.rooms[2].type = "bath";
  assert.deepEqual(reviewDraft(draft).brief.rooms.map(room => room.type), ["bedroom", "bedroom", "bath"]);
  assert.deepEqual(legacy.requiredRoomTypes, ["bedroom", "bedroom", "utility"]);
});
