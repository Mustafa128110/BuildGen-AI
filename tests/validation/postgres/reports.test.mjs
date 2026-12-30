
import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import test from "node:test";
import { account, http, sample, save } from "../../plan-revisions/postgres/fixture.mjs";
import { waitForF01Api } from "../../generation/postgres/ready.mjs";
import { confirm, draft, finding, jsonb, project, read, sql, uuid, v1, v2 } from "./fixture.mjs";

await waitForF01Api();

async function setup() {
  const jar = await account();
  const owned = await project(jar);
  const plan = owned.plans[0];
  return { jar, owned, plan, url: `/api/v1/plans/${plan.id}`, brief: await confirm(owned.id, v1, jar) };
}

test("AT01, AT04 and AT08: exact findings and read-only linked revision reports", async () => {
  const { jar, owned, url, plan, brief } = await setup();
  const input = draft(sample(), brief.id);
  const response = await http.post(url + "/validation", input, jar);
  assert.equal(response.headers.get("cache-control"), "private, no-store");
  assert.match(response.headers.get("vary"), /cookie/i);
  const first = await read(response);
  assert.deepEqual(first.subject, { kind: "draft", draftToken: input.draftToken, baseRevisionId: null, candidateId: null });
  assert.equal(first.projectId, owned.id);
  assert.equal(first.planId, plan.id);
  assert.equal(first.briefVersionId, brief.id);
  assert.equal(first.briefSchemaVersion, 1);
  assert.equal(first.briefStatus, "structured");
  assert.equal(first.reportSchemaVersion, 1);
  assert.equal(first.validatorVersion, "1.0.1");
  assert.equal(first.totals.fail + first.totals.unknown, 0);
  assert.deepEqual(finding(first, "BRIEF.DIRECT_DOOR", "kitchen-main:living-main").evidenceIds,
    ["room-kitchen", "room-living", "wall-partition", "door-kitchen"]);
  assert.deepEqual(await read(await http.post(url + "/validation", input, jar)), first);

  const r1 = await read(await save(url, jar, brief, sample()), 201);
  const b2 = await confirm(owned.id, v2, jar);
  const r2 = await read(await save(url, jar, b2, sample(), r1.id), 201);
  const old = await read(await http.get(`${url}/revisions/${r1.id}/validation`, jar));
  const current = await read(await http.get(`${url}/revisions/${r2.id}/validation`, jar));
  assert.equal(old.briefVersionId, brief.id);
  assert.equal(current.briefVersionId, b2.id);
  assert.equal(old.subject.revisionId, r1.id);
  assert.equal(current.subject.revisionId, r2.id);
  assert.equal(old.geometryFingerprint, first.geometryFingerprint);
  assert.equal(current.geometryFingerprint, first.geometryFingerprint);
  assert.equal(finding(old, "BRIEF.WIDTH", "kitchen-main").outcome, "pass");
  assert.equal(finding(current, "BRIEF.WIDTH", "kitchen-main").outcome, "fail");
  assert.equal((await read(await http.post(url + "/validation", draft(sample(), brief.id, { baseRevisionId: r1.id }), jar)))
    .subject.baseRevisionId, r1.id);

  let parent = r2;
  for (const rooms of [sample().rooms.slice(0, 1), []]) {
    const geometry = { ...sample(), rooms, walls: [], openings: [] };
    const report = await read(await http.post(url + "/validation", draft(geometry, brief.id), jar));
    assert.equal(finding(report, "BRIEF.ROOM_COUNT", "kitchen").outcome, "fail");
    assert.equal(finding(report, "BRIEF.WIDTH", "kitchen-main").outcome, "unknown");
    assert.equal(finding(report, "BRIEF.DIRECT_DOOR", "kitchen-main:living-main").outcome, "unknown");
    parent = await read(await save(url, jar, brief, geometry, parent.id), 201);
    assert.ok(parent.warnings.some(item => item.code === "missing_required_room"));
  }
  const legacy = await confirm(owned.id, { name: "Legacy F03", plotWidthMm: 10000, plotDepthMm: 8000,
    requiredRoomTypes: ["living", "kitchen"] }, jar);
  const legacyRevision = await read(await save(url, jar, legacy, sample(), parent.id), 201);
  const legacyReport = await read(await http.get(`${url}/revisions/${legacyRevision.id}/validation`, jar));
  assert.equal(legacyReport.briefStatus, "legacy");
  assert.equal(finding(legacyReport, "BRIEF.ROOM_COUNT", "living").outcome, "pass");
  assert.equal(finding(legacyReport, "BRIEF.ROOM_INSTANCE", "brief").outcome, "unknown");
  parent = legacyRevision;
  for (const [payload, status] of [[{ ...v1, schemaVersion: 2 }, "unsupported"], [{ ...v1, rooms: [] }, "malformed"]]) {
    const id = sql(`INSERT INTO buildgen_design.brief_versions (project_id, brief)
      VALUES (${uuid(owned.id)}, ${jsonb(payload)}) RETURNING id;`);
    parent = await read(await save(url, jar, { id }, sample(), parent.id), 201);
    const report = await read(await http.get(`${url}/revisions/${parent.id}/validation`, jar));
    assert.equal(report.briefVersionId, id);
    assert.equal(report.briefStatus, status);
    assert.equal(finding(report, "BRIEF.STATUS", "brief").outcome, "unknown");
    assert.equal(finding(report, "GEO.PLOT_CONTAINMENT", "room-kitchen").outcome, "pass");
  }
});

