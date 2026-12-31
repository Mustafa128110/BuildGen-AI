import assert from "node:assert/strict";
import { mkdirSync } from "node:fs";
import test from "node:test";
import { launchBrowser } from "../../support/browser.mjs";
import { account, base, briefInput, sample, save, sql } from "./fixture.mjs";
import { confirm, project, read, uuid, v1 } from "../../validation/postgres/fixture.mjs";
import { button as studioButton, drag, edge, polygon, screenPoint, sheet, visible } from "../../studio/support/studio.mjs";

const wall = '[data-element-id="wall-partition"]';
const door = '[data-element-id="door-kitchen"]';
const canvas = 'canvas[aria-label="3D plan model"]';
const snapshotLabel = '[aria-label="3D snapshot"]';
const inspector = '[aria-label="Plan inspector"]';
const button = (page, name) => page.locator(`::-p-aria([name="${name}"][role="button"])`);
const originalLivingReadings = ["4.50 m", "6.00 m", "27.00 m²"];
const originalStudyReadings = ["2.20 m", "0.80 m", "1.76 m²"];

async function expectMeasurements(page, readings = []) {
  const expected = readings.map((reading, index) => `${["Width", "Depth", "Floor area"][index]}: ${reading}`);
  await page.waitForFunction((selector, expected) => {
    const panel = [...document.querySelectorAll(selector)].find(node => node.checkVisibility());
    if (!panel) return false;
    const rows = [...panel.querySelectorAll("p")].map(node => node.textContent)
      .filter(text => /^(Width|Depth|Floor area): /.test(text));
    return rows.length === expected.length && rows.every((row, index) => row === expected[index]);
  }, {}, inspector, expected);
}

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

