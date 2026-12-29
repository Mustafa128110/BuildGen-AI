import assert from "node:assert/strict";
import { mkdirSync } from "node:fs";
import test from "node:test";
import { account, base, http } from "../../plan-revisions/postgres/fixture.mjs";
import { launchBrowser } from "../../support/browser.mjs";
import { briefFixture } from "../fixtures/read.mjs";

const fixture = briefFixture("canonical");
const field = path => `[id="brief-${path}"]`;
const press = (page, name) => page.locator(`::-p-aria([name="${name}"][role="button"])`).click();
const fill = (page, path, value) => page.locator(field(path)).fill(String(value));
const choose = async (page, path, value) => {
  await page.waitForSelector(field(path));
  await page.select(field(path), value);
};
const visibleText = (page, text, selector = "main") => page.waitForFunction((wanted, target) =>
  [...document.querySelectorAll(target)].some(node => node.innerText.toLowerCase().includes(wanted.toLowerCase())), {}, text, selector);
const navigate = (page, route) => page.goto(base + route, { waitUntil: "domcontentloaded" });
const briefRoute = (project, version) => `/requirements?project=${project.id}${version ? `&version=${version}` : ""}`;
const projectRoute = project => `/api/v1/projects/${project.id}`;
const list = async (project, jar) => (await (await http.get(projectRoute(project), jar)).json()).briefVersions;
const snapshot = async (page, image) => page.screenshot({ path: `tests/artifacts/requirements/${image}.png` });

async function openBrowser(t, jar, intercept) {
  const browser = await launchBrowser();
  t.after(() => browser.close());
  const context = await browser.createBrowserContext();
  await authenticate(context, jar);
  const page = await context.newPage();
  page.setDefaultTimeout(12000);
  await page.setViewport({ width: 1440, height: 1000 });
  await page.setRequestInterception(true);
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  page.on("request", async request => {
    if (!request.url().startsWith(base + "/")) return request.abort();
    if (intercept && await intercept(request)) return;
    await request.continue();
  });
  t.after(() => assert.deepEqual(errors, [], "Unexpected page errors"));
  return { context, page };
}

const authenticate = (context, jar) => context.setCookie({
  name: "buildgen_session", value: jar.buildgen_session, domain: new URL(base).hostname, path: "/", httpOnly: true,
});

async function create(jar, name) {
  const response = await http.post("/api/v1/projects", { name }, jar);
  assert.equal(response.status, 201);
  return response.json();
}

async function addRoom(page, index, type) {
  await press(page, "Add room");
  await choose(page, `rooms.${index}.type`, type);
  return page.$eval(`tbody tr:nth-child(${index + 1}) th span`, element => element.textContent);
}

async function enterPlotAndName(page) {
  await fill(page, "name", fixture.name);
  await fill(page, "text", fixture.text);
  await fill(page, "plotWidthMm", fixture.plotWidthMm);
  await fill(page, "plotDepthMm", fixture.plotDepthMm);
}

async function enterRelationship(page, index, a, b, kind, strength) {
  await press(page, "Add relationship");
  await choose(page, `relationships.${index}.roomA`, a);
  await choose(page, `relationships.${index}.roomB`, b);
  await choose(page, `relationships.${index}.kind`, kind);
  await choose(page, `relationships.${index}.strength`, strength);
}

