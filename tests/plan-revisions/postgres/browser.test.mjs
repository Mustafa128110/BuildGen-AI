import assert from "node:assert/strict";
import { mkdirSync } from "node:fs";
import test from "node:test";
import { launchBrowser } from "../../support/browser.mjs";
import { account, base, briefInput, sample, save } from "./fixture.mjs";
import { confirm, project, read, sql, uuid, v1 } from "../../validation/postgres/fixture.mjs";
import { button as studioButton, drag, edge, polygon, screenPoint, sheet, visible } from "../../studio/support/studio.mjs";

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

test("saved Studio edits through SVG, preserves exact snapshots, and reopens the PostgreSQL head",
  { timeout: 90000 }, async t => {
    const browser = await launchBrowser();
    t.after(() => browser.close());
    const jar = await account();
    const { planId, api, brief, original, geometry } = await seedStudio(jar);
    const page = await studioPage(browser, jar);
    await page.evaluateOnNewDocument(() => {
      const rawFetch = window.fetch.bind(window);
      window.studioSave = { hold: false };
      window.fetch = async (url, options) => {
        const response = await rawFetch(url, options);
        if (window.studioSave.hold && typeof url === "string" && url.endsWith("/revisions") && options?.method === "POST") {
          window.studioSave.saved = await response.clone().json();
          await new Promise(resolve => { window.studioSave.release = resolve; });
        }
        return response;
      };
    });
    await page.goto(base + "/plans?plan=" + planId, { waitUntil: "domcontentloaded" });
    await page.locator('a[href="/studio?plan=' + planId + '"]').click();
    await visible(page, '[role="status"]', "Revision 1");
    assert.equal(new URL(page.url()).pathname, "/studio");
    assert.equal(await page.$eval(sheet, node => node.dataset.briefVersion), brief.id);
    assert.equal(await page.$('button[title="Toggle 2D Plan / 3D Axonometric"]'), null);

    await studioButton(page, "Zoom in").click();
    const originalPosition = await screenPoint(page, [2000, 7200]);
    await studioButton(page, "Pan Sheet").click();
    await drag(page, [2000, 7200], [240, 110]);
    const pannedPosition = await screenPoint(page, [2000, 7200]);
    assert.ok(Math.abs(pannedPosition.x - originalPosition.x) > 5);
    await studioButton(page, "Select / Inspect").click();
    await drag(page, [2200, 4200], [200, 0]);
    await visible(page, '[role="status"]', "would change a modeled wall attachment");
    assert.ok(await page.$('button[aria-label="Undo"]:disabled'));
    assert.deepEqual(await polygon(page, "room-living"), geometry.rooms[0].polygon);
    const start = await screenPoint(page, [2000, 7200]);
    const preview = await screenPoint(page, [2300, 7090]);
    const before = geometry.rooms[2].polygon.map(([x, y]) => x + "," + -y).join(" ");
    const study = sheet + ' [data-element-id="room-study"]';
    await page.mouse.move(start.x, start.y);
    await page.mouse.down();
    await page.mouse.move(preview.x, preview.y, { steps: 3 });
    await page.waitForFunction((selector, points) => document.querySelector(selector).getAttribute("points") !== points,
      {}, study, before);
    assert.equal(await page.$eval(sheet, node => node.dataset.revisionId), original.id);
    await page.keyboard.press("Escape");
    await page.mouse.up();
    await page.waitForFunction((selector, points) => document.querySelector(selector).getAttribute("points") === points,
      {}, study, before);
    assert.ok(await page.$('button[aria-label="Undo"]:disabled'));

    await drag(page, [2000, 7200], [300, -110]);
    await visible(page, '[role="status"]', "Unsaved changes");
    const moved = await polygon(page, "room-study");
    const [dx, dy] = moved[0].map((coordinate, axis) => coordinate - geometry.rooms[2].polygon[0][axis]);
    assert.ok(dx > 250 && dx < 350 && dy < -60 && dy > -160);
    assert.equal(dx % 10, 0);
    assert.equal(Math.abs(dy % 10), 0);
    assert.deepEqual(moved, geometry.rooms[2].polygon.map(([x, y]) => [x + dx, y + dy]));
    await visible(page, '[aria-label="Plan inspector"]', "study · room-study");
    await studioButton(page, "Undo").click();
    await visible(page, '[role="status"]', "Revision 1");
    assert.deepEqual(await polygon(page, "room-study"), geometry.rooms[2].polygon);
    assert.ok(await page.$('button[aria-label="Undo"]:disabled'));
    await studioButton(page, "Redo").click();
    assert.deepEqual(await polygon(page, "room-study"), moved);
    await studioButton(page, "Undo").click();

    const living = await screenPoint(page, [2300, 4000]);
    await page.mouse.click(living.x, living.y);
    await page.waitForSelector(edge("east"));
    await drag(page, [5000, 3500], [300, 0]);
    await visible(page, '[role="status"]', "Unsaved changes");
    assert.ok(await page.$('button[aria-label="Redo"]:disabled'));
    const roomA = await polygon(page, "room-living");
    const roomB = await polygon(page, "room-kitchen");
    const shared = roomA[1][0];
    assert.ok(shared > 5250 && shared < 5350);
    assert.equal(roomB[0][0], shared);
    await wallStartsAt(page, sheet, shared);
    assert.equal(await page.$eval(sheet + " " + door, element => element.getAttribute("points")),
      shared + ",-1550 " + shared + ",-2450");
    mkdirSync("tests/artifacts/studio", { recursive: true });
    await visible(page, '[aria-label="Validation for Working draft"]', "Validation ·");
    await page.screenshot({ path: "tests/artifacts/studio/saved-plan-desktop.png" });
    const savedResponse = page.waitForResponse(response => response.url() === base + api + "/revisions"
      && response.request().method() === "POST");
    await page.evaluate(() => { window.studioSave.hold = true; });
    await studioButton(page, "Save draft").click();
    assert.equal((await savedResponse).status(), 201);
    await page.waitForFunction(() => window.studioSave.release);
    const saved = await page.evaluate(() => window.studioSave.saved);
    assert.ok(await page.$('button[aria-label="Saving draft"]:disabled'));
    assert.ok(await page.$('button[aria-label="Undo"]:disabled'));
    await drag(page, [2000, 7200], [200, 0]);
    assert.deepEqual(await polygon(page, "room-study"), geometry.rooms[2].polygon);
    await page.evaluate(() => window.studioSave.release());
    await visible(page, '[role="status"]', "Saved revision 2");
    assert.ok(await page.$('button[aria-label="Undo"]:disabled'));
    assert.ok(await page.$('button[aria-label="Redo"]:disabled'));
    const expected = structuredClone(geometry);
    expected.rooms[0].polygon = roomA;
    expected.rooms[1].polygon = roomB;
    expected.walls[0].start[0] = shared;
    expected.walls[0].end[0] = shared;
    assert.deepEqual(saved.geometry, expected);
    const persisted = JSON.parse(sql(`SELECT json_build_object(
      'head', p.head_revision_id, 'brief', r.brief_version_id, 'parent', r.parent_revision_id,
      'geometry', r.geometry, 'parentGeometry', parent.geometry)
      FROM buildgen_design.plans p JOIN buildgen_design.plan_revisions r ON r.id = p.head_revision_id
      JOIN buildgen_design.plan_revisions parent ON parent.id = r.parent_revision_id WHERE p.id = ${uuid(planId)};`));
    assert.deepEqual(persisted, { head: saved.id, brief: brief.id, parent: original.id,
      geometry: expected, parentGeometry: geometry });

    await page.reload({ waitUntil: "domcontentloaded" });
    await visible(page, '[role="status"]', "Revision 2");
    await wallStartsAt(page, sheet, shared);
    await page.locator('a[href="/plans?plan=' + planId + '"]').click();
    await visible(page, '[role="status"]', "Saved draft revision 2");
    await wallStartsAt(page, '[aria-label="Saved draft geometry"]', shared);

    await page.setViewport({ width: 390, height: 844, isMobile: true, hasTouch: true });
    await page.goto(base + "/cad?plan=" + planId, { waitUntil: "domcontentloaded" });
    await visible(page, '[role="status"]', "Revision 2");
    await studioButton(page, "Toggle Drafting Tools").click();
    await studioButton(page, "Close tools drawer").click();
    await drag(page, [1900, 7210], [380, 120], true);
    await visible(page, '[role="status"]', "Unsaved changes");
    assert.notDeepEqual(await polygon(page, "room-study"), geometry.rooms[2].polygon);
    assert.ok(await page.$eval('header a[href="/sign-in"]', node => node.getBoundingClientRect().right <= innerWidth));
    await page.screenshot({ path: "tests/artifacts/studio/saved-plan-mobile-sheet.png" });
    await studioButton(page, "Toggle Findings").click();
    await visible(page, '[aria-label="Validation for Working draft"]', brief.id);
    await visible(page, '[aria-label="Plan inspector"]', "study · room-study");
    assert.ok(await page.$eval("main", node => node.getBoundingClientRect().right <= innerWidth + 1));
    await visible(page, '[aria-label="Validation for Working draft"]', "Validation ·");
    await page.screenshot({ path: "tests/artifacts/studio/saved-plan-mobile.png" });
  });

