
import assert from "node:assert/strict";
import { mkdirSync, readFileSync } from "node:fs";
import test from "node:test";
import { account, base, http } from "../../plan-revisions/postgres/fixture.mjs";
import { launchBrowser } from "../../support/browser.mjs";
import { waitForF01Api } from "../../generation/postgres/ready.mjs";
import { confirm, project, read, sql, uuid, v1, v2 } from "./fixture.mjs";

const review = '[aria-label="Candidate review"]';
const working = '[aria-label="Validation for Working draft"]';
const revised = number => `[aria-label="Validation for Saved revision ${number}"]`;
const compared = number => `[aria-label^="Validation for Compared revision ${number} ("]`;
const button = (page, name) => page.locator(`::-p-aria([name="${name}"][role="button"])`);
const visible = (page, selector, text) => page.waitForFunction((selector, text) =>
  document.querySelector(selector)?.innerText.includes(text), {}, selector, text);

async function open(t) {
  const browser = await launchBrowser();
  t.after(() => browser.close());
  const context = await browser.createBrowserContext();
  const jar = await account();
  const owned = await project(jar);
  const planId = owned.plans[0].id;
  await context.setCookie({ name: "buildgen_session", value: jar.buildgen_session,
    domain: new URL(base).hostname, path: "/", httpOnly: true });
  const page = await context.newPage();
  page.setDefaultTimeout(12000);
  page.on("dialog", dialog => dialog.accept());
  await page.setViewport({ width: 1440, height: 1000 });
  return { page, jar, owned, planId, path: `/plans?plan=${planId}`, api: `/api/v1/plans/${planId}` };
}

await waitForF01Api();
mkdirSync("tests/artifacts/validation", { recursive: true });

test("AT10: suppress late success and error after geometry and brief changes, then retry the captured snapshot",
  { timeout: 75000 }, async t => {
    const { page, jar, owned, path } = await open(t);
    const b1 = await confirm(owned.id, v1, jar);
    const b2 = await confirm(owned.id, v2, jar);
    await page.evaluateOnNewDocument(() => {
      const rawFetch = window.fetch.bind(window);
      window.validationTest = { next: null, calls: [] };
      window.fetch = async (url, options) => {
        if (typeof url !== "string" || !url.endsWith("/validation")) return rawFetch(url, options);
        const mode = window.validationTest.next;
        window.validationTest.next = null;
        const call = { body: options.body };
        window.validationTest.calls.push(call);
        const result = mode === "fail" || mode === "holdError"
          ? new Response(JSON.stringify({ error: "Validation storage is temporarily unavailable." }),
            { status: 503, headers: { "Content-Type": "application/json" } })
          : await rawFetch(url, { ...options, signal: undefined });
        if (mode === "hold" || mode === "holdError") await new Promise(resolve => { call.release = resolve; });
        call.delivered = true;
        return result;
      };
    });
    await page.goto(base + path, { waitUntil: "domcontentloaded" });
    await page.waitForSelector("header select");
    await page.select("header select", b1.id);
    await page.evaluate(() => { window.validationTest.next = "hold"; });
    await button(page, "Load two-room example").click();
    await page.waitForFunction(() => window.validationTest.calls[0]?.release);
    await page.locator('input[name="millimetres"][value="5000"]').fill("5001");
    await button(page, "Move wall").click();
    await visible(page, working, "living-main width measures 4,501 mm and is outside");
    await page.evaluate(() => { window.validationTest.calls[0].release(); });
    await page.waitForFunction(() => window.validationTest.calls[0].delivered);
    await visible(page, working, "living-main width measures 4,501 mm and is outside");

    await page.evaluate(() => { window.validationTest.next = "holdError"; });
    await page.locator('input[name="millimetres"][value="5001"]').fill("5000");
    await button(page, "Move wall").click();
    await visible(page, working, "Checking validation");
    assert.doesNotMatch(await page.$eval(working, node => node.innerText), /living-main width measures 4,501/);
    await page.waitForFunction(() => window.validationTest.calls[2]?.release);
    await page.select("header select", b2.id);
    await visible(page, working, "kitchen-main width measures 3,500 mm and is outside");
    await page.evaluate(() => { window.validationTest.calls[2].release(); });
    await page.waitForFunction(() => window.validationTest.calls[2].delivered);
    await visible(page, working, "kitchen-main width measures 3,500 mm and is outside");
    assert.doesNotMatch(await page.$eval(working, node => node.innerText), /Validation unavailable/);

    await page.evaluate(() => { window.validationTest.next = "fail"; });
    await page.select("header select", b1.id);
    await visible(page, working, "Validation unavailable. Validation storage is temporarily unavailable.");
    assert.ok(await page.evaluate(() => [...document.querySelectorAll("button")]
      .some(item => item.textContent === "Save draft" && !item.disabled)));
    await button(page, "Retry validation").click();
    await visible(page, working, "0 fail · 0 unknown");
    const [failed, retried] = await page.evaluate(() => window.validationTest.calls.slice(-2).map(call => JSON.parse(call.body)));
    assert.deepEqual(retried, failed);
    assert.equal(retried.briefVersionId, b1.id);
    await page.evaluate(() => { window.validationTest.next = "fail"; });
    await button(page, "Save draft").click();
    await visible(page, revised(1), "Validation unavailable. Validation storage is temporarily unavailable.");
    await visible(page, "header", "Saved draft revision 1");
    await button(page, "Retry validation").click();
    await visible(page, revised(1), "0 fail · 0 unknown");
  });