test("saved Studio orbits the PostgreSQL model, applies a shared-wall edit, and saves from 3D",
  { timeout: 90000 }, async t => {
    const browser = await launchBrowser({ webgl2: true });
    t.after(() => browser.close());
    const jar = await account();
    const { planId, api, brief, original, geometry } = await seedStudio(jar);
    const page = await studioPage(browser, jar);
    await enablePixelCapture(page);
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
    assert.equal(await page.$(canvas), null);
    await visible(page, inspector, "Select a room to inspect it.");
    await expectMeasurements(page);

    await page.waitForFunction(() => {
      const canvas = document.querySelector(".js-studio-canvas");
      if (!canvas) return false;
      const { opacity, transform } = getComputedStyle(canvas);
      return opacity === "1" && (transform === "none" || new DOMMatrixReadOnly(transform).isIdentity);
    });
    await studioButton(page, "Zoom in").click();
    await expectZoom(page, "115%");
    const panAnchor = [2000, 7200];
    const panDelta = [240, 110];
    const target = await screenPoint(page, panAnchor.map((coordinate, axis) => coordinate + panDelta[axis]));
    await studioButton(page, "Pan Sheet").click();
    await drag(page, panAnchor, panDelta);
    const pannedPosition = await screenPoint(page, panAnchor);
    assert.ok(Math.abs(pannedPosition.x - target.x) <= 1 && Math.abs(pannedPosition.y - target.y) <= 1,
      `Expected the pan to land within one CSS pixel of ${JSON.stringify(target)}, got ${JSON.stringify(pannedPosition)}`);
    const fitted = await openAxo(page, "Saved revision 1", original.id);
    assert.match(await page.$eval(canvas, element => element.getContext("webgl2").getParameter(
      element.getContext("webgl2").VERSION)), /^WebGL 2\.0/);
    await expectDisabled(page, "Select / Inspect");
    await expectDisabled(page, "Pan Sheet");
    const viewport = await page.$(canvas);
    const bounds = await viewport.boundingBox();
    await page.mouse.move(bounds.x + bounds.width / 2, bounds.y + bounds.height / 2);
    await page.mouse.down();
    await page.mouse.move(bounds.x + bounds.width * 0.43, bounds.y + bounds.height * 0.53, { steps: 5 });
    await page.mouse.up();
    assert.notEqual(await pixels(page), fitted);
    await studioButton(page, "Zoom in").click();
    await expectZoom(page, "115%");
    await page.mouse.move(bounds.x + bounds.width / 2, bounds.y + bounds.height / 2);
    await page.mouse.wheel({ deltaY: -180 });
    await page.waitForFunction(() => document.querySelector('button[aria-label="Zoom out"]').nextElementSibling.textContent !== "115%");
    const orbit = await pixels(page);
    await visible(page, inspector, original.id);
    await studioButton(page, "2D PLAN").click();
    await expectZoom(page, "115%");
    assert.equal(await page.$eval('button[aria-label="Pan Sheet"]', node => node.getAttribute("aria-pressed")), "true");
    assert.deepEqual(await screenPoint(page, panAnchor), pannedPosition);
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
    await expectDisabled(page, "3D AXO");
    await page.waitForFunction((selector, points) => document.querySelector(selector).getAttribute("points") !== points,
      {}, study, before);
    assert.equal(await page.$eval(sheet, node => node.dataset.revisionId), original.id);
    await page.keyboard.press("Escape");
    await page.mouse.up();
    await page.waitForFunction((selector, points) => document.querySelector(selector).getAttribute("points") === points,
      {}, study, before);
    assert.ok(await page.$('button[aria-label="Undo"]:disabled'));
    assert.equal(await openAxo(page, "Saved revision 1", original.id), orbit);
    await studioButton(page, "2D PLAN").click();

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
    await visible(page, inspector, "living · room-living");
    await visible(page, inspector, original.id);
    assert.equal(await page.$eval(sheet, node => node.dataset.revisionId), original.id);
    await expectMeasurements(page, originalLivingReadings);
    const initialResizeStart = await screenPoint(page, [5000, 3500]);
    const initialResizeEnd = await screenPoint(page, [5300, 3500]);
    await page.mouse.move(initialResizeStart.x, initialResizeStart.y);
    await page.mouse.down();
    await page.mouse.move(initialResizeEnd.x, initialResizeEnd.y, { steps: 4 });
    await expectDisabled(page, "3D AXO");
    assert.notDeepEqual(await polygon(page, "room-living"), geometry.rooms[0].polygon);
    await expectMeasurements(page, originalLivingReadings);
    await page.mouse.up();
    await visible(page, '[role="status"]', "Unsaved changes");
    assert.ok(await page.$('button[aria-label="Redo"]:disabled'));
    const roomA = await polygon(page, "room-living");
    const roomB = await polygon(page, "room-kitchen");
    const shared = roomA[1][0];
    assert.ok(shared > 5250 && shared < 5350);
    const widthMm = shared - 500;
    const draftReadings = [`${(widthMm / 1000).toFixed(2)} m`, "6.00 m", `${(widthMm * 6000 / 1_000_000).toFixed(2)} m²`];
    await expectMeasurements(page, draftReadings);
    assert.equal(roomB[0][0], shared);
    await wallStartsAt(page, sheet, shared);
    assert.equal(await page.$eval(sheet + " " + door, element => element.getAttribute("points")),
      shared + ",-1550 " + shared + ",-2450");
    mkdirSync("tests/artifacts/studio", { recursive: true });
    await visible(page, '[aria-label="Validation for Working draft"]', "Validation ·");
    await page.screenshot({ path: "tests/artifacts/studio/saved-plan-desktop.png" });
    const draftToken = await page.$eval(sheet, node => node.dataset.draftToken);
    const draftImage = await openAxo(page, "Unsaved draft · based on revision 1", draftToken);
    assert.notEqual(draftImage, orbit);
    await visible(page, inspector, original.id);
    await visible(page, inspector, draftToken);
    await expectMeasurements(page, draftReadings);
    await page.screenshot({ path: "tests/artifacts/studio/saved-plan-3d.png" });
    await studioButton(page, "Undo").click();
    await visible(page, snapshotLabel, "Saved revision 1");
    await visible(page, inspector, original.id);
    await expectMeasurements(page, originalLivingReadings);
    assert.equal(await pixels(page), orbit);
    await studioButton(page, "Redo").click();
    await visible(page, snapshotLabel, "Unsaved draft · based on revision 1");
    await visible(page, inspector, draftToken);
    await expectMeasurements(page, draftReadings);
    assert.equal(await pixels(page), draftImage);
    await studioButton(page, "2D PLAN").click();
    await page.waitForSelector(edge("east"));
    const resizeStart = await screenPoint(page, [shared, 3500]);
    const resizePreview = await screenPoint(page, [shared + 400, 3500]);
    await page.mouse.move(resizeStart.x, resizeStart.y);
    await page.mouse.down();
    await page.mouse.move(resizePreview.x, resizePreview.y, { steps: 4 });
    await expectDisabled(page, "3D AXO");
    assert.notDeepEqual(await polygon(page, "room-living"), roomA);
    await expectMeasurements(page, draftReadings);
    await page.keyboard.press("Escape");
    await page.mouse.up();
    assert.equal(await openAxo(page, "Unsaved draft · based on revision 1", draftToken), draftImage);
    const savedResponse = page.waitForResponse(response => response.url() === base + api + "/revisions"
      && response.request().method() === "POST");
    await page.evaluate(() => { window.studioSave.hold = true; });
    await studioButton(page, "Save draft").click();
    assert.equal((await savedResponse).status(), 201);
    await page.waitForFunction(() => window.studioSave.release);
    const saved = await page.evaluate(() => window.studioSave.saved);
    assert.ok(await page.$('button[aria-label="Saving draft"]:disabled'));
    await visible(page, inspector, draftToken);
    await expectMeasurements(page, draftReadings);
    assert.ok(await page.$('button[aria-label="Undo"]:disabled'));
    await studioButton(page, "2D PLAN").click();
    await drag(page, [2000, 7200], [200, 0]);
    assert.deepEqual(await polygon(page, "room-study"), geometry.rooms[2].polygon);
    assert.equal(await openAxo(page, "Unsaved draft · based on revision 1", draftToken), draftImage);
    await page.evaluate(() => window.studioSave.release());
    await visible(page, snapshotLabel, "Saved revision 2");
    await visible(page, inspector, saved.id);
    assert.ok(!(await page.$eval(inspector, node => node.textContent)).includes(draftToken));
    await expectMeasurements(page, draftReadings);
    assert.equal(await pixels(page), draftImage);
    await studioButton(page, "Reset Camera").click();
    await expectZoom(page, "100%");
    await visible(page, "body", "CAMERA RESET");
    const savedFit = await pixels(page);
    assert.notEqual(savedFit, draftImage);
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
    await visible(page, inspector, "Select a room to inspect it.");
    await expectMeasurements(page);
    const reopenedLiving = await screenPoint(page, [2300, 4000]);
    await page.mouse.click(reopenedLiving.x, reopenedLiving.y);
    await visible(page, inspector, saved.id);
    assert.equal(await page.$eval(sheet, node => node.dataset.revisionId), saved.id);
    await expectMeasurements(page, draftReadings);
    assert.equal(await openAxo(page, "Saved revision 2", saved.id), savedFit);
    await page.locator('a[href="/plans?plan=' + planId + '"]').click();
    await visible(page, '[role="status"]', "Saved draft revision 2");
    await wallStartsAt(page, '[aria-label="Saved draft geometry"]', shared);

    await page.setViewport({ width: 390, height: 844, isMobile: true, hasTouch: true });
    await page.goto(base + "/cad?plan=" + planId, { waitUntil: "domcontentloaded" });
    await visible(page, '[role="status"]', "Revision 2");
    const mobileFit = await openAxo(page, "Saved revision 2", saved.id, { mobile: true });
    await orbitAndPinch(page, mobileFit);
    await studioButton(page, "Toggle Findings").click();
    await visible(page, inspector, saved.id);
    await studioButton(page, "Close copilot drawer").click();
    await studioButton(page, "2D PLAN").click();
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
    await expectMeasurements(page, originalStudyReadings);
    assert.ok(await page.$eval("main", node => node.getBoundingClientRect().right <= innerWidth + 1));
    await visible(page, '[aria-label="Validation for Working draft"]', "Validation ·");
    await page.screenshot({ path: "tests/artifacts/studio/saved-plan-mobile.png" });
  });

