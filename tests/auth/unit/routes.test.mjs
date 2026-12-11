import test from "node:test";
import assert from "node:assert/strict";
import { safeReturnTo } from "../../../frontend/src/lib/return-to.ts";
import { isMemberPath } from "../../../frontend/src/lib/feature-registry.ts";

test("all member routes and aliases are identified", () => {
  for (const path of ["/studio", "/cad", "/dashboard", "/projects", "/requirements", "/studio/nested"]) assert.equal(isMemberPath(path), true);
  for (const path of ["/", "/about", "/sign-in", "/studioevil"]) assert.equal(isMemberPath(path), false);
});

test("return destinations cannot redirect off site or into public/auth routes", () => {
  for (const next of [null, "https://evil.example/studio", "//evil.example/studio", "/\\evil.example/studio", "javascript:alert(1)", "/sign-in", "/api/auth/login", "/studio/%2f%2fevil", "/studio\n", "/studio/../../about"]) assert.equal(safeReturnTo(next), "/dashboard");
  assert.equal(safeReturnTo("/studio?project=example"), "/studio?project=example");
  assert.equal(safeReturnTo("/projects"), "/projects");
});
