import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const shapes = {
  canonical: value => value?.schemaVersion === 1 && typeof value.name === "string"
    && Array.isArray(value.rooms) && value.rooms.length === 3 && Array.isArray(value.relationships),
  legacy: value => typeof value?.name === "string" && Array.isArray(value.requiredRoomTypes),
  decimals: value => Array.isArray(value) && value.length && value.every(item =>
    typeof item?.raw === "string" && ["length", "area"].includes(item.kind) && Object.hasOwn(item, "accepted")),
  invalid: value => Array.isArray(value) && value.length && value.every(item =>
    typeof item?.path === "string" && Object.hasOwn(item, "value")),
};

export function briefFixture(name) {
  const source = new URL(`./${name}.json`, import.meta.url);
  try {
    const value = JSON.parse(readFileSync(source, "utf8"));
    assert.ok(shapes[name]?.(value), "unexpected fixture shape");
    return value;
  } catch (cause) {
    throw new Error(`Could not load ${source.pathname}: ${cause.message}`, { cause });
  }
}
