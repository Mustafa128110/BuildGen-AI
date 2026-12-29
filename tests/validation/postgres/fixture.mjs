
import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { readFileSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { http } from "../../plan-revisions/postgres/fixture.mjs";

export const v1 = JSON.parse(readFileSync(new URL("../fixtures/v1.json", import.meta.url), "utf8"));
export const v2 = {
  ...v1, name: "F03 two-room brief V2",
  rooms: [v1.rooms[0], { ...v1.rooms[1], minWidthMm: 3501 }],
};

export async function read(response, expected = 200) {
  assert.equal(response.status, expected, await response.clone().text());
  return response.json();
}

export async function project(jar) {
  return read(await http.post("/api/v1/projects", { name: "F03 acceptance" }, jar), 201);
}

export async function confirm(id, payload, jar) {
  return read(await http.post(`/api/v1/projects/${id}/brief-versions`,
    payload.schemaVersion === 1 ? { ...payload, confirmationId: randomUUID() } : payload, jar), 201);
}

export function draft(geometry, briefVersionId, pointers = {}) {
  return { geometry, briefVersionId, draftToken: randomUUID(), ...pointers };
}

export function finding(report, checkId, subjectKey) {
  const item = report.findings.find(item => item.checkId === checkId && item.subjectKey === subjectKey);
  assert.ok(item, `Missing ${checkId} / ${subjectKey}`);
  return item;
}

export function sql(input) {
  const args = ["compose", "-p", "buildgen-f03-test", "-f", "compose.yaml",
    "-f", "tests/validation/postgres/compose.test.yaml", "exec", "-T", "db",
    "psql", "-XqAt", "-v", "ON_ERROR_STOP=1", "-U", "buildgen", "-d", "buildgen"];
  const result = spawnSync("docker", args, { encoding: "utf8", input });
  assert.equal(result.status, 0, result.error?.message ?? result.stderr);
  return result.stdout.trim();
}

export function uuid(id) {
  assert.match(id, /^[0-9a-f-]{36}$/i);
  return `'${id}'::uuid`;
}

export function jsonb(value) {
  return "'" + JSON.stringify(value).replaceAll("'", "''") + "'::jsonb";
}
