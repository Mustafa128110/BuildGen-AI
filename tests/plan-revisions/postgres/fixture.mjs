import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { randomUUID } from "node:crypto";
import { readFileSync } from "node:fs";
import { httpClient } from "../../support/app-server.mjs";

const target = process.env.BUILDGEN_GEOMETRY_TEST_ORIGIN;
assert.ok(target, "Set BUILDGEN_GEOMETRY_TEST_ORIGIN to a disposable local Compose stack");
const origin = new URL(target);
assert.ok(["localhost", "127.0.0.1"].includes(origin.hostname) && origin.port && origin.port !== "3000",
  "Use the disposable test stack on a separate loopback port");
export const base = origin.origin;
export const http = httpClient(base);
export const sample = () => JSON.parse(readFileSync(new URL(
  "../../../frontend/src/features/plan-revisions/data/two-room-plan.json", import.meta.url), "utf8"));
export const briefInput = { name: "Two-room requirements", plotWidthMm: 10000, plotDepthMm: 8000,
  requiredRoomTypes: ["living", "kitchen"] };

export async function account() {
  const id = randomUUID().replaceAll("-", "");
  const email = `geometry-${id}@example.test`;
  const password = "Geometry project test 14!";
  const response = await http.post("/api/auth/register", {
    username: `plan_${id.slice(0, 20)}`, fullName: "Plan Test Member", email, password, confirmPassword: password,
  });
  assert.equal(response.status, 201);
  const signedIn = await http.post("/api/auth/login", { identifier: email, password });
  assert.equal(signedIn.status, 200);
  const cookie = signedIn.headers.getSetCookie().find(value => value.startsWith("buildgen_session="));
  assert.ok(cookie, "Login must issue a session cookie");
  return { buildgen_session: cookie.split(";", 1)[0].split("=")[1] };
}

export async function projectWithBrief(jar, name = "Geometry acceptance") {
  const created = await http.post("/api/v1/projects", { name }, jar);
  assert.equal(created.status, 201);
  const project = await created.json();
  const confirmed = await http.post(`/api/v1/projects/${project.id}/brief-versions`, briefInput, jar);
  assert.equal(confirmed.status, 201);
  const brief = await confirmed.json();
  return { project, brief, planUrl: `/api/v1/plans/${project.plans[0].id}` };
}

export const save = (url, jar, brief, geometry, baseRevisionId = null) =>
  http.post(`${url}/revisions`, { baseRevisionId, briefVersionId: brief.id, geometry }, jar);

export function sql(input) {
  const project = process.env.BUILDGEN_GEOMETRY_TEST_COMPOSE_PROJECT ?? "buildgen-geometry-test";
  const override = process.env.BUILDGEN_GEOMETRY_TEST_COMPOSE_OVERRIDE ?? ".cache/geometry-test.yaml";
  assert.ok(project.startsWith("buildgen-") && project.endsWith("-test"), "Use a disposable Compose test project");
  const args = ["compose", "-p", project, "-f", "compose.yaml", "-f", override, "exec", "-T", "db",
    "psql", "-XqAt", "-v", "ON_ERROR_STOP=1", "-U", "buildgen", "-d", "buildgen"];
  const result = spawnSync("docker", args, { encoding: "utf8", input });
  assert.equal(result.status, 0, result.error?.message ?? result.stderr);
  return result.stdout.trim();
}