test("F02-01–05, F02-08, F02-12 Studio and Saved plans use the same exact brief workflow", { timeout: 90000 }, async t => {
  mkdirSync("tests/artifacts/requirements", { recursive: true });
  const jar = await account();
  const { page } = await openBrowser(t, jar);
  await navigate(page, "/studio");
  await page.locator('a[href="/requirements"]').click();
  await page.waitForSelector('main a[href="/plans"]', { visible: true }).catch(async cause => {
    throw new Error(`Expected project creation on ${page.url()}: ${await page.evaluate(() => document.body.innerText.slice(0, 1000))}`, { cause });
  });
  const project = await create(jar, "Browser courtyard project");
  await page.reload({ waitUntil: "domcontentloaded" });
  await page.locator(`a[href="${briefRoute(project)}"]`).click();
  await page.waitForSelector(field("name"));
  assert.equal(await page.$eval(field("name"), element => element.value), "");
  await page.focus("header button");
  await page.keyboard.press("Enter");
  await visibleText(page, "Enter a printable name", "#brief-name-error");
  await page.waitForFunction(() => document.activeElement?.getAttribute("role") === "alert");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Enter");
  await page.waitForFunction(() => document.activeElement?.id === "brief-name");

  await enterPlotAndName(page);
  const east = await addRoom(page, 0, "bedroom");
  const west = await addRoom(page, 1, "bedroom");
  const bath = await addRoom(page, 2, "bath");
  await page.locator("tbody tr:first-child summary").click();
  await fill(page, "rooms.0.minWidthMm", 3000);
  await fill(page, "rooms.0.maxWidthMm", 3000);
  await fill(page, "rooms.0.minDepthMm", 3100);
  await fill(page, "rooms.0.minAreaMm2", "12.3456789");
  await press(page, "Review brief");
  await press(page, "Go to first issue");
  await page.waitForFunction(() => document.activeElement?.id === "brief-rooms.0.minAreaMm2");
  await fill(page, "rooms.0.minAreaMm2", "12.345678");
  await enterRelationship(page, 0, west, bath, "direct_door", "mandatory");
  await enterRelationship(page, 1, east, west, "shared_wall", "preferred");

  await press(page, "Remove Bedroom 1");
  await visibleText(page, "Remove Bedroom 1 and these relationships?");
  await visibleText(page, "Shared wall · Preferred");
  await press(page, "Keep room");
  await page.waitForFunction(() => document.activeElement?.getAttribute("aria-label") === "Remove Bedroom 1");
  await press(page, "Review brief");
  await visibleText(page, "Bedroom × 2");
  await visibleText(page, "Bedroom 2");
  await visibleText(page, "12.345678");
  await visibleText(page, "10.001 metres");
  await visibleText(page, "Preferred");
  await page.waitForFunction(() => document.activeElement?.id === "brief-title");
  assert.deepEqual(await list(project, jar), []);
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.mouse.move(10, 80);
  await page.waitForFunction(() => getComputedStyle(document.querySelector("header button")).backgroundColor === "rgb(59, 96, 197)");
  await snapshot(page, "review-desktop-1440x1000");

  await press(page, "Back to editing");
  await fill(page, "text", "Reviewed with exact measurements.");
  await press(page, "Review brief");
  await page.setViewport({ width: 390, height: 844 });
  await page.evaluate(() => window.scrollTo(0, 0));
  assert.equal(await page.$eval("html", element => element.scrollWidth), 390);
  assert.equal(await page.$eval('[aria-label="Room table"]', element => element.scrollWidth > element.clientWidth), true);
  await snapshot(page, "review-mobile-390x844");
  await page.$eval('[aria-label="Room table"]', table => table.scrollLeft = table.scrollWidth);
  await page.$eval('#brief-rooms-heading', heading => heading.scrollIntoView());
  await snapshot(page, "review-mobile-rooms-390x844");
  await press(page, "Confirm version");
  await visibleText(page, "Confirmed version ", '[role="status"]');
  const v1 = new URL(page.url()).searchParams.get("version");
  assert.ok(v1);
  const [original] = await list(project, jar);
  assert.equal(original.id, v1);
  assert.equal(original.brief.rooms[0].minAreaMm2, 12345678);
  await page.reload({ waitUntil: "domcontentloaded" });
  await visibleText(page, v1, '[role="status"]');
  await visibleText(page, "12.345678");

  const planPath = `/plans?plan=${project.plans[0].id}`;
  await navigate(page, planPath);
  await page.waitForSelector("header select");
  await page.select("header select", v1);
  await press(page, "Load two-room example");
  await press(page, "Save draft");
  await visibleText(page, "Saved draft revision 1", '[role="status"]');
  const exactLink = 'a[href*="&version="]';
  await page.waitForSelector(exactLink, { visible: true });
  assert.equal(await page.$eval(exactLink, element => element.getAttribute("href")), briefRoute(project, v1));
  await Promise.all([page.waitForNavigation({ waitUntil: "domcontentloaded" }), page.locator(exactLink).click()]);
  assert.equal(new URL(page.url()).pathname, "/requirements");
  await visibleText(page, v1, '[role="status"]');
  await press(page, "Revise this brief");
  await press(page, "Cancel revision");
  await visibleText(page, v1, '[role="status"]');
  await press(page, "Revise this brief");
  await press(page, "Remove Bedroom 1");
  await press(page, "Remove room and relationships");
  assert.equal(await page.$eval("tbody tr:first-child th span", element => element.textContent), west);
  assert.equal(await page.$eval(field("relationships.0.roomB"), element => element.value), [bath, west].sort()[1]);
  await fill(page, "name", "Revised courtyard");
  await press(page, "Review brief");
  await press(page, "Confirm version");
  await visibleText(page, "Confirmed version ", '[role="status"]');
  const v2 = new URL(page.url()).searchParams.get("version");
  assert.notEqual(v1, v2);

  await navigate(page, planPath);
  await page.waitForSelector("header select");
  assert.equal(await page.$eval("header select", element => element.value), v1);
  await page.select("header select", v2);
  await press(page, "Save draft");
  await visibleText(page, "Saved draft revision 2", '[role="status"]');
  const plan = await (await http.get(`/api/v1/plans/${project.plans[0].id}`, jar)).json();
  assert.equal(plan.head.briefVersionId, v2);
  assert.equal(plan.history[1].briefVersionId, v1);
  assert.deepEqual((await list(project, jar)).find(version => version.id === v1), original);
  await navigate(page, briefRoute(project, v2));
  await visibleText(page, v2, '[role="status"]');
  await page.select("#brief-version-select", v1);
  await press(page, "Open version");
  await visibleText(page, v1, '[role="status"]');
});

