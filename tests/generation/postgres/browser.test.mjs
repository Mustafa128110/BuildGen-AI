import assert from "node:assert/strict";
import { mkdirSync } from "node:fs";
import test from "node:test";
import { launchBrowser } from "../../support/browser.mjs";
import { account, base, http, sample } from "../../plan-revisions/postgres/fixture.mjs";
import { waitForF01Api } from "./ready.mjs";

const button = (page, name) => page.locator(`::-p-aria([name="${name}"][role="button"])`);
const status = (page, text) => page.waitForFunction(value =>
  [...document.querySelectorAll('[role="status"],[role="alert"]')].some(node => node.textContent.includes(value)), {}, text);
const section = '[aria-label="Candidate review"]';

await waitForF01Api();

test("Studio, F02, editable review, reload, explicit adoption and conflicting save", { timeout: 90000 }, async t => {
  const browser = await launchBrowser();
  t.after(() => browser.close());
  const context = await browser.createBrowserContext();
  const jar = await account();
  const authenticate = session => context.setCookie({ name: "buildgen_session", value: session.buildgen_session,
    domain: new URL(base).hostname, path: "/", httpOnly: true });
  await authenticate(jar);
  const page = await context.newPage();
  page.setDefaultTimeout(12000);
  const mode = process.env.BUILDGEN_F01_EXPECT_METHOD ?? "fixture";
  mkdirSync("tests/artifacts/generation", { recursive: true });
  page.on("dialog", dialog => dialog.accept());
  await page.setRequestInterception(true);
  let dropOperation;
  let replayOperation;
  let droppedCandidate;
  let interceptionError;
  page.on("request", async request => {
    if (!request.url().startsWith(base + "/")) return request.abort();
    const path = new URL(request.url()).pathname;
    if (!path.endsWith("/candidates") || request.method() !== "POST") return request.continue();
    const operation = JSON.parse(request.postData());
    if (dropOperation) {
      replayOperation = operation;
      return request.continue();
    }
    dropOperation = operation;
    try {
      const completed = await http.post(path, operation, jar);
      assert.equal(completed.status, 201, await completed.clone().text());
      droppedCandidate = (await completed.json()).candidateId;
    } catch (error) {
      interceptionError = error;
    }
    return request.abort("failed");
  });
  await page.setViewport({ width: 390, height: 844, isMobile: true, hasTouch: true });
  await page.goto(base + "/studio", { waitUntil: "domcontentloaded" });
  await button(page, "Toggle AI Copilot").click();
  await page.locator('::-p-aria([name="Generate floor plan"][role="link"])').click();
  await page.locator('input[name="name"]').fill("F01 browser project");
  await button(page, "Create project").click();
  await page.waitForFunction(() => new URLSearchParams(location.search).has("plan"));
  const planUrl = page.url();
  const api = "/api/v1/plans/" + new URL(planUrl).searchParams.get("plan");
  await page.locator('a[href^="/requirements?project="]').click();
  await page.locator("#brief-name").fill("Courtyard browser home");
  await page.locator("#brief-plotWidthMm").fill("10001");
  await page.locator("#brief-plotDepthMm").fill("8000");
  for (const [index, type] of ["bedroom", "bedroom", "bath"].entries()) {
    await button(page, "Add room").click();
    const field = `[id="brief-rooms.${index}.type"]`;
    await page.waitForSelector(field);
    await page.select(field, type);
  }
  await button(page, "Review brief").click();
  await button(page, "Confirm version").click();
  await status(page, "Confirmed version");
  const briefId = new URL(page.url()).searchParams.get("version");
  assert.ok(briefId);
  await page.goto(planUrl, { waitUntil: "domcontentloaded" });
  await page.waitForSelector("header select");
  await page.select("header select", briefId);
  await button(page, "Generate floor plan").click().catch(async cause => {
    throw new Error(`Generation action unavailable at ${page.url()}: ${await page.evaluate(() => document.body.innerText)}`, { cause });
  });
  await status(page, "The BuildGen API could not be reached");
  assert.ifError(interceptionError);
  assert.ok(droppedCandidate);
  await page.reload();
  await button(page, "Retry layout request").click();
  await page.waitForSelector(section);
  assert.deepEqual(replayOperation, dropOperation);
  assert.equal(await page.evaluate(() => document.activeElement.textContent), "Review candidate");
  const label = process.env.BUILDGEN_F01_EXPECT_METHOD === "retrieved" ? "Retrieved layout" : "Fixture layout";
  assert.match(await page.$eval(section, node => node.textContent), new RegExp(label));
  const mobile = await page.$eval(section, node => ({ right: node.getBoundingClientRect().right, viewport: innerWidth }));
  assert.ok(mobile.right <= mobile.viewport + 1, JSON.stringify(mobile));
  await page.screenshot({ path: `tests/artifacts/generation/postgres-${mode}-mobile.png` });
  await page.locator(`${section} input[name="x"]`).fill("99");
  await button(page, "Move room zone").click();
  await page.waitForFunction(() => document.querySelector('[aria-label="Validation for Edited candidate"]')?.innerText.includes("Validation ·"));
  await authenticate(await account());
  await page.reload();
  await status(page, "could not be found");
  assert.equal(await page.$(section), null);
  await authenticate(jar);
  await page.reload();
  await page.waitForSelector(section);
  assert.equal(await page.$eval(`${section} input[name="x"]`, node => node.value), "99");
  await page.setViewport({ width: 1440, height: 1000 });
  await page.waitForSelector(section);
  const rival = await context.newPage();
  await rival.goto(planUrl, { waitUntil: "domcontentloaded" });
  async function advance(baseRevisionId) {
    const response = await rival.evaluate(async (path, payload) => {
      const result = await fetch(path, { method: "POST", credentials: "same-origin",
        headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
      return { status: result.status, body: await result.json() };
    }, api + "/revisions", { baseRevisionId, briefVersionId: briefId, geometry: sample() });
    assert.equal(response.status, 201, JSON.stringify(response.body));
    return response.body;
  }

  const first = await advance(null);
  await page.bringToFront();
  await page.locator(`${section} input[type="checkbox"]`).click();
  await button(page, "Adopt as draft").click();
  await page.waitForSelector('[aria-label="Comparison revision geometry"]');
  assert.ok(await page.$(section), "The candidate stays in review until explicitly applied");
  assert.match(await page.$eval(section, element => element.textContent), /Original base No saved revision/);
  await page.locator(`${section} input[type="checkbox"]`).click();
  await button(page, "Use this layout as the draft for revision 1").click();
  await status(page, "Candidate adopted as an unsaved draft");
  assert.equal((await (await http.get(api, jar)).json()).history.length, 1);

  let parent = await advance(first.id);
  for (const number of [2, 3]) {
    await page.bringToFront();
    await button(page, "Save draft").click();
    await status(page, "Your edits are still here");
    assert.equal((await (await http.get(api, jar)).json()).history.length, number);
    await button(page, "Review latest revision").click();
    await page.waitForSelector('[aria-label="Comparison revision geometry"]');
    await button(page, `Use this layout as the draft for revision ${number}`).click();
    if (number === 2) parent = await advance(parent.id);
  }
  await button(page, "Save draft").click();
  await status(page, "Saved draft revision 4");
  await page.reload();
  await page.waitForFunction(value => document.body.innerText.includes(value), {}, label);
  await page.screenshot({ path: `tests/artifacts/generation/postgres-${mode}-desktop.png` });
  const saved = await (await http.get(api, jar)).json();
  assert.equal(saved.history.length, 4);
  assert.equal(saved.head.parentRevisionId, parent.id);
  assert.equal(saved.head.briefVersionId, briefId);
  assert.equal(saved.head.candidateId, droppedCandidate);
  const source = await (await http.get(api + "/candidates/" + saved.head.candidateId, jar)).json();
  assert.equal(source.baseRevisionId, null);
  assert.deepEqual(saved.head.geometry.rooms.map(room => room.id), source.geometry.rooms.map(room => room.id));
  assert.equal(saved.head.geometry.rooms[0].polygon[0][0], 99);
});
