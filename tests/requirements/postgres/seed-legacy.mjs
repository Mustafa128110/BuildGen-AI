import assert from "node:assert/strict";
import { randomBytes, createHash } from "node:crypto";
import { spawnSync } from "node:child_process";
import { writeFileSync } from "node:fs";
import { briefFixture } from "../fixtures/read.mjs";

const files = ["-p", "buildgen-geometry-test", "-f", "compose.yaml", "-f", ".cache/geometry-test.yaml"];
const token = randomBytes(32).toString("base64url");
const digest = createHash("sha256").update(token).digest("hex");
const literal = value => `'${JSON.stringify(value).replaceAll("'", "''")}'::jsonb`;
const geometrySource = new URL("../../../frontend/src/features/plan-revisions/data/two-room-plan.json", import.meta.url);
const { readFileSync } = await import("node:fs");
const geometry = JSON.parse(readFileSync(geometrySource, "utf8"));
const result = spawnSync("docker", ["compose", ...files, "exec", "-T", "db", "psql", "-XqAt", "-v", "ON_ERROR_STOP=1",
  "-U", "buildgen", "-d", "buildgen"], {
  encoding: "utf8",
  input: `
    BEGIN;
    DO $$ BEGIN
      IF (SELECT array_agg(version ORDER BY version) FROM public.buildgen_migrations) <> ARRAY[1,2,3]
        OR EXISTS (SELECT 1 FROM public.buildgen_migrations WHERE version = 4) THEN
        RAISE EXCEPTION 'Expected disposable database at migrations 1–3';
      END IF;
    END $$;
    INSERT INTO buildgen_auth.accounts (email, full_name, organization, password_hash)
    VALUES ('legacy-upgrade@example.test','Legacy fixture','Requirements test','fixture session only') RETURNING id AS account_id \\gset
    INSERT INTO buildgen_auth.sessions (token_digest, account_id, expires_at)
    VALUES (decode('${digest}', 'hex'), :'account_id', now() + interval '1 day');
    INSERT INTO buildgen_design.projects (owner_id, name)
    VALUES (:'account_id', 'Legacy upgrade') RETURNING id AS project_id \\gset
    INSERT INTO buildgen_design.plans (project_id, name)
    VALUES (:'project_id', 'Main plan') RETURNING id AS plan_id \\gset
    INSERT INTO buildgen_design.brief_versions (project_id, brief)
    VALUES (:'project_id', ${literal(briefFixture("legacy"))}) RETURNING id AS brief_id \\gset
    INSERT INTO buildgen_design.plan_revisions (project_id, plan_id, revision_number, brief_version_id, author_id, geometry)
    VALUES (:'project_id', :'plan_id', 1, :'brief_id', :'account_id', ${literal(geometry)}) RETURNING id AS revision_id \\gset
    UPDATE buildgen_design.plans SET head_revision_id = :'revision_id' WHERE id = :'plan_id';
    SELECT json_build_object('projectId', :'project_id', 'planId', :'plan_id',
      'versionId', :'brief_id', 'revisionId', :'revision_id');
    COMMIT;
  `,
});
assert.ifError(result.error);
assert.equal(result.status, 0, result.stderr);
const identities = JSON.parse(result.stdout);
writeFileSync(".cache/f02-legacy-upgrade.json", JSON.stringify({ ...identities, token }));
console.log("Seeded legacy brief, geometry and revision before migration 0004.");
