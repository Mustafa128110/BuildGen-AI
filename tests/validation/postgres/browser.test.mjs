
import assert from "node:assert/strict";
import { mkdirSync, readFileSync } from "node:fs";
import test from "node:test";
import { account, base, http, sample } from "../../plan-revisions/postgres/fixture.mjs";
import { launchBrowser } from "../../support/browser.mjs";
import { waitForF01Api } from "../../generation/postgres/ready.mjs";
import { confirm, project, read, sql, uuid, v1, v2 } from "./fixture.mjs";

import { button as studioButton, drag, edge, polygon, screenPoint, sheet } from "../../studio/support/studio.mjs";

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

test("candidate adoption waits for a matching report after a failed retry path and ignores late edited reports",
  { timeout: 75000 }, async t => {
    const { page, jar, owned, path, api } = await open(t);
    const courtyard = JSON.parse(readFileSync(new URL("../../requirements/fixtures/canonical.json", import.meta.url)));
    const brief = await confirm(owned.id, courtyard, jar);
    await installValidationDelay(page);
    await page.goto(base + path, { waitUntil: "domcontentloaded" });
    await page.waitForSelector("header select");
    await page.select("header select", brief.id);

    const candidateReport = '[aria-label="Validation for Candidate source"]';
    const editedReport = '[aria-label="Validation for Edited candidate"]';
    const checkbox = `${review} input[type="checkbox"]`;
    async function assertAdoptionLocked() {
      assert.deepEqual(await page.$eval(checkbox, node => ({ disabled: node.disabled, checked: node.checked })),
        { disabled: true, checked: false });
      assert.equal(await page.$$eval(`${review} button`, nodes =>
        nodes.find(node => node.textContent === "Adopt as draft")?.disabled), true);
    }
    async function holdNextReport() {
      await page.evaluate(() => { window.validationTest.next = "hold"; });
    }
    async function releaseReport(index) {
      await page.evaluate(index => window.validationTest.calls[index].release(), index);
      await page.waitForFunction(index => window.validationTest.calls[index].delivered, {}, index);
    }
    async function moveRoom(x) {
      await page.locator(`${review} input[name="x"]`).fill(x);
      await button(page, "Move room zone").click();
    }

    await page.evaluate(() => { window.validationTest.next = "fail"; });
    await button(page, "Generate floor plan").click();
    await visible(page, candidateReport, "Validation unavailable.");
    await assertAdoptionLocked();
    await holdNextReport();
    await button(page, "Retry validation").click();
    await page.waitForFunction(() => window.validationTest.calls[1]?.release);
    await visible(page, candidateReport, "Checking validation");
    await assertAdoptionLocked();
    const [failed, retried] = await page.evaluate(() => window.validationTest.calls.slice(0, 2).map(call => call.path));
    assert.equal(retried, failed);
    await releaseReport(1);
    await visible(page, candidateReport, "Validation ·");
    await page.locator(checkbox).click();
    assert.ok(await page.$eval(checkbox, node => node.checked));

    await holdNextReport();
    await moveRoom("-1");
    await page.waitForFunction(() => window.validationTest.calls[2]?.release);
    await holdNextReport();
    await moveRoom("-2");
    await page.waitForFunction(() => window.validationTest.calls[3]?.release);
    await assertAdoptionLocked();
    await releaseReport(2);
    await visible(page, editedReport, "Checking validation");
    await assertAdoptionLocked();
    const [older, newer] = await page.evaluate(() => window.validationTest.calls.slice(2, 4).map(call => JSON.parse(call.body)));
    assert.notEqual(older.draftToken, newer.draftToken);
    assert.equal(newer.briefVersionId, brief.id);
    assert.equal((await read(await http.get(api, jar))).head, null);

    await releaseReport(3);
    await visible(page, editedReport, "extends beyond the plot");
    assert.equal(await page.$eval(checkbox, node => node.checked), false);
    await page.locator(checkbox).click();
    await button(page, "Adopt as draft").click();
    await visible(page, working, "extends beyond the plot");
    assert.equal((await read(await http.get(api, jar))).head, null);
    await button(page, "Save draft").click();
    await visible(page, revised(1), "extends beyond the plot");
    const { head } = await read(await http.get(api, jar));
    assert.equal(head.geometry.rooms[0].polygon[0][0], -2);
    assert.equal(head.briefVersionId, brief.id);
    assert.equal(head.candidateId, newer.candidateId);
  });