test("two Studio sessions retain the stale draft through cancelled navigation and comparison, then reapply",
  { timeout: 90000 }, async t => {
    const browser = await launchBrowser({ webgl2: true });
    t.after(() => browser.close());
    const jar = await account();
    const { planId, api, brief, original } = await seedStudio(jar);
    const winner = await studioPage(browser, jar);
    const losing = await studioPage(browser, jar);
    await Promise.all([winner, losing].map(enablePixelCapture));
    const path = base + "/studio?plan=" + planId;
    await winner.goto(path, { waitUntil: "domcontentloaded" });
    await losing.goto(path, { waitUntil: "domcontentloaded" });
    await Promise.all([winner, losing].map(page => visible(page, '[role="status"]', "Revision 1")));

    await drag(winner, [1900, 7200], [300, 0]);
    const winningRoom = await polygon(winner, "room-study");
    await losing.bringToFront();
    const study = await screenPoint(losing, [1900, 7200]);
    await losing.mouse.click(study.x, study.y);
    await losing.waitForSelector(edge("east"));
    await drag(losing, [3201, 7301], [-220, 0]);
    const losingRoom = await polygon(losing, "room-study");
    const losingWidthMm = losingRoom[1][0] - losingRoom[0][0];
    assert.ok(losingWidthMm < 2200);
    const losingReadings = [`${(losingWidthMm / 1000).toFixed(2)} m`, "0.80 m",
      `${(losingWidthMm * 800 / 1_000_000).toFixed(2)} m²`];
    await expectMeasurements(losing, losingReadings);
    const losingToken = await losing.$eval(sheet, node => node.dataset.draftToken);
    assert.notDeepEqual(winningRoom, losingRoom);
    await winner.bringToFront();
    await studioButton(winner, "Save draft").click();
    await visible(winner, '[role="status"]', "Saved revision 2");
    const winnerId = await winner.$eval(sheet, node => node.dataset.revisionId);
    const winnerImage = await openAxo(winner, "Saved revision 2", winnerId);

    await losing.bringToFront();
    const losingImage = await openAxo(losing, "Unsaved draft · based on revision 1", losingToken);
    assert.notEqual(losingImage, winnerImage);
    const stale = losing.waitForResponse(response => response.url() === base + api + "/revisions"
      && response.request().method() === "POST");
    await studioButton(losing, "Save draft").click();
    const staleResponse = await stale;
    assert.equal(staleResponse.status(), 409);
    const conflict = await staleResponse.json();
    assert.equal(conflict.code, "stale_revision");
    assert.equal(conflict.currentRevisionId, winnerId);
    await visible(losing, '[role="alert"]', "Your edits are still here.");
    await expectMeasurements(losing, losingReadings);
    assert.equal(countRevisions(planId), 2);
    assert.ok(await losing.evaluate(() => [...document.querySelectorAll("button")]
      .some(button => button.disabled && button.textContent.includes("Save draft"))));

    const navigationWarning = waitForDialog(losing, false);
    await losing.locator('a[href="/plans?plan=' + planId + '"]').click();
    assert.equal(await navigationWarning, "beforeunload");
    assert.equal(losing.url(), path);
    assert.equal(await pixels(losing), losingImage);

    await studioButton(losing, "Review latest revision").click();
    await visible(losing, '[aria-label="Validation for Compared revision 2"]', brief.id);
    await visible(losing, '[aria-label="Validation for Compared revision 2"]', "Validation ·");
    await visible(losing, inspector, losingToken);
    await expectMeasurements(losing, losingReadings);
    assert.equal(await pixels(losing), losingImage);
    const compared = await losing.$eval('[aria-label="Comparison revision geometry"] [data-element-id="room-study"]',
      element => element.getAttribute("points"));
    assert.equal(compared, winningRoom.map(([x, y]) => x + "," + -y).join(" "));
    const discardWarning = waitForDialog(losing, false);
    await studioButton(losing, "Discard draft and reopen latest").click();
    assert.equal(await discardWarning, "confirm");
    await visible(losing, snapshotLabel, "Unsaved draft · based on revision 1");
    await visible(losing, inspector, losingToken);
    assert.equal(await pixels(losing), losingImage);
    await studioButton(losing, "Undo").click();
    await visible(losing, snapshotLabel, "Saved revision 1");
    await visible(losing, inspector, original.id);
    assert.notEqual(await pixels(losing), losingImage);
    await studioButton(losing, "Redo").click();
    await visible(losing, inspector, losingToken);
    assert.equal(await pixels(losing), losingImage);
    await losing.setViewport({ width: 390, height: 844 });
    await visible(losing, "main p", "A newer revision was saved. Open Findings to review it.");
    await studioButton(losing, "Toggle Findings").click();
    await visible(losing, inspector, losingToken);
    await studioButton(losing, "Close copilot drawer").click();
    await losing.setViewport({ width: 1600, height: 1000 });
    assert.equal(await pixels(losing), losingImage);
    const confirmDiscard = waitForDialog(losing, true);
    await studioButton(losing, "Discard draft and reopen latest").click();
    assert.equal(await confirmDiscard, "confirm");
    await visible(losing, '[role="status"]', "Revision 2");
    assert.deepEqual(await polygon(losing, "room-study"), winningRoom);
    assert.ok(await losing.$('button[aria-label="Undo"]:disabled'));
    assert.equal(await losing.$(canvas), null);
    assert.equal(await openAxo(losing, "Saved revision 2", winnerId), winnerImage);
    await studioButton(losing, "2D PLAN").click();
    await drag(losing, [2200, 7200], [0, -220]);
    await visible(losing, '[role="status"]', "Unsaved changes");
    await studioButton(losing, "Save draft").click();
    await visible(losing, '[role="status"]', "Saved revision 3");
    assert.equal(countRevisions(planId), 3);
  });

