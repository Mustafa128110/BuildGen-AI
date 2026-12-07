import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync, existsSync } from "node:fs";
import { createHash } from "node:crypto";
import { markupFingerprints } from "./support/ui-markup.mjs";
const read = (file) => readFileSync(file, "utf8");
const files = (path) => readdirSync(path, { withFileTypes: true }).flatMap((entry) => entry.isDirectory() ? files(`${path}/${entry.name}`) : [`${path}/${entry.name}`]);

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

test("auth transport uses the public server facade and never invokes the vendor SDK directly", () => {
  for (const path of files("backend/src/routes")) {
    const source = read(path);
    assert.doesNotMatch(source, /@supabase\/|\.auth\.(signIn|signUp|verifyOtp|signOut|setSession)/, path);
    assert.match(source, /\.\.\/auth\/server\.ts/, path);
  }
});

test("frontend and backend have independent package and runtime dependencies", () => {
  const frontend = JSON.parse(read("frontend/package.json"));
  const backend = JSON.parse(read("backend/package.json"));
  assert.ok(frontend.dependencies.react && frontend.devDependencies.vite);
  assert.ok(backend.dependencies["@supabase/supabase-js"]);
  for (const pkg of [frontend, backend]) {
    const dependencies = { ...pkg.dependencies, ...pkg.devDependencies };
    assert.equal(dependencies.next, undefined);
  }
  assert.equal(frontend.dependencies["@supabase/supabase-js"], undefined);
  assert.equal(backend.dependencies.react, undefined);
  for (const path of files("backend/src").filter(file => file.endsWith(".ts"))) {
    assert.doesNotMatch(read(path), /(?:from|import)\s*['"].*(?:frontend\/|tests\/|next(?:\/|['"]))/);
  }
});
