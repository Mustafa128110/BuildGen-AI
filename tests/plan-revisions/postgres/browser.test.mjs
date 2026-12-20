import assert from "node:assert/strict";
import test from "node:test";
import { launchBrowser } from "../../support/browser.mjs";
import { account, base, briefInput } from "./fixture.mjs";

const wall = '[data-element-id="wall-partition"]';
const door = '[data-element-id="door-kitchen"]';
const button = (page, name) => page.locator(`::-p-aria([name="${name}"][role="button"])`);

async function expectText(page, selector, text) {
  await page.waitForFunction((target, value) =>
    [...document.querySelectorAll(target)].some(node => node.textContent.includes(value)), {}, selector, text);
}

async function moveWall(page, coordinate) {
  await page.bringToFront();
  await page.locator('[aria-label="Wall and opening edits"] form:first-of-type input[name="millimetres"]').fill(String(coordinate));
  await button(page, "Move wall").click();
}

async function wallStartsAt(page, selector, coordinate) {
  assert.match(await page.$eval(`${selector} ${wall}`, element => element.getAttribute("points")), new RegExp(`^${coordinate},`));
}

test("Studio saves and reopens stable geometry and preserves a losing browser draft", { timeout: 90000 }, async t => {
  const browser = await launchBrowser();
  t.after(() => browser.close());
  const context = await browser.createBrowserContext();
  const jar = await account();
  await context.setCookie({
    name: "buildgen_session", value: jar.buildgen_session, domain: new URL(base).hostname, path: "/", httpOnly: true,
  });
  const page = await context.newPage();
  await page.setRequestInterception(true);
  page.on("request", request => request.url().startsWith(base + "/") ? request.continue() : request.abort());
  await page.goto(base + "/studio", { waitUntil: "domcontentloaded" });
  await page.locator('a[href="/plans"]').click();
  await page.locator('input[name="name"]').fill("Browser revision project");
  await button(page, "Create project").click();
  await page.waitForFunction(() => new URLSearchParams(location.search).has("plan"));
  const planUrl = page.url();
  await page.locator('a[href^="/requirements?project="]').click();
  await page.locator("#brief-name").fill(briefInput.name);
  await page.locator("#brief-plotWidthMm").fill(String(briefInput.plotWidthMm));
  await page.locator("#brief-plotDepthMm").fill(String(briefInput.plotDepthMm));
  for (const [index, type] of briefInput.requiredRoomTypes.entries()) {
    await button(page, "Add room").click();
    const field = `[id="brief-rooms.${index}.type"]`;
    await page.waitForSelector(field);
    await page.select(field, type);
  }
  await button(page, "Review brief").click();
  await button(page, "Confirm version").click();
  await expectText(page, '[role="status"]', "Confirmed version");
  const briefId = new URL(page.url()).searchParams.get("version");
  assert.ok(briefId);
  await page.goto(planUrl, { waitUntil: "domcontentloaded" });
  await page.waitForSelector("header select");
  await page.select("header select", briefId);
  await button(page, "Load two-room example").click();
  await button(page, "Save draft").click();
  await expectText(page, '[role="status"]', "Saved draft revision 1");
  await page.reload();
  await expectText(page, '[role="status"]', "Saved draft revision 1");
  await wallStartsAt(page, '[aria-label="Saved draft geometry"]', 5000);
  assert.ok(await page.$(door));

  const losingTab = await context.newPage();
  await losingTab.goto(page.url(), { waitUntil: "domcontentloaded" });
  await expectText(losingTab, '[role="status"]', "Saved draft revision 1");
  await moveWall(page, 5300);
  await button(page, "Save draft").click();
  await expectText(page, '[role="status"]', "Saved draft revision 2");
  await moveWall(losingTab, 5600);
  await button(losingTab, "Save draft").click();
  await expectText(losingTab, '[role="alert"]', "Your edits are still here.");
  await wallStartsAt(losingTab, '[aria-label="Working draft geometry"]', 5600);
  await button(losingTab, "Review latest revision").click();
  await losingTab.waitForSelector('[aria-label="Comparison revision geometry"]');
  await wallStartsAt(losingTab, '[aria-label="Comparison revision geometry"]', 5300);
  await wallStartsAt(losingTab, '[aria-label="Working draft geometry"]', 5600);
  assert.equal(await losingTab.$eval(`[aria-label="Comparison revision geometry"] ${door}`, element => element.getAttribute("points")),
    "5300,-1550 5300,-2450");
  assert.equal(await losingTab.$eval(`[aria-label="Working draft geometry"] ${door}`, element => element.getAttribute("points")),
    "5600,-1550 5600,-2450");
  losingTab.once("dialog", dialog => dialog.dismiss());
  await button(losingTab, "Discard draft and reopen latest").click();
  await wallStartsAt(losingTab, '[aria-label="Working draft geometry"]', 5600);
  losingTab.once("dialog", dialog => dialog.accept());
  await button(losingTab, "Discard draft and reopen latest").click();
  await expectText(losingTab, '[role="status"]', "Saved draft revision 2");
  await wallStartsAt(losingTab, '[aria-label="Saved draft geometry"]', 5300);
});
