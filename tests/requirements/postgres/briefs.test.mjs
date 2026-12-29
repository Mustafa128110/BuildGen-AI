import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { readFileSync } from "node:fs";
import test from "node:test";
import { account, base, http, sample, save } from "../../plan-revisions/postgres/fixture.mjs";
import { loadStructuredBrief } from "../../../frontend/src/features/plan-revisions/client.ts";
import { briefFixture } from "../fixtures/read.mjs";

const canonical = briefFixture("canonical");
const url = id => `/api/v1/projects/${id}/brief-versions`;
const version = (project, id, jar) => http.get(`${url(project.id)}/${id}`, jar);
const create = async (jar, name) => checked(await http.post("/api/v1/projects", { name }, jar), 201);
const list = async (project, jar) => (await checked(await http.get(`/api/v1/projects/${project.id}`, jar))).briefVersions;

async function checked(response, status = 200) {
  const body = await response.json();
  assert.equal(response.status, status, JSON.stringify(body));
  return body;
}

function input(overrides = {}) {
  return { ...structuredClone(canonical), confirmationId: randomUUID(), ...overrides };
}

function put(payload, path, value) {
  const steps = path.split(".");
  const key = steps.pop();
  steps.reduce((cursor, field) => cursor[field], payload)[key] = value;
  return payload;
}

test("F02-01–04, F02-06–07 validate confirmations atomically and replay safely", { timeout: 45000 }, async () => {
  const jar = await account(), stranger = await account();
  const project = await create(jar, "Confirmation acceptance");
  const endpoint = url(project.id);
  for (const { path, value, issue = path } of briefFixture("invalid")) {
    const result = await checked(await http.post(endpoint, put(input(), path, value), jar), 422);
    assert.ok(result.issues.some(item => item.path === issue), `${path}: ${JSON.stringify(result)}`);
  }
  const large = input({ rooms: Array.from({ length: 101 }, (_, index) => ({ id: `room-${index}`, type: "bath" })) });
  assert.equal((await http.post(endpoint, large, jar)).status, 422);
  const invalidJson = await fetch(base + endpoint, { method: "POST", body: "{",
    headers: { Origin: base, "Content-Type": "application/json", Cookie: `buildgen_session=${jar.buildgen_session}` } });
  assert.equal(invalidJson.status, 400);
  assert.equal((await http.post(endpoint, input(), jar, { Origin: "http://localhost:3999" })).status, 403);
  assert.equal((await http.post(endpoint, input())).status, 401);
  assert.equal((await http.post(endpoint, input(), stranger)).status, 404);
  const expired = await account();
  assert.equal((await http.post("/api/auth/logout", {}, expired)).status, 200);
  assert.equal((await http.post(endpoint, input(), expired)).status, 401);
  assert.deepEqual(await list(project, jar), []);

  const operation = input();
  operation.relationships[0] = { ...operation.relationships[0], roomA: "bedroom-west", roomB: "bath-main" };
  const responses = await Promise.all([http.post(endpoint, operation, jar), http.post(endpoint, operation, jar)]);
  assert.deepEqual(responses.map(response => response.status).sort(), [200, 201]);
  const [first, retry] = await Promise.all(responses.map(response => response.json()));
  assert.deepEqual(first, retry);
  assert.deepEqual(first.brief, canonical);
  assert.equal(first.brief.rooms[0].minAreaMm2, 12345678);
  assert.equal(first.brief.plotWidthMm, 10001);
  assert.deepEqual(await checked(await version(project, first.id, jar)), first);
  assert.equal((await version(project, first.id, stranger)).status, 404);
  assert.equal((await version(project, first.id)).status, 401);
  assert.equal((await version(project, randomUUID(), jar)).status, 404);
  assert.equal((await version(project, "bad-id", jar)).status, 422);
  assert.equal((await checked(await http.post(endpoint, { ...operation, name: "Conflicting reuse" }, jar), 409)).code,
    "confirmation_conflict");
  assert.deepEqual(await list(project, jar), [first]);
});

test("F02-02 shared decimal cases round-trip as exact canonical integers", { timeout: 30000 }, async () => {
  const jar = await account();
  const project = await create(jar, "Exact decimal cases");
  const cases = briefFixture("decimals");
  for (const { raw, kind, accepted } of cases) {
    const payload = input({ rooms: [{ id: "bath-exact", type: "bath" }], relationships: [] });
    const field = kind === "area" ? "minAreaMm2" : "minWidthMm";
    payload.rooms[0][field] = accepted ?? raw;
    const result = await checked(await http.post(url(project.id), payload, jar), accepted === null ? 422 : 201);
    if (accepted === null) {
      assert.ok(result.issues.some(issue => issue.path === `rooms.0.${field}`));
    } else {
      const reopened = await checked(await version(project, result.id, jar));
      assert.equal(reopened.brief.rooms[0][field], accepted);
    }
  }
  assert.equal((await list(project, jar)).length, cases.filter(item => item.accepted !== null).length);
});