test("saved Studio handles unavailable WebGL 2 and live context loss while 2D still saves", { timeout: 90000 }, async t => {
  const browser = await launchBrowser({ webgl2: true });
  t.after(() => browser.close());
  const jar = await account();
  const { planId, original } = await seedStudio(jar, { wallFree: true });
  const url = base + "/studio?plan=" + planId;
  const blocked = await studioPage(browser, jar);
  await blocked.setRequestInterception(true);
  const moduleRequested = new Promise(resolve => blocked.on("request", request => {
    if (/\/assets\/axo-renderer-[^/]+\.js$/.test(request.url())) {
      resolve(() => request.continue());
      return;
    }
    return request.continue();
  }));
  await blocked.evaluateOnNewDocument(() => {
    const raw = HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext = function (kind, options) {
      return kind === "webgl2" ? null : raw.call(this, kind, options);
    };
  });
  await blocked.goto(url, { waitUntil: "domcontentloaded" });
  await visible(blocked, '[role="status"]', "Revision 1");
  await studioButton(blocked, "3D AXO").click();
  await visible(blocked, '[aria-label="3D renderer"]', "Loading 3D…");
  await expectDisabled(blocked, "Reset Camera");
  await (await moduleRequested)();
  await unavailableAxo(blocked, original.id);
  await drag(blocked, [1900, 7200], [300, 0]);
  await visible(blocked, '[role="status"]', "Unsaved changes");
  await studioButton(blocked, "Save draft").click();
  await visible(blocked, '[role="status"]', "Saved revision 2");
  const second = await blocked.$eval(sheet, node => node.dataset.revisionId);

  const page = await studioPage(browser, jar);
  await enablePixelCapture(page);
  await page.goto(url, { waitUntil: "domcontentloaded" });
  await visible(page, '[role="status"]', "Revision 2");
  await openAxo(page, "Saved revision 2", second);
  await visible(page, "main", "No walls are modeled in this plan.");
  await page.$eval(canvas, element => element.getContext("webgl2").getExtension("WEBGL_lose_context").loseContext());
  await unavailableAxo(page, second);
  await drag(page, [2200, 7200], [0, -220]);
  await visible(page, '[role="status"]', "Unsaved changes");
  await studioButton(page, "Save draft").click();
  await visible(page, '[role="status"]', "Saved revision 3");
  assert.equal(countRevisions(planId), 3);
});

