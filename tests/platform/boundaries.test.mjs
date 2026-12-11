import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync, existsSync } from "node:fs";
import { createHash } from "node:crypto";
import { markupFingerprints } from "./support/ui-markup.mjs";
const read = (file) => readFileSync(file, "utf8");

test("all existing styles, HTML and public assets are byte-identical to the pre-refactor baseline", () => {
  const baseline = JSON.parse(read("tests/platform/fixtures/ui-baseline.json"));
  for (const [path, hash] of Object.entries(baseline)) {
    assert.ok(existsSync(path), `UI file is missing: ${path}`);
    assert.equal(createHash("sha256").update(readFileSync(path)).digest("hex"), hash, `UI changed: ${path}`);
  }
});

test("migrated feature views retain their JSX", () => {
  const baseline = JSON.parse(read("tests/platform/fixtures/ui-markup-baseline.json"));
  for (const [original, { destinations, fingerprints }] of Object.entries(baseline)) {
    assert.deepEqual(destinations.flatMap(path => markupFingerprints(read(path))).sort(), fingerprints, `Rendered markup changed: ${original}`);
  }
});

test("React and FastAPI have independent runtime dependencies", () => {
  const frontend = JSON.parse(read("frontend/package.json"));
  assert.ok(frontend.dependencies.react && frontend.devDependencies.vite);
  assert.equal(frontend.dependencies.next, undefined);
  assert.equal(frontend.devDependencies.next, undefined);
  assert.match(read("backend/requirements.txt"), /^fastapi==/m);
  assert.match(read("backend/requirements.txt"), /^uvicorn==/m);
  assert.equal(existsSync("backend/package.json"), false);
  assert.equal(readdirSync("backend/buildgen_api").some(file => file.endsWith(".ts")), false);
});
