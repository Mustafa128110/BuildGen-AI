import assert from "node:assert/strict";
import test from "node:test";
import { account, briefInput, http, projectWithBrief, sample, save } from "./fixture.mjs";

test("roundtrip, immutable history, independently confirmed briefs and per-plan numbering", async () => {
  const jar = await account();
  const { project, brief, planUrl } = await projectWithBrief(jar);
  assert.equal((await (await http.get(planUrl, jar)).json()).head, null);
  const geometry = sample();
  const first = await save(planUrl, jar, brief, geometry);
  assert.equal(first.status, 201);
  const v1 = await first.json();
  assert.equal(v1.revisionNumber, 1);
  assert.equal(v1.parentRevisionId, null);
  assert.equal(v1.briefVersionId, brief.id);
  assert.deepEqual(v1.geometry, geometry);
  assert.deepEqual(v1.warnings, []);
  assert.deepEqual((await (await http.get(planUrl, jar)).json()).head, v1);

  const url = `/api/v1/projects/${project.id}`;
  const confirmation = await http.post(`${url}/brief-versions`, { ...briefInput, name: "Revised brief" }, jar);
  assert.equal(confirmation.status, 201);
  const newBrief = await confirmation.json();
  assert.notEqual(newBrief.id, brief.id);
  assert.equal((await (await http.get(planUrl, jar)).json()).head.id, v1.id);
  const edited = sample();
  edited.openings[0].offsetMm = 1700;
  const second = await save(planUrl, jar, newBrief, edited, v1.id);
  assert.equal(second.status, 201);
  const v2 = await second.json();
  assert.equal(v2.revisionNumber, 2);
  assert.equal(v2.parentRevisionId, v1.id);
  assert.equal(v2.briefVersionId, newBrief.id);
  assert.deepEqual(v2.geometry, edited);
  assert.deepEqual(await (await http.get(`${planUrl}/revisions/${v1.id}`, jar)).json(), v1);
  const reopened = await (await http.get(planUrl, jar)).json();
  assert.deepEqual(reopened.head, v2);
  assert.deepEqual(reopened.history.map(item => item.id), [v2.id, v1.id]);

  const newPlan = await http.post(`${url}/plans`, { name: "Alternative" }, jar);
  assert.equal(newPlan.status, 201);
  const alternative = `/api/v1/plans/${(await newPlan.json()).id}`;
  assert.equal((await save(alternative, jar, newBrief, geometry, v2.id)).status, 409);
  const savedAlternative = await save(alternative, jar, newBrief, edited);
  assert.equal(savedAlternative.status, 201);
  assert.equal((await savedAlternative.json()).revisionNumber, 1);
  assert.equal((await http.get(`${alternative}/revisions/${v2.id}`, jar)).status, 404);
});

test("draft warnings allow a save and malformed geometry, wrong briefs and other users cannot write", async () => {
  const owner = await account();
  const other = await account();
  const { project, brief, planUrl } = await projectWithBrief(owner);
  const foreign = await projectWithBrief(other);
  assert.equal((await http.get(planUrl)).status, 401);
  assert.equal((await http.get(planUrl, other)).status, 404);
  assert.equal((await http.get(`/api/v1/projects/${project.id}`, other)).status, 404);
  assert.deepEqual((await (await http.get("/api/v1/projects", other)).json()).map(item => item.id), [foreign.project.id]);
  assert.equal((await save(planUrl, other, brief, sample())).status, 404);
  const mismatched = await save(planUrl, owner, foreign.brief, sample());
  assert.equal(mismatched.status, 422);
  assert.equal((await mismatched.json()).code, "unknown_brief");
  const invalid = sample();
  invalid.openings[0].wallId = "missing";
  const rejected = await save(planUrl, owner, brief, invalid);
  assert.equal(rejected.status, 422);
  assert.match((await rejected.json()).issues[0].message, /existing host wall/);
  assert.equal((await http.post(`${planUrl}/revisions`, {
    baseRevisionId: null, briefVersionId: brief.id, geometry: sample(),
  }, owner, { Origin: "http://invalid.example" })).status, 403);
  assert.equal((await (await http.get(planUrl, owner)).json()).head, null);

  const overlapping = sample();
  overlapping.rooms[1].polygon[0][0] = 4800;
  overlapping.rooms[1].polygon[3][0] = 4800;
  const accepted = await save(planUrl, owner, brief, overlapping);
  assert.equal(accepted.status, 201);
  const draft = await accepted.json();
  assert.deepEqual(draft.warnings.map(item => [item.code, item.elementIds]), [["room_overlap", ["room-living", "room-kitchen"]]]);
  assert.equal((await http.get(`${planUrl}/revisions/${draft.id}`, other)).status, 404);
  const empty = { ...sample(), rooms: [], openings: [], walls: [] };
  const noRooms = await save(planUrl, owner, brief, empty, draft.id);
  assert.equal(noRooms.status, 201);
  assert.deepEqual((await noRooms.json()).warnings.map(item => item.code), ["missing_required_room", "missing_required_room"]);
});

test("concurrent first and later saves each advance the PostgreSQL head only once", async () => {
  const jar = await account();
  const { brief, planUrl } = await projectWithBrief(jar);
  const variant = sample();
  variant.openings[0].offsetMm = 2050;
  let parentId = null;
  for (const number of [1, 2]) {
    const responses = await Promise.all([
      save(planUrl, jar, brief, sample(), parentId),
      save(planUrl, jar, brief, variant, parentId),
    ]);
    assert.deepEqual(responses.map(response => response.status).sort(), [201, 409]);
    const winner = await responses.find(response => response.status === 201).json();
    const loser = await responses.find(response => response.status === 409).json();
    assert.equal(winner.parentRevisionId, parentId);
    assert.equal(winner.revisionNumber, number);
    assert.equal(loser.code, "stale_revision");
    assert.equal(loser.currentRevisionId, winner.id);
    const plan = await (await http.get(planUrl, jar)).json();
    assert.deepEqual(plan.head, winner);
    assert.equal(plan.history.length, number);
    parentId = winner.id;
  }
});
