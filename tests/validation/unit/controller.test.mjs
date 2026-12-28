
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { setTimeout as delay } from "node:timers/promises";
import test from "node:test";
import { captureValidation, readValidation, startValidation } from "../../../frontend/src/features/plan-revisions/validation-request.ts";

const geometry = JSON.parse(readFileSync(new URL(
  "../../../frontend/src/features/plan-revisions/data/two-room-plan.json", import.meta.url)));
const request = (snapshot, owner = "owner") => captureValidation(owner, "project", "plan", snapshot);
const snapshot = { kind: "draft", geometry, briefVersionId: "V1" };

function response(job, changes = {}) {
  return Response.json({
    reportSchemaVersion: 1, validatorVersion: "1.0.0", geometryFingerprint: "sha256:" + "f".repeat(64),
    projectId: job.projectId, planId: job.planId, briefVersionId: job.snapshot.briefVersionId,
    briefStatus: "structured", briefSchemaVersion: 1, subject: job.subject,
    findings: [], totals: { pass: 0, fail: 0, unknown: 0 }, ...changes,
  });
}

function intercept(t) {
  const calls = [];
  t.mock.method(globalThis, "fetch", (path, options) => new Promise(resolve => calls.push({ path, options, resolve })));
  return { async next(index) {
    while (!calls[index]) await delay(5);
    return calls[index];
  } };
}

test("AT10: exact snapshot and generation gate both late success and late error", { timeout: 5000 }, async t => {
  const fetch = intercept(t);
  const replies = [];
  const accept = value => replies.push(value);
  const original = request({ ...snapshot, kind: "candidate", candidateId: "source" });
  const cancelOld = startValidation(original, 0, accept);
  const old = await fetch.next(0);
  const edited = request({ ...snapshot, candidateId: "source", geometry: { ...geometry, openings: [] } });
  assert.deepEqual(readValidation(edited, 0, { request: original, generation: 0, state: { status: "ready" } }),
    { status: "checking" });
  cancelOld();
  assert.ok(old.options.signal.aborted);
  const cancelEdited = startValidation(edited, 0, accept);
  const second = await fetch.next(1);
  const changed = request({ ...snapshot, briefVersionId: "V2" });
  cancelEdited();
  const cancelChanged = startValidation(changed, 0, accept);
  t.after(cancelChanged);
  const third = await fetch.next(2);
  third.resolve(response(changed));
  await delay(0);
  old.resolve(response(original));
  second.resolve(Response.json({ error: "late 503" }, { status: 503 }));
  await delay(0);
  assert.equal(replies.length, 1);
  assert.equal(readValidation(changed, 0, replies[0]).status, "ready");
  assert.equal(readValidation(changed, 1, replies[0]).status, "checking");
  assert.equal(readValidation(request(changed.snapshot, "another owner"), 0, replies[0]).status, "checking");
});

test("AT10: retry keeps the original token/body and rejects a wrong brief or subject", { timeout: 5000 }, async t => {
  const fetch = intercept(t);
  const suppliedToken = crypto.randomUUID();
  const studioDraft = { ...snapshot, draftToken: suppliedToken, candidateId: "source", baseRevisionId: "base" };
  const job = request(studioDraft);
  assert.equal(request(studioDraft).subject.draftToken, suppliedToken);
  assert.equal(job.subject.candidateId, "source");
  assert.equal(job.subject.baseRevisionId, "base");
  const replies = [];
  const accept = value => replies.push(value);
  startValidation(job, 0, accept);
  const initial = await fetch.next(0);
  initial.resolve(Response.json({ error: "Storage unavailable." }, { status: 503 }));
  await delay(0);
  assert.deepEqual(readValidation(job, 0, replies[0]), { status: "error", message: "Storage unavailable.", structural: false });

  startValidation(job, 1, accept);
  const retry = await fetch.next(1);
  assert.equal(initial.options.body, retry.options.body);
  retry.resolve(response(job, { briefVersionId: "V2" }));
  await delay(0);
  assert.equal(readValidation(job, 1, replies[1]).status, "error");

  startValidation(job, 2, accept);
  const next = await fetch.next(2);
  next.resolve(response(job, { subject: { ...job.subject, draftToken: "wrong" } }));
  await delay(0);
  assert.equal(readValidation(job, 2, replies[2]).status, "error");
});