test("AT11: candidate to edited review, adoption, save, refresh and exact historical comparison on PostgreSQL",
  { timeout: 75000 }, async t => {
    const { page, jar, owned, planId, path, api } = await open(t);
    const sampleBrief = await confirm(owned.id, v1, jar);
    const courtyard = JSON.parse(readFileSync(new URL("../../requirements/fixtures/canonical.json", import.meta.url)));
    const sourceBrief = await confirm(owned.id, courtyard, jar);
    await page.goto(base + path, { waitUntil: "domcontentloaded" });
    await page.waitForSelector("header select");
    await page.select("header select", sampleBrief.id);
    await button(page, "Load two-room example").click();
    await visible(page, working, "0 fail · 0 unknown");
    await button(page, "Save draft").click();
    await visible(page, revised(1), "0 fail · 0 unknown");
    await page.select("header select", sourceBrief.id);
    await button(page, "Generate floor plan").click();
    await visible(page, review, "Validation ·");
    const source = await page.$eval(review + ' a[href*="version="]', node => node.href);
    assert.match(source, new RegExp(sourceBrief.id));
    await page.locator(`${review} input[type="checkbox"]`).click();
    await page.locator(`${review} input[name="x"]`).fill("-1");
    await button(page, "Move room zone").click();
    assert.equal(await page.$eval(`${review} input[type="checkbox"]`, node => node.checked), false);
    await visible(page, review, "extends beyond the plot");
    const focusReport = () => document.querySelector('[aria-label="Validation for Edited candidate"]')
      .scrollIntoView({ block: "center" });
    await page.evaluate(focusReport);
    await page.screenshot({ path: "tests/artifacts/validation/edited-review-desktop.png" });
    await page.setViewport({ width: 390, height: 844, isMobile: true, hasTouch: true });
    await visible(page, review, "extends beyond the plot");
    assert.ok(await page.$eval(review, node => node.getBoundingClientRect().right <= innerWidth + 1));
    await page.evaluate(focusReport);
    await page.screenshot({ path: "tests/artifacts/validation/edited-review-mobile.png" });
    await page.select("header select", sampleBrief.id);
    await page.locator(`${review} input[type="checkbox"]`).click();
    await button(page, "Adopt as draft").click();
    await visible(page, working, "extends beyond the plot");
    await visible(page, working, sourceBrief.id);
    await button(page, "Save draft").click();
    await visible(page, revised(2), "extends beyond the plot");
    await page.reload({ waitUntil: "domcontentloaded" });
    await visible(page, revised(2), sourceBrief.id);
    await visible(page, revised(2), "extends beyond the plot");
    await button(page, "View revision 1").click();
    await visible(page, compared(1), sampleBrief.id);
    await visible(page, compared(1), "0 fail · 0 unknown");
    await visible(page, revised(2), "extends beyond the plot");
    const saved = await read(await http.get(api, jar));
    assert.equal(saved.head.briefVersionId, sourceBrief.id);
    assert.ok(saved.head.candidateId);
    const persisted = JSON.parse(sql(`SELECT json_build_object(
      'head', p.head_revision_id, 'brief', r.brief_version_id, 'sourceBrief', c.brief_version_id,
      'candidate', r.candidate_id, 'x', r.geometry #> '{rooms,0,polygon,0,0}',
      'sourceX', c.geometry #> '{rooms,0,polygon,0,0}')
      FROM buildgen_design.plans p JOIN buildgen_design.plan_revisions r ON r.id = p.head_revision_id
      JOIN buildgen_design.floor_plan_candidates c ON c.id = r.candidate_id WHERE p.id = ${uuid(planId)};`));
    assert.deepEqual(persisted, { head: saved.head.id, brief: sourceBrief.id, sourceBrief: sourceBrief.id,
      candidate: saved.head.candidateId, x: -1, sourceX: 0 });
  });