test("diagonal imported geometry fails rectilinearity and saves unchanged", async () => {
  const { jar, url, brief } = await setup();
  const geometry = sample();
  const { polygon, ...room } = geometry.rooms[0];
  const [first] = polygon;
  const ring = [[first[0] + 0.5, first[1]], ...polygon.slice(1)];
  geometry.rooms[0] = { ...room, geometry: { type: "Polygon", coordinates: [[...ring, ring[0]]] } };
  const report = await read(await http.post(url + "/validation", draft(geometry, brief.id), jar));
  const check = finding(report, "GEO.RECTILINEAR", "geometry");
  assert.equal(check.outcome, "fail");
  assert.equal(check.reasonCode, "diagonal_edges");
  assert.deepEqual(check.elementIds, [room.id]);
  assert.equal(finding(report, "GEO.SCHEMA", "geometry").outcome, "pass");
  assert.equal(finding(report, "GEO.RING", room.id).outcome, "pass");
  assert.equal((await read(await http.get(url, jar))).head, null);

  const revision = await read(await save(url, jar, brief, geometry), 201);
  const reopened = await read(await http.get(url, jar));
  assert.equal(reopened.head.id, revision.id);
  assert.deepEqual(reopened.head.geometry, geometry);
  const stored = await read(await http.get(`${url}/revisions/${revision.id}/validation`, jar));
  assert.equal(stored.geometryFingerprint, report.geometryFingerprint);
  assert.deepEqual(finding(stored, "GEO.RECTILINEAR", "geometry"), check);
});

test("AT02: each malformed geometry is rejected from validation and revision storage", async () => {
  const { jar, url, plan, brief } = await setup();
  const variants = [
    ["GEO.RING", "geometry.rooms.0.polygon", a => {
      a.rooms[0].polygon = [[0, 0], [4000, 0], [4000, 4000], [1000, 4000], [1000, -1000], [0, -1000]];
    }],
    ["GEO.RING", "geometry.rooms.0.polygon", a => a.rooms[0].polygon.push(a.rooms[0].polygon[0])],
    ["GEO.RING", "geometry.rooms.0.polygon", a => a.rooms[0].polygon.splice(1, 0, a.rooms[0].polygon[1])],
    ["GEO.RING", "geometry.rooms.0.polygon", a => a.rooms[0].polygon.reverse()],
    ["GEO.RECTILINEAR", "geometry.rooms.0.polygon", a => a.rooms[0].polygon[0][0]++],
    ["GEO.SCHEMA", "geometry.rooms.0.polygon.0.0", a => a.rooms[0].polygon[0][0] += 0.5],
    ["GEO.SCHEMA", "geometry", a => a.rooms[1].id = a.rooms[0].id],
    ["GEO.OPENING_HOST", "geometry", a => a.openings[0].wallId = "missing-wall"],
    ["GEO.OPENING_HOST", "geometry", a => a.openings[0].widthMm = 6001],
    ["GEO.SCHEMA", "geometry.schemaVersion", a => a.schemaVersion = 2],
  ];
  for (const [checkId, path, mutate] of variants) {
    const geometry = sample();
    mutate(geometry);
    for (const response of [
      await http.post(url + "/validation", draft(geometry, brief.id), jar),
      await save(url, jar, brief, geometry),
    ]) {
      const error = await read(response, 422);
      assert.equal(error.findings, undefined);
      assert.match(error.issues[0].message, /\S/);
      assert.deepEqual({ ...error.issues[0], message: undefined }, { checkId, path, outcome: "fail", message: undefined });
    }
  }
  assert.equal(sql(`SELECT count(*) FROM buildgen_design.plan_revisions WHERE plan_id = ${uuid(plan.id)};`), "0");
  assert.equal((await read(await http.get(url, jar))).head, null);
});

