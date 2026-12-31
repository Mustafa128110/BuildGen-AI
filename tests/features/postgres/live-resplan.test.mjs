import assert from "node:assert/strict";
import test from "node:test";
import { launchBrowser } from "../../support/browser.mjs";
import { account, base, http } from "../../plan-revisions/postgres/fixture.mjs";
import { waitForF01Api } from "../../generation/postgres/ready.mjs";

const wait = (page, selector, content) => page.waitForFunction((s, c) =>
  document.querySelector(s)?.textContent.includes(c), {}, selector, content);
const button = (page, name) => page.locator(`::-p-aria([name="${name}"][role="button"])`);
const planApi = id => `/api/v1/plans/${id}`;
const inspector = '[aria-label="Plan inspector"]';
const measurementRows = page => page.$eval(inspector, element =>
  element.innerText.split("\n").filter(line => /^(Width|Depth|Floor area):/.test(line)));

test("confirmed brief through live ResPlan, adoption, translated 2D/3D draft and immutable save/reopen",
  { timeout: 120000 }, async contextTest => {
  await waitForF01Api();
  const jar = await account();
  async function read(path) {
    const response = await http.get(path, jar);
    assert.equal(response.status, 200, await response.clone().text());
    return response.json();
  }
  const browser = await launchBrowser({ webgl2: true });
  contextTest.after(() => browser.close());
  const context = await browser.createBrowserContext();
  await context.setCookie({ name: "buildgen_session", value: jar.buildgen_session,
    domain: new URL(base).hostname, path: "/", httpOnly: true });
  const page = await context.newPage();
  await page.setViewport({ width: 1440, height: 1000 });
  page.setDefaultTimeout(20000);
  await page.goto(base + "/plans");
  await page.locator('input[name="name"]').fill("Live ResPlan rehearsal");
  await button(page, "Create project").click();
  await page.waitForFunction(() => new URLSearchParams(location.search).has("plan"));
  const planUrl = page.url();
  const planId = new URL(planUrl).searchParams.get("plan");
  await page.locator('a[href^="/requirements?project="]').click();
  await page.locator("#brief-name").fill("ResPlan courtyard");
  await page.locator("#brief-plotWidthMm").fill("10001");
  await page.locator("#brief-plotDepthMm").fill("8000");
  for (const [index, type] of ["bedroom", "bedroom", "bath"].entries()) {
    await button(page, "Add room").click();
    await page.waitForSelector(`[id="brief-rooms.${index}.type"]`);
    await page.select(`[id="brief-rooms.${index}.type"]`, type);
  }
  const entranceRoomId = await page.$eval("#brief-entranceRoomId", select => select.options[1].value);
  await page.select("#brief-entranceRoomId", entranceRoomId);
  await button(page, "Review brief").click();
  await button(page, "Confirm version").click();
  await page.waitForFunction(() => new URLSearchParams(location.search).has("version"));
  const briefId = new URL(page.url()).searchParams.get("version");
  const { projectId } = await read(planApi(planId));
  const confirmed = await read(`/api/v1/projects/${projectId}/brief-versions/${briefId}`);
  assert.equal(confirmed.brief.entranceRoomId, entranceRoomId);
  await page.goto(planUrl);
  await page.waitForSelector("header select");
  await page.select("header select", briefId);
  await button(page, "Generate floor plan").click();
  const review = '[aria-label="Candidate review"]';
  const created = await page.waitForFunction(selector => {
    const candidate = document.querySelector(selector);
    const error = [...document.querySelectorAll('[role="alert"]')].find(node => node.textContent.trim());
    return candidate?.textContent || error?.textContent;
  }, {}, review).then(handle => handle.jsonValue());
  assert.match(created, /ResPlan model layout/);
  await wait(page, '[aria-label="Validation for Candidate source"] [role="status"]', "Validation ·");
  await page.locator(`${review} input[type="checkbox"]`).click();
  await button(page, "Adopt as draft").click();
  assert.equal((await read(planApi(planId))).head, null);
  await button(page, "Save draft").click();
  await wait(page, "header [role=status]", "Saved draft revision 1");
  const { head } = await read(planApi(planId));
  assert.equal(head.briefVersionId, briefId);
  assert.ok(head.candidateId);
  assert.equal(head.geometry.rooms.length, 3);
  assert.equal(head.geometry.entrances.length, 1);
  assert.equal(head.geometry.walls.length, 0);
  assert.equal(head.geometry.openings.length, 0);
  const source = await read(`${planApi(planId)}/candidates/${head.candidateId}`);
  assert.equal(source.method, "resplan");
  assert.equal(source.briefVersionId, briefId);
  assert.deepEqual(head.geometry, source.geometry);
  assert.deepEqual(head.geometry.rooms.map(room => room.id).sort(), confirmed.brief.rooms.map(room => room.id).sort());
  const report = await read(`${planApi(planId)}/revisions/${head.id}/validation`);
  assert.equal(report.subject.revisionId, head.id);
  assert.equal(report.briefVersionId, briefId);
  assert.equal(report.findings.find(item => item.checkId === "GEO.SCHEMA").outcome, "pass");
  assert.notEqual(report.findings.find(item => item.checkId === "GEO.ROOM_CONNECTIVITY").outcome, "pass");

  await page.locator('::-p-aria([name="Open in Studio"][role="link"])').click();
  const svg = '[aria-label="Studio plan geometry"]';
  const selector = `${svg} [data-element-id="${entranceRoomId}"]`;
  await page.waitForSelector(selector);
  const { x, y } = await page.$eval(selector, path => {
    const box = path.getBBox();
    for (let row = 1; row < 10; row++) {
      for (let col = 1; col < 10; col++) {
        const point = new DOMPoint(box.x + box.width * col / 10, box.y + box.height * row / 10);
        if (path.isPointInFill(point)) return point.matrixTransform(path.getScreenCTM()).toJSON();
      }
    }
    throw new Error("Could not locate an interior point of the generated room.");
  });
  const original = await page.$eval(selector, path => path.getAttribute("d"));
  await page.mouse.move(x, y);
  await page.mouse.down();
  await page.mouse.move(x + 18, y - 14, { steps: 6 });
  await page.mouse.up();
  await page.waitForFunction((s, d) => {
    const path = document.querySelector(s);
    return path && path.getAttribute("d") !== d;
  }, {}, selector, original);
  const movedPath = await page.$eval(selector, path => path.getAttribute("d"));
  await wait(page, inspector, "Floor area:");
  const readings = await measurementRows(page);
  assert.equal(readings.length, 3);
  assert.match(readings[0], /Width: .*m \(bounding\)/);
  assert.match(readings[2], /Floor area: .*m²/);
  await button(page, "Undo").click();
  assert.equal(await page.$eval(selector, path => path.getAttribute("d")), original);
  await button(page, "Redo").click();
  assert.equal(await page.$eval(selector, path => path.getAttribute("d")), movedPath);
  assert.deepEqual(await measurementRows(page), readings);

  await button(page, "3D AXO").click();
  await wait(page, '[aria-label="3D renderer"]', "Drag to orbit");
  await page.waitForFunction(() => {
    const canvas = document.querySelector('canvas[aria-label="3D plan model"]');
    return canvas?.getContext("webgl2") instanceof WebGL2RenderingContext;
  });
  const canvas = await page.$('canvas[aria-label="3D plan model"]');
  const orbitStart = await canvas.screenshot({ encoding: "base64" });
  const before = await canvas.boundingBox();
  await page.mouse.move(before.x + before.width / 2, before.y + before.height / 2);
  await page.mouse.down();
  await page.mouse.move(before.x + before.width / 2 + 50, before.y + before.height / 2 + 30, { steps: 6 });
  await page.mouse.up();
  assert.notEqual(await canvas.screenshot({ encoding: "base64" }), orbitStart);
  await button(page, "Save draft").click();
  await page.waitForFunction(() => document.body.textContent.includes("Saved revision 2"));
  const reopened = (await read(planApi(planId))).head;
  assert.equal(reopened.parentRevisionId, head.id);
  assert.equal(reopened.briefVersionId, briefId);
  assert.equal(reopened.candidateId, head.candidateId);
  assert.notDeepEqual(reopened.geometry.rooms, head.geometry.rooms);
  const prior = await read(`${planApi(planId)}/revisions/${head.id}`);
  assert.deepEqual(prior.geometry, head.geometry);
  await page.reload();
  await page.waitForFunction((s, revision) => document.querySelector(s)?.dataset.revisionId === revision,
    {}, svg, reopened.id);
  assert.equal(await page.$eval(selector, path => path.getAttribute("d")), movedPath);
  await button(page, "3D AXO").click();
  await wait(page, '[aria-label="3D snapshot"]', "Saved revision 2");
  await wait(page, '[aria-label="3D renderer"]', "Drag to orbit");
});