test("two Studio sessions retain the stale draft through cancelled navigation and comparison, then reapply",
  { timeout: 90000 }, async t => {
    const browser = await launchBrowser();
    t.after(() => browser.close());
    const jar = await account();
    const { planId, api, brief, geometry } = await seedStudio(jar);
    const winner = await studioPage(browser, jar);
    const losing = await studioPage(browser, jar);
    const path = base + "/studio?plan=" + planId;
    await winner.goto(path, { waitUntil: "domcontentloaded" });
    await losing.goto(path, { waitUntil: "domcontentloaded" });
    await Promise.all([winner, losing].map(page => visible(page, '[role="status"]', "Revision 1")));

    await drag(winner, [1900, 7200], [300, 0]);
    const winningRoom = await polygon(winner, "room-study");
    await drag(losing, [1900, 7200], [0, -220]);
    const losingRoom = await polygon(losing, "room-study");
    assert.notDeepEqual(winningRoom, losingRoom);
    await winner.bringToFront();
    await studioButton(winner, "Save draft").click();
    await visible(winner, '[role="status"]', "Saved revision 2");

    await losing.bringToFront();
    const stale = losing.waitForResponse(response => response.url() === base + api + "/revisions"
      && response.request().method() === "POST");
    await studioButton(losing, "Save draft").click();
    const staleResponse = await stale;
    assert.equal(staleResponse.status(), 409);
    assert.equal((await staleResponse.json()).code, "stale_revision");
    await visible(losing, '[role="alert"]', "Your edits are still here.");
    assert.equal(countRevisions(planId), 2);
    assert.ok(await losing.evaluate(() => [...document.querySelectorAll("button")]
      .some(button => button.disabled && button.textContent.includes("Save draft"))));

    const navigationWarning = waitForDialog(losing, false);
    await losing.locator('a[href="/plans?plan=' + planId + '"]').click();
    assert.equal(await navigationWarning, "beforeunload");
    assert.equal(losing.url(), path);
    assert.deepEqual(await polygon(losing, "room-study"), losingRoom);

    await studioButton(losing, "Review latest revision").click();
    await visible(losing, '[aria-label="Validation for Compared revision 2"]', brief.id);
    await visible(losing, '[aria-label="Validation for Compared revision 2"]', "Validation ·");
    assert.deepEqual(await polygon(losing, "room-study"), losingRoom);
    const compared = await losing.$eval('[aria-label="Comparison revision geometry"] [data-element-id="room-study"]',
      element => element.getAttribute("points"));
    assert.equal(compared, winningRoom.map(([x, y]) => x + "," + -y).join(" "));
    const discardWarning = waitForDialog(losing, false);
    await studioButton(losing, "Discard draft and reopen latest").click();
    assert.equal(await discardWarning, "confirm");
    assert.deepEqual(await polygon(losing, "room-study"), losingRoom);
    await studioButton(losing, "Undo").click();
    assert.deepEqual(await polygon(losing, "room-study"), geometry.rooms[2].polygon);
    await studioButton(losing, "Redo").click();
    assert.deepEqual(await polygon(losing, "room-study"), losingRoom);
    const confirmDiscard = waitForDialog(losing, true);
    await studioButton(losing, "Discard draft and reopen latest").click();
    assert.equal(await confirmDiscard, "confirm");
    await visible(losing, '[role="status"]', "Revision 2");
    assert.deepEqual(await polygon(losing, "room-study"), winningRoom);
    assert.ok(await losing.$('button[aria-label="Undo"]:disabled'));
    await drag(losing, [2200, 7200], [0, -220]);
    await visible(losing, '[role="status"]', "Unsaved changes");
    await studioButton(losing, "Save draft").click();
    await visible(losing, '[role="status"]', "Saved revision 3");
    assert.equal(countRevisions(planId), 3);
  });

