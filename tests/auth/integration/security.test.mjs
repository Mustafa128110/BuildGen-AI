import test, { before, after } from "node:test";
import assert from "node:assert/strict";
import { startApp, httpClient } from "../../support/app-server.mjs";
let app, f;
before(async () => { app = await startApp(); f = httpClient(app.base); });
after(async () => { await app?.stop(); });
const details = () => ({ username: "example_member", fullName: "Example Member", email: "member@example.com",
  password: "Test password 42!", confirmPassword: "Test password 42!" });

test("server validation rejects malformed identity data and injection-like syntax", async () => {
  for (const body of [{ ...details(), fullName: "<script>alert(1)</script>" }, { ...details(), confirmPassword: "different" }, { ...details(), organization: {} }]) {
    assert.equal((await f.post("/api/auth/register", body)).status, 400);
  }
  assert.equal((await f.post("/api/auth/login", { email: "' OR 1=1 --", password: "anything" })).status, 400);
});

test("invalid registration fields receive readable messages without database details", async () => {
  for (const [field, value, expected] of [
    ["username", "1no", /Start with a letter/],
    ["email", "name..here@example.com", /name@example.com/],
    ["password", "Lots of letters here", /1 number.*1 special symbol/],
    ["confirmPassword", "A different password 93!", /do not match/],
  ]) {
    const response = await f.post("/api/auth/register", { ...details(), [field]: value });
    assert.equal(response.status, 400);
    const body = await response.json();
    assert.equal(body.field, field);
    assert.match(body.error, expected);
    assert.doesNotMatch(body.error, /SQLSTATE|Traceback|accounts_/i);
  }
});

test("cross-origin, missing-origin and forged-forwarded-host writes are denied", async () => {
  for (const headers of [{ Origin: "https://evil.example" }, { Origin: "" }, { Origin: "https://evil.example", "x-forwarded-host": "evil.example" }, { "sec-fetch-site": "cross-site" }]) {
    assert.equal((await f.post("/api/auth/register", details(), {}, headers)).status, 403);
  }
});

test("request size, content-type and JSON syntax are bounded", async () => {
  assert.equal((await f.post("/api/auth/login", { email: "a@example.com", password: "a".repeat(9000) })).status, 413);
  assert.equal((await f.post("/api/auth/login", {}, {}, { "Content-Type": "text/plain" })).status, 415);
  const r = await fetch(app.base + "/api/auth/login", { method: "POST", headers: { Origin: app.base, "Content-Type": "application/json" }, body: "{bad" });
  assert.equal(r.status, 400);
});
