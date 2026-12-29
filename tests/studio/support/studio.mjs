export const sheet = '[aria-label="Studio plan geometry"]';
export const room = id => `${sheet} [data-element-id="${id}"]`;
export const edge = side => `${sheet} [data-resize-edge="${side}"]`;
export const button = (page, name) => page.locator(`::-p-aria([name="${name}"][role="button"])`);
export const visible = (page, selector, text) => page.waitForFunction((selector, text) =>
  [...document.querySelectorAll(selector)].some(node => node.checkVisibility() && node.textContent.includes(text)), {}, selector, text);

export async function screenPoint(page, [x, y]) {
  return page.$eval(sheet, (svg, [x, y]) => {
    const point = new DOMPoint(x, -y).matrixTransform(svg.getScreenCTM());
    return { x: point.x, y: point.y };
  }, [x, y]);
}

export async function drag(page, [x, y], [dx, dy], touch = false) {
  await page.bringToFront();
  const start = await screenPoint(page, [x, y]);
  const end = await screenPoint(page, [x + dx, y + dy]);
  if (touch) {
    await page.touchscreen.touchStart(start.x, start.y);
    await page.touchscreen.touchMove(end.x, end.y);
    await page.touchscreen.touchEnd();
  } else {
    await page.mouse.move(start.x, start.y);
    await page.mouse.down();
    await page.mouse.move(end.x, end.y, { steps: 4 });
    await page.mouse.up();
  }
}

export const polygon = (page, id) => page.$eval(room(id), element =>
  element.getAttribute("points").split(" ").map(point => {
    const [x, y] = point.split(",").map(Number);
    return [x, y ? -y : 0];
  }));
