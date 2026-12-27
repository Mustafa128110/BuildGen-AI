import { isId, isRecord, plotLimit } from "../../../shared/contracts/brief";
import type { PlanGeometry, PlanRoom, PointMm, RingMm } from "@/shared/contracts/plan-geometry";
import { wallLength } from "../model/geometry-edits";

function integer(value: unknown, min: number, max: number): value is number {
  return typeof value === "number" && Number.isInteger(value) && value >= min && value <= max;
}

function point(value: unknown): value is PointMm {
  return Array.isArray(value) && value.length === 2 && value.every(n => integer(n, -plotLimit, plotLimit));
}

function rectilinear(a: PointMm, b: PointMm) {
  return (a[0] === b[0]) !== (a[1] === b[1]);
}

function touches(a: PointMm, b: PointMm, c: PointMm, d: PointMm) {
  return ([0, 1] as const).every(axis =>
    Math.max(Math.min(a[axis], b[axis]), Math.min(c[axis], d[axis])) <=
    Math.min(Math.max(a[axis], b[axis]), Math.max(c[axis], d[axis])),
  );
}

function ring(value: unknown): value is RingMm {
  if (!Array.isArray(value) || value.length < 4 || value.length > 128 || !value.every(point)
      || new Set(value.map(p => p.join(","))).size !== value.length) return false;
  const edges = value.map((p, i) => [p, value[(i + 1) % value.length]] as const);
  let doubleArea = 0;
  for (const [index, [a, b]] of edges.entries()) {
    if (!rectilinear(a, b)) return false;
    doubleArea += a[0] * b[1] - b[0] * a[1];
    const [, next] = edges[(index + 1) % edges.length];
    if (([0, 1] as const).some(axis => (b[axis] - a[axis]) * (next[axis] - b[axis]) < 0)) return false;
    for (let j = index + 2; j < edges.length; j++) {
      if (index === 0 && j === edges.length - 1) continue;
      if (touches(a, b, ...edges[j])) return false;
    }
  }
  return doubleArea > 0;
}

function hasExactFields(value: Record<string, unknown>, fields: readonly string[]) {
  return Object.keys(value).length === fields.length && fields.every(field => Object.hasOwn(value, field));
}

const geometryFields = ["schemaVersion", "units", "plot", "rooms", "walls", "openings"];
const roomFields = ["id", "type", "polygon"];
const wallFields = ["id", "start", "end", "thicknessMm", "heightMm"];
const openingFields = ["id", "kind", "wallId", "offsetMm", "widthMm", "heightMm", "sillMm"];

export function isWorkingGeometry(value: unknown): value is PlanGeometry {
  if (!isRecord(value) || !hasExactFields(value, geometryFields) || value.schemaVersion !== 1 || value.units !== "mm" || !ring(value.plot)
      || !Array.isArray(value.rooms) || value.rooms.length > 100 || !Array.isArray(value.walls)
      || value.walls.length > 400 || !Array.isArray(value.openings) || value.openings.length > 400) return false;
  const length = (n: unknown) => integer(n, 1, 2 * plotLimit);
  const offset = (n: unknown) => integer(n, 0, 2 * plotLimit);
  const ids = new Set<string>();
  for (const item of [...value.rooms, ...value.walls, ...value.openings]) {
    if (!isRecord(item) || !isId(item.id) || ids.has(item.id)) return false;
    ids.add(item.id);
  }
  const walls = value.walls;
  return value.rooms.every(room => hasExactFields(room, roomFields) && isId(room.type) && ring(room.polygon))
    && value.walls.every(wall => hasExactFields(wall, wallFields) && point(wall.start) && point(wall.end) && rectilinear(wall.start, wall.end)
      && length(wall.thicknessMm) && length(wall.heightMm))
    && value.openings.every(opening => {
      const wall = walls.find(item => item.id === opening.wallId);
      return hasExactFields(opening, openingFields) && wall && ["door", "window"].includes(opening.kind) && offset(opening.offsetMm) && offset(opening.sillMm)
        && length(opening.widthMm) && length(opening.heightMm)
        && opening.offsetMm + opening.widthMm <= wallLength(wall) && opening.sillMm + opening.heightMm <= wall.heightMm;
    });
}

export function movedZone(geometry: PlanGeometry, room: PlanRoom, x: number, y: number): PlanGeometry {
  const polygon = room.polygon;
  const dx = x - Math.min(...polygon.map(point => point[0]));
  const dy = y - Math.min(...polygon.map(point => point[1]));
  if (dx === 0 && dy === 0) return geometry;
  return { ...geometry, rooms: geometry.rooms.map(item => item.id === room.id
    ? { ...item, polygon: polygon.map(([px, py]) => [px + dx, py + dy]) }
    : item) };
}
