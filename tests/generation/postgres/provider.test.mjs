import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { readFileSync } from "node:fs";
import { setTimeout as delay } from "node:timers/promises";
import test from "node:test";
import { account, http, sample } from "../../plan-revisions/postgres/fixture.mjs";
import { waitForF01Api } from "./ready.mjs";

const origin = process.env.BUILDGEN_F01_STUB_ORIGIN && new URL(process.env.BUILDGEN_F01_STUB_ORIGIN);
if (origin) assert.ok(["127.0.0.1", "localhost"].includes(origin.hostname) && origin.port === "3102");
const brief = JSON.parse(readFileSync(new URL("../../requirements/fixtures/canonical.json", import.meta.url)));
assert.ok(origin, "Set BUILDGEN_F01_STUB_ORIGIN to the disposable Compose loopback provider");
const testOptions = { timeout: 30000 };
const request = (version, baseRevisionId = null) => ({ briefVersionId: version.id, baseRevisionId, requestId: randomUUID() });

async function checked(result, status) {
  const response = await result;
  assert.equal(response.status, status, await response.clone().text());
  return response.json();
}

async function setup() {
  const jar = await account();
  const project = await checked(http.post("/api/v1/projects", { name: "F01 transport acceptance" }, jar), 201);
  const plan = "/api/v1/plans/" + project.plans[0].id;
  return {
    jar, plan, candidates: plan + "/candidates",
    confirm(data) {
      return checked(http.post(`/api/v1/projects/${project.id}/brief-versions`,
        { ...data, confirmationId: randomUUID() }, jar), 201);
    },
  };
}

async function calls() {
  return checked(fetch(new URL("/test/calls", origin)), 200);
}

async function waitForCall(note, completion) {
  const deadline = Date.now() + 5000;
  while (Date.now() < deadline) {
    const call = (await calls()).find(body => JSON.parse(body.messages[1].content).text === note);
    if (call) return call;
    await delay(30);
  }
  assert.fail("Provider never observed the exact brief: " + (await completion).status);
}

await waitForF01Api();

test("transport sees exact V1, deduplicates an in-flight operation and retains the original base after a concurrent save", testOptions, async () => {
  const { jar, plan, candidates, confirm } = await setup();
  const text = "f01:hold:" + randomUUID();
  const v1 = await confirm({ ...brief, text });
  const v2 = await confirm({ ...brief, name: "Newer requirements", plotWidthMm: 11001, text: "Distinct notes" });
  const operation = request(v1);
  const outsider = await account();
  const forbidden = await checked(http.post(candidates, operation, outsider), 404);
  const missing = await checked(http.post(candidates, { ...operation, briefVersionId: randomUUID() }, jar), 404);
  assert.deepEqual(forbidden, missing);
  await checked(http.post(candidates, operation, jar, { Origin: "https://example.test" }), 403);
  await checked(http.post(candidates, operation), 401);
  assert.equal((await calls()).filter(call => JSON.parse(call.messages[1].content).text === text).length, 0);
  const work = http.post(candidates, operation, jar);
  let saved;
  try {
    const call = await waitForCall(text, work);
    assert.equal(call.model, "Qwen/Qwen2.5-7B-Instruct");
    assert.deepEqual(JSON.parse(call.messages[1].content), v1.brief);
    const pending = await checked(http.post(candidates, operation, jar), 409);
    assert.equal(pending.code, "candidate_pending");
    saved = await checked(http.post(plan + "/revisions", {
      baseRevisionId: null, briefVersionId: v2.id, geometry: sample(),
    }, jar), 201);
  } finally {
    await fetch(new URL("/test/release?case=" + text, origin), { method: "POST" });
  }
  const source = await checked(work, 201);
  assert.equal(source.briefVersionId, v1.id);
  assert.equal(source.baseRevisionId, null);
  assert.equal(source.currentRevisionId, saved.id);
  assert.equal(source.provenance.loopbackTest, true);
  assert.deepEqual(await checked(http.post(candidates, operation, jar), 200), source);
  const stale = await checked(http.post(candidates, request(v1), jar), 409);
  assert.equal(stale.code, "stale_candidate_request");
  assert.equal((await calls()).filter(call => JSON.parse(call.messages[1].content).text === text).length, 1);
});

test("loopback invalid, unavailable and late output use an honestly labelled fallback", testOptions, async () => {
  const { jar, plan, candidates, confirm } = await setup();
  for (const [mode, reason] of [["invalid", "unusable_output"], ["unavailable", "unavailable"], ["timeout", "timed_out"]]) {
    const version = await confirm({ ...brief, text: `f01:${mode}:${randomUUID()}` });
    const operation = request(version);
    const start = Date.now();
    const source = await checked(http.post(candidates, operation, jar), 201);
    assert.ok(Date.now() - start < 12000);
    assert.equal(source.method, "retrieved");
    assert.equal(source.provenance.fallbackReason, reason);
    assert.equal(source.geometry.openings[0].wallId, "partition-bath");
    if (mode === "timeout") {
      await fetch(new URL("/test/release?case=" + version.brief.text, origin), { method: "POST" });
    }
    assert.deepEqual(await checked(http.post(candidates, operation, jar), 200), source);
  }
  const unmatched = await confirm({ ...brief, plotWidthMm: 10002, text: "f01:invalid:" + randomUUID() });
  const missing = await checked(http.post(candidates, request(unmatched), jar), 422);
  assert.equal(missing.code, "no_usable_layout");
  assert.deepEqual((await checked(http.get(plan, jar), 200)).history, []);
});