test("saved Studio keeps 3D disabled on an unreadable revision", { timeout: 45000 }, async t => {
  const browser = await launchBrowser();
  t.after(() => browser.close());
  const jar = await account();
  const { planId, api } = await seedStudio(jar);
  const page = await studioPage(browser, jar);
  await page.evaluateOnNewDocument(api => {
    const raw = window.fetch.bind(window);
    window.fetch = async (input, options) => {
      const response = await raw(input, options);
      if (typeof input !== "string" || !input.endsWith(api) || !response.ok) return response;
      const plan = await response.json();
      delete plan.head.geometry.walls[0].heightMm;
      return Response.json(plan);
    };
  }, api);
  await page.goto(base + "/studio?plan=" + planId, { waitUntil: "domcontentloaded" });
  await visible(page, '[role="alert"]', "The revision geometry is unreadable.");
  await expectDisabled(page, "3D AXO");
  assert.equal(await page.$(canvas), null);
});

async function enablePixelCapture(page) {
  await page.evaluateOnNewDocument(() => {
    const raw = HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext = function (kind, options) {
      return raw.call(this, kind, kind === "webgl2" ? { ...options, preserveDrawingBuffer: true } : options);
    };
  });
}

async function pixels(page) {
  return page.$eval(canvas, async element => {
    await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    return element.toDataURL();
  });
}

