import test from "node:test";
import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { launchBrowser } from "../../support/browser.mjs";
import { base } from "./endpoint.mjs";

test("a member can register, sign in, open Studio, and sign out", { timeout: 45000 }, async (t) => {
  const browser = await launchBrowser();
  t.after(() => browser.close());
  const context = await browser.createBrowserContext();
  const page = await context.newPage();
  await page.setRequestInterception(true);
  page.on("request", request => request.url().startsWith(base + "/") ? request.continue() : request.abort());

  const email = `browser-${randomUUID()}@example.test`;
  const username = `browser_${randomUUID().slice(0, 12).replaceAll("-", "")}`;
  const password = "  Browser test passphrase 48!  ";
  await page.goto(base + "/sign-in?mode=signup&next=%2Fstudio", { waitUntil: "networkidle0" });
  await page.waitForSelector("fieldset:not([disabled]) #email");
  await page.type("#fullName", "Browser Member");
  await page.type("#username", username);
  await page.type("#email", "missing-at.example.test");
  await page.type("#password", password);
  await page.type("#confirmPassword", password);
  await page.click('button[type="submit"]');
  await page.waitForFunction(() => document.querySelector('[role="alert"]')?.textContent.includes("name@example.com"));
  assert.equal(await page.$eval("#email", element => element.getAttribute("aria-describedby")), "auth-notice");
  assert.equal(await page.$eval("#email", element => getComputedStyle(element).borderTopColor), "rgb(180, 35, 24)");
  assert.equal(await page.$eval("#auth-notice", element => getComputedStyle(element).color), "rgb(141, 32, 24)");
  await page.locator("#email").fill(email);
  await page.locator("#password").fill("Long test password");
  await page.locator("#confirmPassword").fill("Long test password");
  await page.click('button[type="submit"]');
  await page.waitForFunction(() => document.querySelector('[role="alert"]')?.textContent.includes("1 special symbol"));
  assert.equal(await page.$eval("#password", element => element.getAttribute("aria-invalid")), "true");
  await page.locator("#password").fill(password);
  await page.locator("#confirmPassword").fill(password);
  await page.click('button[type="submit"]');
  await page.waitForFunction(() => new URLSearchParams(location.search).get("registered") === "1");
  assert.equal((await context.cookies()).some(({ name }) => name === "buildgen_session"), false);
  await page.locator("#email").fill(username);
  await page.type("#password", password);
  await Promise.all([
    page.waitForNavigation({ waitUntil: "networkidle0" }),
    page.click('button[type="submit"]'),
  ]);
  assert.equal(new URL(page.url()).pathname, "/studio");
  assert.ok((await context.cookies()).some(cookie => cookie.name === "buildgen_session" && cookie.httpOnly));
  assert.equal(await page.evaluate(() => localStorage.getItem("buildgen_auth_user")), null);
  await page.goto(base + "/sign-in", { waitUntil: "networkidle0" });
  await page.waitForFunction(() => [...document.querySelectorAll("button")].some(button => button.textContent === "Sign out" && !button.disabled));
  await Promise.all([
    page.waitForNavigation({ waitUntil: "networkidle0" }),
    page.evaluate(() => [...document.querySelectorAll("button")].find(button => button.textContent === "Sign out").click()),
  ]);
  await page.goto(base + "/studio", { waitUntil: "networkidle0" });
  assert.equal(new URL(page.url()).pathname, "/sign-in");
});