test("AT07 and AT09: named bindings, scope, no writes and unchanged stale-save behavior", async () => {
  const { jar, owned, plan, url, brief } = await setup();
  const other = await account();
  const sibling = await project(jar);
  const siblingBrief = await confirm(sibling.id, v1, jar);
  const second = await read(await http.post(`/api/v1/projects/${owned.id}/plans`, { name: "Alternative" }, jar), 201);
  const alternative = `/api/v1/plans/${second.id}`;
  const base = await read(await save(alternative, jar, brief, sample()), 201);
  const bedrooms = [{ id: "bed-a", type: "bedroom", minWidthMm: 3000 }, { id: "bed-b", type: "bedroom" }];
  const repeated = await confirm(owned.id, { ...v1, rooms: [v1.rooms[0], ...bedrooms], relationships: [
    { roomA: "living-main", roomB: "bed-a", kind: "direct_door", strength: "mandatory" },
    { roomA: "living-main", roomB: "bed-b", kind: "shared_wall", strength: "preferred" },
  ] }, jar);
  const geometry = sample();
  geometry.rooms[1].type = "bedroom";
  geometry.rooms.push({ id: "room-other", type: "bedroom", polygon: [[8500, 500], [9500, 500], [9500, 6500], [8500, 6500]] });
  function fixtureSource(first, second) {
    return sql(`INSERT INTO buildgen_design.floor_plan_candidates
      (project_id, plan_id, brief_version_id, request_id, method, geometry, room_mapping, checks, provenance)
      VALUES (${uuid(owned.id)}, ${uuid(plan.id)}, ${uuid(repeated.id)}, gen_random_uuid(), 'fixture',
      ${jsonb(geometry)}, ${jsonb({ "living-main": "room-living", "bed-a": first, "bed-b": second })},
      '{}'::jsonb, '{}'::jsonb) RETURNING id;`);
  }
  const valid = fixtureSource("room-kitchen", "room-other");
  const swapped = fixtureSource("room-other", "room-kitchen");
  const snapshots = () => sql(`SELECT json_build_array(head_revision_id,
    (SELECT count(*) FROM buildgen_design.plan_revisions WHERE plan_id = ${uuid(plan.id)}),
    (SELECT count(*) FROM buildgen_design.floor_plan_candidates WHERE plan_id = ${uuid(plan.id)}))
    FROM buildgen_design.plans WHERE id = ${uuid(plan.id)};`);
  const original = snapshots();
  for (const [id, expected] of [[valid, ["pass", "fail"]], [swapped, ["fail", "pass"]], [null, ["unknown", "unknown"]]]) {
    const report = id ? await read(await http.get(`${url}/candidates/${id}/validation`, jar))
      : await read(await http.post(url + "/validation", draft(geometry, repeated.id), jar));
    assert.equal(report.briefVersionId, repeated.id);
    assert.equal(finding(report, "BRIEF.ROOM_COUNT", "bedroom").outcome, "pass");
    const mandatory = finding(report, "BRIEF.DIRECT_DOOR", "bed-a:living-main");
    const preferred = finding(report, "BRIEF.SHARED_WALL", "bed-b:living-main");
    assert.deepEqual([mandatory.outcome, preferred.outcome], expected);
    assert.deepEqual([mandatory.strength, preferred.strength], ["mandatory", "preferred"]);
  }
  const changedVersion = await confirm(owned.id, { ...repeated.brief, name: "Different exact version" }, jar);
  const crossBrief = await read(await http.post(url + "/validation", draft(geometry, changedVersion.id, { candidateId: valid }), jar));
  assert.equal(finding(crossBrief, "BRIEF.ROOM_INSTANCE", "bed-a").outcome, "unknown");

  for (const response of [
    await http.get(`${url}/candidates/${valid}/validation`, other),
    await http.get(`${alternative}/candidates/${valid}/validation`, jar),
    await http.get(`${url}/revisions/${base.id}/validation`, jar),
    await http.post(alternative + "/validation", draft(geometry, repeated.id, { candidateId: valid }), jar),
    await http.post(url + "/validation", draft(geometry, repeated.id, { baseRevisionId: base.id }), jar),
    await http.post(url + "/validation", draft(geometry, siblingBrief.id), jar),
    await http.post(url + "/validation", draft(geometry, brief.id, { baseRevisionId: randomUUID() }), jar),
    await http.post(url + "/validation", draft(geometry, brief.id), other),
  ]) {
    const error = await read(response, 404);
    assert.equal(error.code, "not_found");
    assert.equal(error.findings, undefined);
  }
  assert.equal((await http.get(`${url}/candidates/${valid}/validation`)).status, 401);
  assert.equal((await http.post(url + "/validation", draft(geometry, brief.id), jar, { Origin: "http://localhost:6399" })).status, 403);
  assert.equal((await http.post(url + "/validation", { filler: "x".repeat(525000) }, jar)).status, 413);
  assert.equal(snapshots(), original);
  const competing = await Promise.all([save(url, jar, brief, sample()), save(url, jar, brief, geometry)]);
  assert.deepEqual(competing.map(response => response.status).sort(), [201, 409]);
  const winner = await competing.find(response => response.status === 201).json();
  const stale = await competing.find(response => response.status === 409).json();
  assert.equal(stale.code, "stale_revision");
  assert.equal(stale.currentRevisionId, winner.id);
  assert.deepEqual(JSON.parse(snapshots()), [winner.id, 1, 2]);
});