test("F02-06 and F02-09 failures keep the reviewed values and reload retries the committed operation", { timeout: 90000 }, async t => {
  const jar = await account(), second = await account();
  const project = await create(jar, "Recovery project");
  const other = await create(jar, "Separate project");
  const secondProject = await create(second, "Second account");
  const faults = [401, 503, 201, "drop"];
  const attempts = [];
  const { page, context } = await openBrowser(t, jar, async request => {
    if (request.method() !== "POST" || !request.url().endsWith("/brief-versions")) return false;
    const body = JSON.parse(request.postData());
    attempts.push(body.confirmationId);
    const fault = faults.shift();
    if (fault === undefined) return false;
    if (fault === "drop") {
      const committed = await http.post(new URL(request.url()).pathname, body, jar);
      assert.equal(committed.status, 201);
      await request.abort("failed");
    } else {
      await request.respond({ status: fault, contentType: "application/json", body: JSON.stringify(
        fault === 201 ? { id: "invalid payload" } : { error: fault === 401
          ? "Sign in again to access your projects." : "Project storage is unavailable. Try again." },
      ) });
    }
    return true;
  });
  await navigate(page, briefRoute(project));
  await enterPlotAndName(page);
  const east = await addRoom(page, 0, "bedroom");
  await page.locator("tbody tr:first-child summary").click();
  await fill(page, "rooms.0.minAreaMm2", "12.345678");
  await page.reload({ waitUntil: "domcontentloaded" });
  await visibleText(page, "Unconfirmed draft");
  await press(page, "Resume draft");
  assert.equal(await page.$eval("tbody th span", element => element.textContent), east);
  await press(page, "Review brief");
  for (const message of ["Sign in again", "storage is unavailable", "unreadable response", "could not be reached"]) {
    await press(page, "Confirm version");
    await visibleText(page, message, '[role="alert"]');
    await visibleText(page, "12.345678");
  }
  const [committed] = await list(project, jar);
  assert.ok(committed);
  await page.reload({ waitUntil: "domcontentloaded" });
  await press(page, "Resume draft");
  await press(page, "Review brief");
  await press(page, "Confirm version");
  await visibleText(page, committed.id, '[role="status"]');
  assert.equal(new Set(attempts).size, 1);
  assert.equal((await list(project, jar)).length, 1);
  await page.reload({ waitUntil: "domcontentloaded" });
  await visibleText(page, committed.id, '[role="status"]');
  assert.equal((await page.$$("::-p-aria([name='Resume draft'])")).length, 0);

  await press(page, "Revise this brief");
  await fill(page, "plotWidthMm", "still typing");
  await navigate(page, briefRoute(other));
  await page.waitForSelector(field("name"));
  assert.equal((await page.$$("::-p-aria([name='Resume draft'])")).length, 0);
  await authenticate(context, second);
  await navigate(page, briefRoute(secondProject));
  await page.waitForSelector(field("name"));
  assert.equal((await page.$$("::-p-aria([name='Resume draft'])")).length, 0);
  await authenticate(context, jar);
  await navigate(page, briefRoute(project, committed.id));
  await press(page, "Resume draft");
  assert.equal(await page.$eval(field("plotWidthMm"), element => element.value), "still typing");
  await visibleText(page, `Revising version ${committed.id}`);
  await press(page, "Cancel revision");
  await visibleText(page, committed.id, '[role="status"]');
  await page.reload({ waitUntil: "domcontentloaded" });
  await visibleText(page, committed.id, '[role="status"]');
  assert.equal((await page.$$("::-p-aria([name='Resume draft'])")).length, 0);
});

test("F02-09 malformed or unavailable recovery leaves the editor and exact version reads usable", { timeout: 45000 }, async t => {
  const jar = await account();
  const project = await create(jar, "Recovery isolation");
  const { page } = await openBrowser(t, jar);
  const confirmed = await http.post(projectRoute(project) + "/brief-versions", fixtureWithOperation(), jar);
  assert.equal(confirmed.status, 201);
  const version = await confirmed.json();
  await navigate(page, briefRoute(project));
  await enterPlotAndName(page);
  await page.evaluate(() => {
    const key = Object.keys(sessionStorage).find(value => value.startsWith("buildgen:f02"));
    if (!key) throw new Error("Expected a draft recovery key");
    sessionStorage.setItem(key, "{malformed");
  });
  await page.reload({ waitUntil: "domcontentloaded" });
  await page.waitForSelector(field("name"));
  assert.equal(await page.$eval(field("name"), element => element.value), "");
  await page.evaluateOnNewDocument(() => {
    Object.defineProperty(window, "sessionStorage", { get() { throw new Error("storage unavailable"); } });
  });
  await navigate(page, briefRoute(project, version.id));
  await visibleText(page, version.id, '[role="status"]');
  await press(page, "Revise this brief");
  await fill(page, "name", "Edits without recovery storage");
  await visibleText(page, "Draft recovery storage is unavailable");
  await press(page, "Review brief");
  await visibleText(page, "Edits without recovery storage");
});

function fixtureWithOperation() {
  return { ...fixture, confirmationId: crypto.randomUUID() };
}
