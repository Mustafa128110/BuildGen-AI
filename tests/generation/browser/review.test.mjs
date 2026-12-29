import assert from "node:assert/strict";
import { mkdirSync, readFileSync } from "node:fs";
import test from "node:test";
import { startMemberViewFixture } from "../../features/support/member-view-fixture.mjs";
import { launchBrowser } from "../../support/browser.mjs";

const projectId = "a8b16ce9-dcb5-4645-af9a-467859e71a1a";
const planId = "272f5cec-bafd-48af-bf04-2474ae7c5311";
const briefVersionId = "7aaea45a-5c60-4087-a8d8-4cdf851a3b65";
const candidateId = "fb1393bc-830e-42b5-a362-52cb599dd587";
const brief = JSON.parse(readFileSync(new URL("../../requirements/fixtures/canonical.json", import.meta.url)));
const { entries } = JSON.parse(readFileSync(new URL("../../../backend/buildgen_api/generation_data/catalogue-v1.json", import.meta.url)));
const version = { id: briefVersionId, brief, confirmedAt: "2026-01-01T00:00:00Z" };
const legacy = { ...version, id: "d8b4ef71-9d67-4f9c-9981-5945eb105c1c",
  brief: { name: "Legacy brief fixture", text: "", plotWidthMm: 10001, plotDepthMm: 8000, requiredRoomTypes: ["bedroom"] } };
const unsupported = { ...version, id: "9cb55df7-730d-4851-8025-88f5b247746f", brief: { ...brief, schemaVersion: 2 } };
const plan = { id: planId, name: "Main plan", projectId, head: null, history: [] };
const root = "/api/v1/plans/" + planId;
const review = '[aria-label="Candidate review"]';
const button = (page, name) => page.locator(`::-p-aria([name="${name}"][role="button"])`);

test("Chrome reviews and adopts a ResPlan polygon candidate", { timeout: 30000 }, async t => {
  const fixture = await startMemberViewFixture();
  t.after(() => fixture.stop());
  const browser = await launchBrowser();
  t.after(() => browser.close());
  const context = await browser.createBrowserContext();
  await context.setCookie(fixture.cookie);
  const page = await context.newPage();
  const geometry = { ...entries[0].geometry, rooms: entries[0].geometry.rooms.map(({ polygon, ...room }) => ({
    ...room, geometry: { type: "Polygon", coordinates: [[...polygon, polygon[0]]] },
  })), walls: [], openings: [],
  entrances: [{ id: "entry", type: "front_door", geometry: {
    type: "Polygon", coordinates: [[[0, 0], [900, 0], [900, 150], [0, 150], [0, 0]]],
  } }] };
  geometry.rooms[0].geometry.coordinates[0][0] = [0.5, 0];
  geometry.rooms[0].geometry.coordinates[0][4] = [0.5, 0];
  await page.setRequestInterception(true);
  page.on("request", request => {
    const url = new URL(request.url());
    if (url.origin !== fixture.base) return void request.abort();
    const respond = (data, status = 200) => request.respond({ status, contentType: "application/json", body: JSON.stringify(data) });
    if (url.pathname === root) return void respond(plan);
    if (url.pathname === "/api/v1/projects/" + projectId) {
      return void respond({ id: projectId, name: "Courtyard project", plans: [plan], briefVersions: [version] });
    }
    if (url.pathname === root + "/candidates") {
      return void respond({ ...JSON.parse(request.postData()), candidateId, projectId, planId,
        currentRevisionId: null, method: "resplan", briefName: brief.name, briefConfirmedAt: version.confirmedAt,
        createdAt: version.confirmedAt, geometry,
        roomMapping: { "bedroom-east": "zone-east", "bedroom-west": "zone-west", "bath-main": "zone-bath" },
        checks: { schemaVersion: 1, structural: "pass", warnings: [], relationshipIntent: [],
          checks: { dimensions: "unknown", area: "unknown", adjacency: "unknown", connectivity: "unknown" } },
        provenance: { adapterVersion: 1, outputVersion: 1, model: "BuildGen ResPlan 70/30", servingRelease: "browser-fixture" },
      }, 201);
    }
    if (url.pathname.endsWith("/validation")) {
      return void respond({ reportSchemaVersion: 1, validatorVersion: "1.0.0", geometryFingerprint: "sha256:" + "0".repeat(64),
        projectId, planId, briefVersionId, briefStatus: "structured", briefSchemaVersion: 1,
        subject: { kind: "candidate", candidateId }, findings: [], totals: { pass: 0, fail: 0, unknown: 0 } });
    }
    void request.continue();
  });
  await page.goto(fixture.base + "/plans?plan=" + planId);
  await page.waitForSelector("header select");
  await page.select("header select", briefVersionId);
  await button(page, "Generate floor plan").click();
  await page.waitForFunction(selector => document.querySelector(selector)?.textContent.includes("ResPlan model layout"), {}, review);
  await page.waitForSelector(`${review} path[data-element-id="entry"]`);
  assert.match(await page.$eval(`${review} path[data-element-id="zone-east"]`, path => path.getAttribute("d")), /0\.5,0/);
  await page.locator(`${review} input[type="checkbox"]`).click();
  await button(page, "Adopt as draft").click();
  await page.waitForSelector('[aria-label="Working draft geometry"] path[data-element-id="entry"]');
  assert.ok(await page.$('[aria-label="Working draft geometry"] path[data-element-id="zone-west"]'));
});

