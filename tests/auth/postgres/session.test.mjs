import test from "node:test";
import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { httpClient } from "../../support/app-server.mjs";
import { base } from "./endpoint.mjs";

const http = httpClient(base);
const password = "  Passphrase for testing 72!  ";

function details() {
  const id = randomUUID();
  return { username: `member_${id.slice(0, 16).replaceAll("-", "")}`, email: `account-${id}@example.test`, password, confirmPassword: password, fullName: "Example Member", organization: "Test Studio" };
}

function sessionCookie(response) {
  const cookie = response.headers.getSetCookie().find(value => value.startsWith("buildgen_session="));
  assert.ok(cookie);
  assert.match(cookie, /HttpOnly/i);
  assert.match(cookie, /SameSite=Lax/i);
  return cookie;
}

function cookieJar(cookie) {
  return { buildgen_session: cookie.split(";", 1)[0].split("=")[1] };
}

test("duplicate username and email each receive a field-specific error without changing the password", async () => {
  const input = details();
  const response = await http.post("/api/auth/register", input);
  assert.equal(response.status, 201);
  assert.deepEqual(response.headers.getSetCookie(), []);
  const alternative = "A different example password 5!";
  const other = { ...details(), password: alternative, confirmPassword: alternative };
  for (const [field, value, expected] of [
    ["username", input.username.toUpperCase(), /username is already taken/],
    ["email", input.email.toUpperCase(), /email is already registered/],
  ]) {
    const duplicate = await http.post("/api/auth/register", { ...other, [field]: value });
    assert.equal(duplicate.status, 409);
    const body = await duplicate.json();
    assert.equal(body.field, field);
    assert.match(body.error, expected);
    assert.doesNotMatch(body.error, /SQLSTATE|Traceback|accounts_/i);
    assert.deepEqual(duplicate.headers.getSetCookie(), []);
  }

  for (const wrong of [password.trim(), alternative]) {
    const rejected = await http.post("/api/auth/login", { email: input.email, password: wrong });
    assert.equal(rejected.status, 401);
    assert.deepEqual(rejected.headers.getSetCookie(), []);
  }
  const signedIn = await http.post("/api/auth/login", { identifier: input.username.toUpperCase(), password });
  assert.equal(signedIn.status, 200);
  const { user } = await signedIn.json();
  assert.equal(user.email, input.email);
  assert.equal(user.username, input.username);
  assert.equal(user.name, input.fullName);
  assert.equal(Object.hasOwn(user, "password"), false);
  assert.equal(Object.hasOwn(user, "password_hash"), false);
  await http.post("/api/auth/logout", {}, cookieJar(sessionCookie(signedIn)));
});

test("concurrent registrations cannot reserve the same normalized username", async () => {
  const first = details(), second = { ...details(), username: first.username.toUpperCase() };
  const responses = await Promise.all([first, second].map(input => http.post("/api/auth/register", input)));
  assert.deepEqual(responses.map(response => response.status).sort(), [201, 409]);
  const conflict = responses.find(response => response.status === 409);
  assert.equal((await conflict.json()).field, "username");
});

test("login rotates the cookie, member access requires it, and logout revokes it", async () => {
  const input = details();
  const login = { email: input.email, password };
  assert.equal((await http.post("/api/auth/register", input)).status, 201);
  assert.equal((await http.get("/studio")).status, 307);
  const first = await http.post("/api/auth/login", login);
  assert.equal(first.status, 200);
  const firstCookie = sessionCookie(first);
  assert.doesNotMatch(firstCookie, /Max-Age=/i);
  assert.equal((await http.get("/studio", cookieJar(firstCookie))).status, 200);

  const second = await http.post("/api/auth/login", { ...login, remember: true }, cookieJar(firstCookie));
  assert.equal(second.status, 200);
  const secondCookie = sessionCookie(second);
  assert.match(secondCookie, /Max-Age=2592000/i);
  assert.notEqual(cookieJar(firstCookie).buildgen_session, cookieJar(secondCookie).buildgen_session);
  assert.equal((await http.get("/api/auth/session", cookieJar(firstCookie))).status, 401);
  assert.equal((await http.get("/api/auth/session", cookieJar(secondCookie))).status, 200);
  assert.equal((await http.post("/api/auth/logout", {}, cookieJar(secondCookie))).status, 200);
  assert.equal((await http.get("/api/auth/session", cookieJar(secondCookie))).status, 401);
  assert.equal((await http.get("/studio", cookieJar(secondCookie))).status, 307);
});

test("username and email share a login attempt limit and OTP cannot create a session", async () => {
  const input = details();
  assert.equal((await http.post("/api/auth/register", input)).status, 201);
  for (let attempt = 0; attempt < 10; attempt++) {
    const identifier = attempt % 2 === 0 ? input.username : input.email;
    assert.equal((await http.post("/api/auth/login", { identifier, password: "Wrong example password!" })).status, 401);
  }
  assert.equal((await http.post("/api/auth/login", { email: input.email, password })).status, 429);
  const otp = await http.post("/api/auth/verify-otp", { email: input.email, token: "123456" });
  assert.equal(otp.status, 503);
  assert.deepEqual(otp.headers.getSetCookie(), []);
});
