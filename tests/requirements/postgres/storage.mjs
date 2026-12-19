import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { setTimeout as delay } from "node:timers/promises";
import { randomUUID } from "node:crypto";
import { account, http } from "../../plan-revisions/postgres/fixture.mjs";
import { briefFixture } from "../fixtures/read.mjs";

const compose = ["compose", "-p", "buildgen-geometry-test", "-f", "compose.yaml", "-f", ".cache/geometry-test.yaml"];
const docker = (args, options = {}) => {
  const result = spawnSync("docker", [...compose, ...args], { encoding: "utf8", ...options });
  assert.ifError(result.error);
  return result;
};

for (const mutation of [
  "UPDATE buildgen_design.brief_versions SET brief = '{}'::jsonb WHERE false;",
  "DELETE FROM buildgen_design.brief_versions WHERE false;",
]) {
  const denied = docker(["exec", "-T", "db", "psql", "-Xq", "-v", "ON_ERROR_STOP=1",
    "-U", "buildgen", "-d", "buildgen"], { input: `SET ROLE buildgen_app;\n${mutation}\n` });
  assert.notEqual(denied.status, 0);
  assert.match(denied.stderr, /permission denied for table brief_versions/);
  console.log(denied.stderr.trim());
}

const jar = await account();
const response = await http.post("/api/v1/projects", { name: "Storage outage test" }, jar);
assert.equal(response.status, 201);
const project = await response.json();
const projectUrl = `/api/v1/projects/${project.id}`;
const payload = { ...briefFixture("canonical"), confirmationId: randomUUID() };
try {
  const stopped = docker(["stop", "db"]);
  assert.equal(stopped.status, 0, stopped.stderr);
  const failed = await http.post(projectUrl + "/brief-versions", payload, jar);
  assert.equal(failed.status, 503);
  assert.deepEqual(await failed.json(), {
    code: "storage_unavailable", error: "Project storage is unavailable. Try again.",
  });
  console.log("During a disposable database outage, confirmation returned 503 storage_unavailable.");
} finally {
  const started = docker(["up", "-d", "--wait", "db"]);
  assert.equal(started.status, 0, started.stderr);
}
let stored;
for (let attempt = 0; attempt < 12; attempt++) {
  stored = await http.get(projectUrl, jar, { Connection: "close" }).catch(() => null);
  if (stored?.status === 200) break;
  await delay(500);
}
assert.ok(stored, "Project API did not reconnect after database recovery");
assert.equal(stored.status, 200);
assert.deepEqual((await stored.json()).briefVersions, []);
const retried = await http.post(projectUrl + "/brief-versions", payload, jar);
assert.equal(retried.status, 201);
console.log("The failed confirmation left zero versions and retry after recovery committed one.");
