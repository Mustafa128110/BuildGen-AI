import test, { before, after } from "node:test";
import assert from "node:assert/strict";
import { httpClient, startApp } from "../../support/app-server.mjs";

let app, http;
before(async () => { app = await startApp(); http = httpClient(app.base); });
after(async () => { await app?.stop(); });

test("account endpoints decline valid requests without issuing session cookies", async () => {
  const email = "member@example.com", password = "Example password 42!";
  const requests = {
    login: { email, password },
    register: { username: "example_member", email, password, confirmPassword: password, fullName: "Example Member" },
    "send-otp": { email },
    "verify-otp": { email, token: "123456" },
  };
  for (const [action, body] of Object.entries(requests)) {
    const response = await http.post(`/api/auth/${action}`, body);
    assert.equal(response.status, 503);
    assert.equal((await response.json()).success, false);
    assert.deepEqual(response.headers.getSetCookie(), []);
  }
});

test("legacy cookies cannot grant member access and are expired", async () => {
  const cookies = { buildgen_access: "legacy", buildgen_refresh: "legacy", buildgen_remember: "1" };
  for (const base of [app.base, app.backendBase]) {
    const response = await httpClient(base).get("/api/auth/session", cookies);
    assert.equal(response.status, 503);
    assert.equal((await response.json()).user, null);
    const expired = response.headers.getSetCookie();
    assert.equal(expired.length, 4);
    for (const cookie of expired) assert.match(cookie, /Max-Age=0/i);
  }
  const sessionHead = await fetch(app.backendBase + "/api/auth/session", { method: "HEAD" });
  assert.equal(sessionHead.status, 503);
  assert.equal(await sessionHead.text(), "");

  for (const path of ["/dashboard", "/projects", "/studio", "/cad", "/requirements", "/studio/nested"]) {
    const response = await http.get(path, cookies);
    assert.equal(response.status, 307);
    assert.equal(new URL(response.headers.get("location"), app.base).pathname, "/sign-in");
  }
  for (const path of ["/", "/sign-in", "/login"]) {
    assert.equal((await http.get(path)).status, 200);
  }
});

test("confirmation links cannot authenticate and sign-out expires legacy cookies", async () => {
  const confirm = await http.get("/auth/confirm?token_hash=old&type=signup");
  assert.equal(confirm.status, 303);
  assert.equal(confirm.headers.get("location"), "/sign-in?error=confirmation");
  assert.deepEqual(confirm.headers.getSetCookie(), []);
  const logout = await http.post("/api/auth/logout", {});
  assert.equal(logout.status, 200);
  assert.equal(logout.headers.getSetCookie().length, 4);
  for (const cookie of logout.headers.getSetCookie()) assert.match(cookie, /Max-Age=0/i);
});
