import assert from "node:assert/strict";

const candidate = process.env.BUILDGEN_AUTH_TEST_ORIGIN;
assert.ok(candidate, "Set BUILDGEN_AUTH_TEST_ORIGIN to a disposable local BuildGen stack");
const origin = new URL(candidate);
assert.ok(["localhost", "127.0.0.1"].includes(origin.hostname), "Auth tests require a local test stack");
export const base = origin.origin;