async function seedStudio(jar) {
  const owned = await project(jar);
  const planId = owned.plans[0].id;
  const api = "/api/v1/plans/" + planId;
  const brief = await confirm(owned.id, v1, jar);
  const geometry = sample();
  geometry.rooms.push({ id: "room-study", type: "study",
    polygon: [[1001, 6901], [3201, 6901], [3201, 7701], [1001, 7701]] });
  const original = await read(await save(api, jar, brief, geometry), 201);
  return { planId, api, brief, original, geometry };
}

async function studioPage(browser, jar) {
  const context = await browser.createBrowserContext();
  await context.setCookie({ name: "buildgen_session", value: jar.buildgen_session,
    domain: new URL(base).hostname, path: "/", httpOnly: true });
  const page = await context.newPage();
  await page.setViewport({ width: 1600, height: 1000 });
  page.setDefaultTimeout(12000);
  return page;
}

function waitForDialog(page, accept) {
  return new Promise(resolve => page.once("dialog", async dialog => {
    if (accept) await dialog.accept();
    else await dialog.dismiss();
    resolve(dialog.type());
  }));
}

function countRevisions(planId) {
  return Number(sql(`SELECT count(*) FROM buildgen_design.plan_revisions WHERE plan_id = ${uuid(planId)};`));
}
