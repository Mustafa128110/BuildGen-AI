import { isId, isRecord, plotLimit } from "./brief";
import type { PlanGeometry, PointMm } from "./plan-geometry";
import { wallLength } from "./wall-geometry";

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

export function canonicalRingAreaMm2(value: unknown): number | null {
  if (!Array.isArray(value) || value.length < 4 || value.length > 128 || !value.every(point)
      || new Set(value.map(p => p.join(","))).size !== value.length) return null;
  const edges = value.map((p, i) => [p, value[(i + 1) % value.length]] as const);
  let doubleArea = 0;
  for (const [index, [a, b]] of edges.entries()) {
    if (!rectilinear(a, b)) return null;
    doubleArea += a[0] * b[1] - b[0] * a[1];
    const [, next] = edges[(index + 1) % edges.length];
    if (([0, 1] as const).some(axis => (b[axis] - a[axis]) * (next[axis] - b[axis]) < 0)) return null;
    for (let j = index + 2; j < edges.length; j++) {
      if (index === 0 && j === edges.length - 1) continue;
      if (touches(a, b, ...edges[j])) return null;
    }
  }
  return doubleArea > 0 ? doubleArea / 2 : null;
}

function hasExactFields(value: Record<string, unknown>, fields: readonly string[]) {
  return Object.keys(value).length === fields.length && fields.every(field => Object.hasOwn(value, field));
}

const geometryFields = ["schemaVersion", "units", "plot", "rooms", "walls", "openings"];
const roomFields = ["id", "type", "polygon"];
const zoneFields = ["id", "type", "geometry"];
const wallFields = ["id", "start", "end", "thicknessMm", "heightMm"];
const openingFields = ["id", "kind", "wallId", "offsetMm", "widthMm", "heightMm", "sillMm"];

export function ringAreaMm2(ring: PointMm[]) {
  const [x0, y0] = ring[0];
  let doubleArea = 0;
  for (const [index, [x, y]] of ring.entries()) {
    const [nextX, nextY] = ring[(index + 1) % ring.length];
    doubleArea += (x - x0) * (nextY - y0) - (nextX - x0) * (y - y0);
  }
  return Math.abs(doubleArea) / 2;
}

function polygonCoordinates(value: unknown): boolean {
  return Array.isArray(value) && value.length >= 1 && value.length <= 256 && value.every(ring => {
    if (!Array.isArray(ring) || ring.length < 4 || ring.length > 8193
        || !ring.every(p => Array.isArray(p) && p.length === 2
          && p.every(n => typeof n === "number" && Math.abs(n) <= plotLimit))) return false;
    const last = ring[ring.length - 1];
    return ring[0][0] === last[0] && ring[0][1] === last[1] && ringAreaMm2(ring) > 0;
  });
}

function footprint(geometry: unknown) {
  if (!isRecord(geometry) || !hasExactFields(geometry, ["type", "coordinates"])) return false;
  const { type, coordinates } = geometry;
  if (type === "Polygon") return polygonCoordinates(coordinates);
  return type === "MultiPolygon" && Array.isArray(coordinates) && coordinates.length >= 1
    && coordinates.length <= 256 && coordinates.every(polygonCoordinates);
}

function polygonZone(value: Record<string, unknown>) {
  return hasExactFields(value, zoneFields) && isId(value.type) && footprint(value.geometry);
}

export function isWorkingGeometry(value: unknown): value is PlanGeometry {
  if (!isRecord(value)) return false;
  const optional = ["entrances", "interiorBoundary"].filter(field => Object.hasOwn(value, field));
  if (!hasExactFields(value, [...geometryFields, ...optional]) || value.schemaVersion !== 1 || value.units !== "mm"
      || canonicalRingAreaMm2(value.plot) === null
      || !Array.isArray(value.rooms) || value.rooms.length > 100 || !Array.isArray(value.walls)
      || value.walls.length > 400 || !Array.isArray(value.openings) || value.openings.length > 400
      || (Object.hasOwn(value, "interiorBoundary") && !footprint(value.interiorBoundary))
      || (Object.hasOwn(value, "entrances") && (!Array.isArray(value.entrances) || value.entrances.length > 100))) return false;
  const entrances = Array.isArray(value.entrances) ? value.entrances : [];
  const length = (n: unknown) => integer(n, 1, 2 * plotLimit);
  const offset = (n: unknown) => integer(n, 0, 2 * plotLimit);
  const ids = new Set<string>();
  for (const item of [...value.rooms, ...value.walls, ...value.openings, ...entrances]) {
    if (!isRecord(item) || !isId(item.id) || ids.has(item.id)) return false;
    ids.add(item.id);
  }
  const walls = value.walls;
  return entrances.every(zone => zone.type === "front_door" && polygonZone(zone))
    && value.rooms.every(room => Object.hasOwn(room, "geometry") ? polygonZone(room)
      : hasExactFields(room, roomFields) && isId(room.type) && canonicalRingAreaMm2(room.polygon) !== null)
    && value.walls.every(wall => hasExactFields(wall, wallFields) && point(wall.start) && point(wall.end) && rectilinear(wall.start, wall.end)
      && length(wall.thicknessMm) && length(wall.heightMm))
    && value.openings.every(opening => {
      const wall = walls.find(item => item.id === opening.wallId);
      return hasExactFields(opening, openingFields) && wall && ["door", "window"].includes(opening.kind) && offset(opening.offsetMm) && offset(opening.sillMm)
        && length(opening.widthMm) && length(opening.heightMm)
        && opening.offsetMm + opening.widthMm <= wallLength(wall) && opening.sillMm + opening.heightMm <= wall.heightMm;
    });
}