test("AT10: suppress late success and error after geometry and brief changes, then retry the captured snapshot",
  { timeout: 75000 }, async t => {
    const { page, jar, owned, path } = await open(t);
    const b1 = await confirm(owned.id, v1, jar);
    const b2 = await confirm(owned.id, v2, jar);
    await installValidationDelay(page);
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
    const justAdopted = await read(await http.get(api, jar));
    assert.equal(justAdopted.history.length, 1);
    assert.equal(justAdopted.head.revisionNumber, 1);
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

    await page.setViewport({ width: 1600, height: 1000 });
    await page.locator('a[href="/studio?plan=' + planId + '"]').click();
    await visible(page, '[role="status"]', "Revision 2");
    await visible(page, revised(2), "extends beyond the plot");
    const initialRoom = saved.head.geometry.rooms[0];
    const [x, y] = initialRoom.polygon[0];
    await drag(page, [x + 1500, y + 2100], [-250, 0]);
    await visible(page, working, sourceBrief.id);
    await visible(page, working, "extends beyond the plot");
    assert.match(await page.$eval(working, node => node.innerText), /bedroom-east/);
    const editedRoom = await polygon(page, initialRoom.id);
    assert.ok(editedRoom[0][0] < x);
    await studioButton(page, "Save draft").click();
    await visible(page, '[role="status"]', "Saved revision 3");
    await visible(page, revised(3), "extends beyond the plot");
    await page.reload({ waitUntil: "domcontentloaded" });
    await visible(page, revised(3), sourceBrief.id);
    assert.deepEqual(await polygon(page, initialRoom.id), editedRoom);
    await page.locator('a[href="/plans?plan=' + planId + '"]').click();
    await visible(page, revised(3), sourceBrief.id);
    const studioHead = (await read(await http.get(api, jar))).head;
    const sourceAfterStudio = JSON.parse(sql(`SELECT json_build_object(
      'brief', r.brief_version_id, 'candidate', r.candidate_id, 'parent', r.parent_revision_id,
      'rooms', r.geometry -> 'rooms', 'geometry', r.geometry, 'parentGeometry', parent.geometry)
      FROM buildgen_design.plan_revisions r JOIN buildgen_design.plan_revisions parent ON parent.id = r.parent_revision_id
      WHERE r.id = ${uuid(studioHead.id)};`));
    assert.equal(sourceAfterStudio.brief, sourceBrief.id);
    assert.equal(sourceAfterStudio.candidate, saved.head.candidateId);
    assert.equal(sourceAfterStudio.parent, saved.head.id);
    assert.deepEqual(sourceAfterStudio.parentGeometry, saved.head.geometry);
    assert.deepEqual(sourceAfterStudio.rooms.map(room => room.id), saved.head.geometry.rooms.map(room => room.id));
    assert.deepEqual(sourceAfterStudio.rooms[0].polygon, editedRoom);
    assert.deepEqual(sourceAfterStudio.geometry, studioHead.geometry);
  });