async function openAxo(page, label, identity, { mobile = false } = {}) {
  await page.bringToFront();
  await studioButton(page, "3D AXO").click();
  await visible(page, snapshotLabel, label);
  await visible(page, '[aria-label="3D renderer"]', "Drag to orbit");
  if (!mobile) await visible(page, inspector, identity);
  await page.waitForFunction(selector => {
    const element = document.querySelector(selector);
    if (!element?.checkVisibility()) return false;
    const gl = element.getContext("webgl2");
    if (!(gl instanceof WebGL2RenderingContext)) return false;
    const data = new Uint8Array(gl.drawingBufferWidth * gl.drawingBufferHeight * 4);
    gl.readPixels(0, 0, gl.drawingBufferWidth, gl.drawingBufferHeight, gl.RGBA, gl.UNSIGNED_BYTE, data);
    let colored = 0;
    for (let i = 3; i < data.length; i += 4) {
      if (data[i] > 0 && data[i - 1] !== data[i - 3] && ++colored > 100) return true;
    }
    return false;
  }, {}, canvas);
  return pixels(page);
}

async function expectZoom(page, value) {
  await visible(page, 'button[aria-label="Zoom out"] + span', value);
}

async function orbitAndPinch(page, fit) {
  const element = await page.$(canvas);
  const bounds = await element.boundingBox();
  const x = bounds.x + bounds.width / 2;
  const y = bounds.y + bounds.height / 2;
  await page.touchscreen.touchStart(x, y);
  await page.touchscreen.touchMove(x + 28, y + 20);
  await page.touchscreen.touchEnd();
  assert.notEqual(await pixels(page), fit);
  const session = await page.createCDPSession();
  try {
    for (const [type, distance] of [["touchStart", 30], ["touchMove", 65], ["touchEnd", 0]]) {
      await session.send("Input.dispatchTouchEvent", { type, touchPoints: distance
        ? [{ x: x - distance, y, id: 1 }, { x: x + distance, y, id: 2 }] : [] });
    }
  } finally {
    await session.detach();
  }
  await page.waitForFunction(() => Number.parseInt(document.querySelector(
    'button[aria-label="Zoom out"] + span').textContent, 10) > 100);
}

async function expectDisabled(page, name) {
  await page.waitForFunction(name => [...document.querySelectorAll("button:disabled")]
    .some(node => node.getAttribute("aria-label") === name || node.textContent.trim() === name), {}, name);
}

async function unavailableAxo(page, identity) {
  await visible(page, '[role="alert"]',
    "3D is unavailable. Use 2D PLAN to continue editing. Try a WebGL 2–capable browser or device to open 3D.");
  for (const name of ["Zoom in", "Zoom out", "Reset Camera"]) await expectDisabled(page, name);
  await visible(page, inspector, identity);
  await studioButton(page, "2D PLAN").click();
  await page.waitForSelector(sheet);
}

async function seedStudio(jar, { wallFree = false } = {}) {
  const owned = await project(jar);
  const planId = owned.plans[0].id;
  const api = "/api/v1/plans/" + planId;
  const brief = await confirm(owned.id, v1, jar);
  const geometry = sample();
  if (wallFree) {
    geometry.walls = [];
    geometry.openings = [];
  }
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