test("Chrome presents, edits and recovers a separate candidate at desktop and mobile widths", { timeout: 60000 }, async t => {
  const fixture = await startMemberViewFixture();
  t.after(() => fixture.stop());
  const browser = await launchBrowser();
  t.after(() => browser.close());
  const context = await browser.createBrowserContext();
  await context.setCookie(fixture.cookie);
  const errors = [];
  const page = await context.newPage();
  page.on("pageerror", error => errors.push(error.message));
  let source, revisionWrites = 0;
  let dropNextResponse = false;
  let noLayout = true;
  let failRecoveryOnce = false;
  let lostOperation;
  let replayedOperation;
  async function connect(tab) {
    await tab.setRequestInterception(true);
    tab.on("request", request => {
      const url = new URL(request.url());
      if (url.origin !== fixture.base) return void request.abort();
      const respond = (data, status = 200) => request.respond({ status, contentType: "application/json", body: JSON.stringify(data) });
      if (url.pathname === root) return void respond(plan);
      if (url.pathname === "/api/v1/projects/" + projectId) {
        return void respond({ id: projectId, name: "Courtyard project", plans: [plan], briefVersions: [version, legacy, unsupported] });
      }
      if (url.pathname.startsWith(root) && url.pathname.endsWith("/validation")) {
        const input = request.method() === "POST" ? JSON.parse(request.postData()) : null;
        const geometry = input?.geometry ?? source.geometry;
        const outside = geometry.rooms.some(room => room.polygon.some(([x]) => x < 0));
        const findings = outside ? [{ checkId: "GEO.PLOT_CONTAINMENT", subjectKey: "zone-east",
          reasonCode: "room_outside_plot", outcome: "fail", applicability: "applicable",
          message: "zone-east extends beyond the plot.", elementIds: ["zone-east"],
          briefRoomIds: [], evidenceIds: [], strength: null, unit: null, threshold: null,
          measuredValue: null, roomType: null }] : [];
        return void respond({
          reportSchemaVersion: 1, validatorVersion: "1.0.0", geometryFingerprint: "sha256:" + "0".repeat(64),
          projectId, planId, briefVersionId: input?.briefVersionId ?? briefVersionId,
          briefStatus: "structured", briefSchemaVersion: 1,
          subject: input ? { kind: "draft", draftToken: input.draftToken, baseRevisionId: input.baseRevisionId,
            candidateId: input.candidateId } : { kind: "candidate", candidateId },
          findings, totals: { pass: 0, fail: findings.length, unknown: 0 },
        });
      }
      if (url.pathname === root + "/revisions") {
        revisionWrites++;
        return void respond({}, 500);
      }
      if (url.pathname === root + "/candidates") {
        const input = JSON.parse(request.postData());
        assert.equal(input.briefVersionId, briefVersionId);
        if (lostOperation) {
          replayedOperation = input;
          return void respond(source);
        }
        if (noLayout) {
          noLayout = false;
          return void respond({ code: "no_usable_layout", error: "No usable layout found. No compatible catalogue entry." }, 422);
        }
        const geometry = structuredClone(entries[0].geometry);
        const warnings = [];
        if (!dropNextResponse) {
          geometry.walls = [];
          geometry.openings = [];
          geometry.rooms[0].polygon = geometry.rooms[0].polygon.map(([x, y]) => [x - 1, y]);
          warnings.push({ code: "room_outside_plot", elementIds: ["zone-east"], status: "fail", message: "zone-east extends beyond the plot." });
        }
        source = {
          ...input, candidateId, projectId, planId, currentRevisionId: null, method: dropNextResponse ? "retrieved" : "fixture",
          briefName: brief.name, briefConfirmedAt: version.confirmedAt, createdAt: version.confirmedAt,
          geometry, roomMapping: { "bedroom-east": "zone-east", "bedroom-west": "zone-west", "bath-main": "zone-bath" },
          checks: { schemaVersion: 1, structural: "pass", warnings, relationshipIntent: [],
            checks: { dimensions: "unknown", area: "unknown", adjacency: "unknown", connectivity: "unknown" } },
          provenance: { adapterVersion: 1, outputVersion: 1, fallbackReason: "timed_out", catalogueRelease: "buildgen-fyp-i-1",
            entryId: entries[0].id, authorship: entries[0].authorship, rights: entries[0].rights,
            eligibility: { exactPlot: true, exactRoomMix: true, boundsFit: true, preferredMatches: 0, relationships: [] } },
        };
        if (dropNextResponse) {
          lostOperation = input;
          return void request.abort("failed");
        }
        return void respond(source, 201);
      }
      if (url.pathname === root + "/candidates/" + candidateId) {
        if (failRecoveryOnce) {
          failRecoveryOnce = false;
          return void respond({ code: "storage_unavailable", error: "Project storage is unavailable. Try again." }, 503);
        }
        return void respond(source);
      }
      void request.continue();
    });
  }
  await connect(page);
  await page.setViewport({ width: 1440, height: 1000 });
  await page.goto(fixture.base + "/studio", { waitUntil: "domcontentloaded" });
  await page.locator('::-p-aria([name="Generate floor plan"][role="link"])').click();
  await page.locator('a[href="/plans?project=' + projectId + '"]').click();
  const planLink = 'a[href="/plans?plan=' + planId + '"]';
  await page.waitForSelector(planLink);
  await page.focus(planLink);
  await Promise.all([page.waitForNavigation({ waitUntil: "domcontentloaded" }), page.keyboard.press("Enter")]);
  await page.waitForSelector("header select", { timeout: 8000 }).catch(async error => {
    throw new Error(`Plan failed to open at ${page.url()}: ${await page.evaluate(() => document.body.innerText)} ${errors.join(" ")}`, { cause: error });
  });
  await page.select("header select", legacy.id);
  await page.waitForFunction(id => document.querySelector(`a[href$="version=${id}"]`), {}, legacy.id);
  assert.ok(await page.evaluate(() => [...document.querySelectorAll("button")]
    .some(button => button.textContent === "Generate floor plan" && button.disabled)));
  await page.select("header select", unsupported.id);
  await page.waitForFunction(() => document.querySelector("header").textContent.includes("confirm a supported version"));
  await page.select("header select", briefVersionId);
  await button(page, "Load two-room example").click();
  const active = '[aria-label="Working draft geometry"]';
  await page.waitForSelector(active);
  const draftBeforeRequest = await page.$eval(active, node => node.outerHTML);
  await button(page, "Generate floor plan").click();
  await page.waitForFunction(() => document.querySelector('[role="alert"]')?.textContent.includes("No usable layout found"));
  assert.equal(await page.$eval(active, node => node.outerHTML), draftBeforeRequest);
  assert.ok(await page.evaluate(() => [...document.querySelectorAll("button")]
    .some(button => button.textContent === "Start with empty plot" && !button.disabled)));
  assert.equal(await page.$(review), null);
  await button(page, "Retry layout request").click();
  await page.waitForSelector(review);
  assert.equal(await page.evaluate(() => document.activeElement.textContent), "Review candidate");
  await page.waitForFunction(selector => document.querySelector(selector).textContent.includes("extends beyond the plot"), {}, review);
  assert.equal(await page.$eval(active, node => node.outerHTML), draftBeforeRequest);
  const [candidateRect, draftRect] = await page.evaluate((reviewSelector, draftSelector) => [
    document.querySelector(reviewSelector).getBoundingClientRect().toJSON(),
    document.querySelector(draftSelector).getBoundingClientRect().toJSON(),
  ], review, active);
  assert.ok(candidateRect.left >= draftRect.right, "Desktop previews are side by side");
  await page.evaluate(() => document.querySelector("main nav").scrollIntoView());
  mkdirSync("tests/artifacts/generation", { recursive: true });
  await page.screenshot({ path: "tests/artifacts/generation/review-desktop.png" });
  await page.locator(`${review} input[type="checkbox"]`).click();
  await page.locator(`${review} input[name="x"]`).fill("99");
  await button(page, "Move room zone").click();
  await page.waitForFunction(() => document.querySelector('[aria-label="Validation for Edited candidate"]')
    ?.textContent.includes("0 fail"));
  assert.equal(await page.$eval(`${review} input[type="checkbox"]`, node => node.checked), false);
  await page.locator(`${review} input[type="checkbox"]`).click();
  page.once("dialog", dialog => dialog.dismiss());
  await button(page, "Adopt as draft").click();
  assert.ok(await page.$(review));
  assert.ok(await page.$(active));
  await button(page, "Reject").click();
  await page.waitForSelector(review, { hidden: true });
  assert.ok(await page.$(active));
  dropNextResponse = true;
  await button(page, "Generate floor plan").click();
  await page.waitForFunction(() => document.querySelector('[role="alert"]')?.textContent.includes("API could not be reached"));
  page.on("dialog", dialog => dialog.accept());
  await page.reload();
  await button(page, "Retry layout request").click();
  await page.waitForSelector(review);
  assert.deepEqual(replayedOperation, lostOperation);
  await page.locator(`${review} input[name="x"]`).fill("99");
  await button(page, "Move room zone").click();
  await page.waitForFunction(() => document.querySelector('[aria-label="Validation for Edited candidate"]')
    ?.textContent.includes("Validation ·"));
  failRecoveryOnce = true;
  await page.reload();
  await page.waitForFunction(() => document.querySelector('[role="alert"]')?.textContent.includes("Project storage is unavailable"));
  assert.equal(await page.$(review), null);
  await button(page, "Retry layout recovery").click();
  await page.waitForSelector(review);
  assert.equal(await page.$eval(`${review} input[name="x"]`, node => node.value), "99");
  const opened = browser.waitForTarget(target => target.opener() === page.target() && target.type() === "page");
  await page.evaluate(() => { window.open("about:blank"); });
  const otherTab = await (await opened).page();
  assert.ok(otherTab);
  await connect(otherTab);
  await otherTab.goto(page.url());
  await otherTab.waitForSelector("header select");
  assert.equal(await otherTab.$(review), null);
  await otherTab.setViewport({ width: 390, height: 844, isMobile: true, hasTouch: true });
  await otherTab.goto(fixture.base + "/studio", { waitUntil: "domcontentloaded" });
  await button(otherTab, "Toggle AI Copilot").click();
  await otherTab.locator('::-p-aria([name="Generate floor plan"][role="link"])').click();
  await otherTab.waitForSelector('a[href="/plans?project=' + projectId + '"]');
  await otherTab.close();
  await page.bringToFront();
  await page.setViewport({ width: 390, height: 844, isMobile: true, hasTouch: true });
  await page.waitForSelector(review);
  const mobile = await page.$eval(review, node => ({ right: node.getBoundingClientRect().right, viewport: innerWidth }));
  assert.ok(mobile.right <= mobile.viewport + 1, JSON.stringify(mobile));
  await page.locator(`${review} h3`).click();
  await page.screenshot({ path: "tests/artifacts/generation/review-mobile.png" });
  await page.locator(`${review} input[type="checkbox"]`).click();
  await button(page, "Adopt as draft").click();
  await page.waitForSelector('[aria-label="Working draft geometry"]');
  await page.reload();
  await page.waitForSelector('[aria-label="Working draft geometry"]');
  assert.match(await page.$eval("main", node => node.textContent), /Retrieved layout · generation timed out/);
  assert.equal(revisionWrites, 0);
  assert.deepEqual(errors, []);
});