test("F02-07–08 and F02-11 exact consumers and plan links keep the original version", { timeout: 30000 }, async t => {
  const jar = await account();
  const project = await create(jar, "Revision links");
  const other = await create(jar, "Different project");
  const endpoint = url(project.id), plan = `/api/v1/plans/${project.plans[0].id}`;
  const v1 = await checked(await http.post(endpoint, input(), jar), 201);
  const r1 = await checked(await save(plan, jar, v1, sample()), 201);
  const v2 = await checked(await http.post(endpoint, input({ name: "Revised courtyard", plotWidthMm: 11001 }), jar), 201);
  assert.equal((await checked(await http.get(plan, jar))).head.id, r1.id);
  const wrong = await checked(await http.post(url(other.id), input(), jar), 201);
  assert.equal((await checked(await save(plan, jar, wrong, sample(), r1.id), 422)).code, "unknown_brief");
  const r2 = await checked(await save(plan, jar, v2, sample(), r1.id), 201);
  assert.deepEqual(r2.geometry, r1.geometry);
  assert.equal(r2.briefVersionId, v2.id);
  assert.equal((await checked(await save(plan, jar, v1, sample(), r1.id), 409)).code, "stale_revision");
  assert.deepEqual(await checked(await http.get(`${plan}/revisions/${r1.id}`, jar)), r1);

  const networkFetch = globalThis.fetch;
  let simulated;
  t.mock.method(globalThis, "fetch", path => simulated ?? networkFetch(base + path, {
    headers: { Cookie: `buildgen_session=${jar.buildgen_session}` },
  }));
  const f01 = (projectId, id) => loadStructuredBrief(projectId, id);
  const f03 = async (projectId, id, geometryRevisionId) => ({ version: await loadStructuredBrief(projectId, id), geometryRevisionId });
  assert.deepEqual(await f01(project.id, v1.id), v1);
  assert.deepEqual(await f03(project.id, v1.id, r2.id), { version: v1, geometryRevisionId: r2.id });
  await assert.rejects(f01(other.id, v1.id), { status: 404 });
  await assert.rejects(f01(project.id, randomUUID()), { status: 404 });
  await assert.rejects(f01(project.id, "malformed"), { status: 422 });
  simulated = Response.json({ ...v1, brief: { ...v1.brief, schemaVersion: 2 } });
  await assert.rejects(f01(project.id, v1.id), /unreadable response/);
  simulated = Response.json({ ...v1, brief: briefFixture("legacy") });
  await assert.rejects(f01(project.id, v1.id), /Complete a copy of this legacy brief/);
  simulated = Response.json({ ...v2 });
  await assert.rejects(f01(project.id, v1.id), /unreadable response/);
  simulated = Response.json({ error: "Project storage is unavailable. Try again." }, { status: 503 });
  await assert.rejects(f01(project.id, v1.id), { status: 503 });
});

test("F02-10 a brief and revision seeded before migration 0004 still reopen unchanged", { timeout: 20000 }, async () => {
  const source = ".cache/f02-legacy-upgrade.json";
  let fixture;
  try {
    fixture = JSON.parse(readFileSync(source, "utf8"));
    for (const field of ["projectId", "planId", "versionId", "revisionId", "token"]) assert.ok(fixture[field], `missing ${field}`);
  } catch (cause) {
    throw new Error(`Could not load ${source}: ${cause.message}. Run the documented pre-migration seed first.`, { cause });
  }
  const jar = { buildgen_session: fixture.token };
  const project = { id: fixture.projectId };
  const old = await checked(await version(project, fixture.versionId, jar));
  assert.deepEqual(old.brief, briefFixture("legacy"));
  const planUrl = `/api/v1/plans/${fixture.planId}`;
  const plan = await checked(await http.get(planUrl, jar));
  assert.equal(plan.head.id, fixture.revisionId);
  assert.equal(plan.head.briefVersionId, old.id);
  assert.deepEqual(plan.head.geometry, sample());
  assert.ok(plan.head.warnings.some(({ message }) => /bedroom.*2|2.*bedroom/i.test(message)));
  const copy = await checked(await http.post(url(project.id), input({
    name: old.brief.name, text: old.brief.text, plotWidthMm: old.brief.plotWidthMm,
  }), jar), 201);
  assert.notEqual(copy.id, old.id);
  assert.deepEqual(await checked(await version(project, old.id, jar)), old);
  assert.deepEqual(await checked(await http.get(planUrl, jar)), plan);
});