test("Studio shows only current V1 findings through delayed success, delayed error, and retry",
  { timeout: 90000 }, async t => {
    const { page, jar, owned, planId, api } = await open(t);
    const b1 = await confirm(owned.id, v1, jar);
    const b2 = await confirm(owned.id, v2, jar);
    const head = await read(await http.post(api + "/revisions", {
      baseRevisionId: null, briefVersionId: b1.id, geometry: sample(),
    }, jar), 201);
    await installValidationDelay(page);
    await page.goto(base + "/studio?plan=" + planId, { waitUntil: "domcontentloaded" });
    await visible(page, revised(1), "0 fail · 0 unknown");
    await visible(page, revised(1), b1.id);
    assert.doesNotMatch(await page.$eval(revised(1), node => node.innerText), new RegExp(b2.id));
    const clean = await page.evaluate(() => window.validationTest.calls[0]);
    assert.equal(clean.path, api + "/revisions/" + head.id + "/validation");
    assert.equal(clean.method, "GET");

    const point = await screenPoint(page, [2100, 4000]);
    await page.mouse.click(point.x, point.y);
    await page.waitForSelector(edge("east"));
    await page.evaluate(() => { window.validationTest.next = "hold"; });
    await drag(page, [5000, 3500], [210, 0]);
    await page.waitForFunction(() => window.validationTest.calls[1]?.release);
    await studioButton(page, "Undo").click();
    await visible(page, revised(1), "0 fail · 0 unknown");
    await page.evaluate(() => window.validationTest.calls[1].release());
    await page.waitForFunction(() => window.validationTest.calls[1].delivered);
    assert.equal(await page.evaluate(() => window.validationTest.calls[1].status), 200);
    await visible(page, revised(1), "0 fail · 0 unknown");

    await page.evaluate(() => { window.validationTest.next = "holdError"; });
    await studioButton(page, "Redo").click();
    await visible(page, working, "Checking validation");
    assert.equal(await page.$(revised(1)), null);
    await page.waitForFunction(() => window.validationTest.calls[3]?.release);
    const wall = (await polygon(page, "room-living"))[1][0];
    await drag(page, [wall, 3500], [180, 0]);
    await visible(page, working, "living-main width measures");
    const current = await page.$eval(working, node => node.innerText);
    await page.evaluate(() => window.validationTest.calls[3].release());
    await page.waitForFunction(() => window.validationTest.calls[3].delivered);
    assert.equal(await page.evaluate(() => window.validationTest.calls[3].status), 422);
    assert.equal(await page.$eval(working, node => node.innerText), current);

    await page.evaluate(() => { window.validationTest.next = "fail"; });
    await studioButton(page, "Undo").click();
    await visible(page, working, "Validation unavailable. Validation storage is temporarily unavailable.");
    await studioButton(page, "Retry validation").click();
    await visible(page, working, "living-main width measures");
    const { first, failed, retry } = await page.evaluate(() => {
      const calls = window.validationTest.calls;
      return { first: JSON.parse(calls[1].body), failed: JSON.parse(calls.at(-2).body), retry: JSON.parse(calls.at(-1).body) };
    });
    assert.deepEqual(failed, first);
    assert.deepEqual(retry, failed);
    assert.equal(retry.briefVersionId, b1.id);
    assert.equal(retry.baseRevisionId, head.id);
    assert.equal(retry.candidateId, null);
    assert.equal(await page.$eval(sheet, node => node.dataset.draftToken), retry.draftToken);
  });

async function installValidationDelay(page) {
  await page.evaluateOnNewDocument(() => {
    const rawFetch = window.fetch.bind(window);
    window.validationTest = { next: null, calls: [] };
    window.fetch = async (url, options) => {
      if (typeof url !== "string" || !url.endsWith("/validation")) return rawFetch(url, options);
      const mode = window.validationTest.next;
      window.validationTest.next = null;
      const call = { path: url, method: options.method || "GET", body: options.body };
      window.validationTest.calls.push(call);
      // Hold delivery even after the client aborts. Submit an invalid test-only
      // POST for the late-error case so FastAPI produces the real 422.
      const result = mode === "fail"
        ? new Response(JSON.stringify({ error: "Validation storage is temporarily unavailable." }),
          { status: 503, headers: { "Content-Type": "application/json" } })
        : await rawFetch(url, { ...options, signal: undefined, ...(mode === "holdError"
          ? { body: JSON.stringify({ ...JSON.parse(options.body), geometry: {} }) } : {}) });
      call.status = result.status;
      if (mode === "hold" || mode === "holdError") await new Promise(resolve => { call.release = resolve; });
      call.delivered = true;
      return result;
    };
  });
}
