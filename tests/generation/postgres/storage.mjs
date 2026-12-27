import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { randomUUID } from "node:crypto";
import { readFileSync } from "node:fs";
import { account, base, http } from "../../plan-revisions/postgres/fixture.mjs";
import { waitForF01Api } from "./ready.mjs";

const composeArgs = ["compose", "-p", "buildgen-f01-test", "-f", "compose.yaml", "-f", ".cache/f01-test.yaml"];
assert.equal(new URL(base).port, "3101", "Use the documented disposable F01 stack");
function sql(input) {
  const result = spawnSync("docker", [...composeArgs, "exec", "-T", "db", "psql", "-XqAt", "-v", "ON_ERROR_STOP=1",
  "-U", "buildgen", "-d", "buildgen"], { encoding: "utf8", input });
  assert.equal(result.status, 0, result.error?.message ?? result.stderr);
  return result.stdout.trim();
}

const info = JSON.parse(sql(`
    BEGIN READ ONLY;
    SELECT json_build_object(
        'postgresVersion', current_setting('server_version_num'),
        'migrationInstalled', EXISTS (SELECT 1 FROM public.buildgen_migrations WHERE version = 5),
        'selectSource', has_table_privilege('buildgen_app', 'buildgen_design.floor_plan_candidates', 'SELECT'),
        'insertSource', has_table_privilege('buildgen_app', 'buildgen_design.floor_plan_candidates', 'INSERT'),
        'updateSource', has_table_privilege('buildgen_app', 'buildgen_design.floor_plan_candidates', 'UPDATE'),
        'deleteSource', has_table_privilege('buildgen_app', 'buildgen_design.floor_plan_candidates', 'DELETE'),
        'canCreateSchemaObjects', has_schema_privilege('buildgen_app', 'buildgen_design', 'CREATE'),
        'candidateCount', (SELECT count(*) FROM buildgen_design.floor_plan_candidates),
        'linkedRevisionCount', (SELECT count(*) FROM buildgen_design.plan_revisions WHERE candidate_id IS NOT NULL)
    );
    COMMIT;
`));
assert.deepEqual({
  postgresVersion: info.postgresVersion,
  migrationInstalled: info.migrationInstalled,
  selectSource: info.selectSource,
  insertSource: info.insertSource,
  updateSource: info.updateSource,
  deleteSource: info.deleteSource,
  canCreateSchemaObjects: info.canCreateSchemaObjects,
}, {
  postgresVersion: "180007", migrationInstalled: true, selectSource: true, insertSource: true,
  updateSource: false, deleteSource: false, canCreateSchemaObjects: false,
});
assert.ok(info.candidateCount > 0 && info.linkedRevisionCount > 0, "Run F01 PostgreSQL acceptance before checking stored rows");
console.log("PostgreSQL 18.7, migration 0005, append-only source grants, and persisted source links verified.");

await waitForF01Api();
const brief = JSON.parse(readFileSync(new URL("../../requirements/fixtures/canonical.json", import.meta.url)));
const expectedUUID = /^[a-f0-9-]{36}$/i;
const quotedId = id => {
  assert.match(id, expectedUUID);
  return `'${id}'::uuid`;
};
const rowCount = (table, planId) => Number(sql(`SELECT count(*) FROM buildgen_design.${table} WHERE plan_id = ${quotedId(planId)};`));

async function check(response, status) {
  assert.equal(response.status, status, await response.clone().text());
  return response.json();
}

const jar = await account();
const project = await check(await http.post("/api/v1/projects", { name: "F01 exact brief storage faults" }, jar), 201);
const planId = project.plans[0].id;
const briefPath = `/api/v1/projects/${project.id}/brief-versions`;
const candidatePath = `/api/v1/plans/${planId}/candidates`;
const original = await check(await http.post(briefPath, { ...brief, confirmationId: randomUUID() }, jar), 201);
const legacy = await check(await http.post(briefPath, {
  name: "Legacy F01 storage fixture", plotWidthMm: 10001, plotDepthMm: 8000, requiredRoomTypes: ["bedroom"],
}, jar), 201);
const operation = (briefVersionId = original.id) => ({ requestId: randomUUID(), briefVersionId, baseRevisionId: null });
const authorized = operation();
const candidate = await check(await http.post(candidatePath, authorized, jar), 201);
const sourcePath = candidatePath + "/" + candidate.candidateId;
const subscription = process.env.BUILDGEN_F01_STUB_ORIGIN;
const callCount = async () => subscription
  ? (await check(await fetch(new URL("/test/calls", subscription)), 200)).length : null;
const beforeFaults = await callCount();
assert.equal((await check(await http.post(candidatePath, operation(legacy.id), jar), 422)).code, "legacy_brief");

for (const [change, code] of [
  ["'{\"schemaVersion\":2}'::jsonb", "unsupported_brief"],
  ["'{\"rooms\":[]}'::jsonb", "malformed_brief"],
]) {
  try {
    sql(`UPDATE buildgen_design.brief_versions SET brief = brief || ${change} WHERE id = ${quotedId(original.id)};`);
    assert.equal((await check(await http.post(candidatePath, operation(), jar), 422)).code, code);
    assert.equal((await check(await http.get(sourcePath, jar), 422)).code, code);
  } finally {
    const saved = JSON.stringify(original.brief).replaceAll("'", "''");
    sql(`UPDATE buildgen_design.brief_versions SET brief = '${saved}'::jsonb WHERE id = ${quotedId(original.id)};`);
  }
}

try {
  sql("REVOKE SELECT ON buildgen_design.brief_versions FROM buildgen_app;");
  assert.equal((await check(await http.post(candidatePath, operation(), jar), 503)).code, "storage_unavailable");
  assert.equal((await check(await http.get(sourcePath, jar), 503)).code, "storage_unavailable");
} finally {
  sql("GRANT SELECT ON buildgen_design.brief_versions TO buildgen_app;");
}

assert.equal(await callCount(), beforeFaults);
if (subscription) {
  const incompatible = await check(await http.post(briefPath, {
    ...brief, plotWidthMm: 10002, text: "f01:invalid:" + randomUUID(), confirmationId: randomUUID(),
  }, jar), 201);
  const unfulfilled = await check(await http.post(candidatePath, operation(incompatible.id), jar), 422);
  assert.equal(unfulfilled.code, "no_usable_layout");
}
assert.equal(rowCount("floor_plan_candidates", planId), 1);
assert.equal(rowCount("plan_revisions", planId), 0);
assert.equal((await check(await http.get(sourcePath, jar), 200)).candidateId, candidate.candidateId);
console.log("Brief faults blocked provider work and candidate reads recovered after restoring SELECT.");
console.log("Rejected requests left the candidate and revision row counts unchanged.");
