import test from "node:test";
import assert from "node:assert/strict";
import { launchBrowser } from "../../support/browser.mjs";
import { startApp } from "../../support/app-server.mjs";

test("the sign-in page reports unavailable auth and member routes stay protected", { timeout: 45000 }, async (t) => {
  const { base, stop } = await startApp();
  t.after(stop);
  const browser = await launchBrowser();
  t.after(() => browser.close());
  const context = await browser.createBrowserContext();
  const page = await context.newPage();
  await page.setRequestInterception(true);
  page.on("request", (request) => request.url().startsWith(base) ? request.continue() : request.abort());
  await page.goto(base + "/studio", { waitUntil: "networkidle0" });
  assert.equal(new URL(page.url()).pathname, "/sign-in");
  await page.type("#email", "member@example.com");
  await page.type("#password", "Example password 42");
  await page.waitForFunction(() => !document.querySelector('button[type="submit"]').disabled);
  await page.click('button[type="submit"]');
  await page.waitForFunction(() => document.body.textContent.includes("Authentication is unavailable"));
  assert.equal(await page.$('input[inputmode="numeric"]'), null);
  assert.deepEqual((await context.cookies()).filter(({ name }) => name.startsWith("buildgen_")), []);
});
