import type { PlanGeometry, PlanWall, RingMm } from "@/shared/contracts/plan-geometry";
import { replaceWall, wallLength, wallPoint } from "../../../shared/contracts/wall-geometry";
export { fixedAxis, moveWall, wallPoint } from "../../../shared/contracts/wall-geometry";

export function rectangle(x: number, y: number, width: number, depth: number): RingMm {
  return [[x, y], [x + width, y], [x + width, y + depth], [x, y + depth]];
}

export function emptyPlan(width: number, depth: number): PlanGeometry {
  return { schemaVersion: 1, units: "mm", plot: rectangle(0, 0, width, depth), rooms: [], walls: [], openings: [] };
}

export function reverseWall(geometry: PlanGeometry, wall: PlanWall): PlanGeometry {
  return {
    ...replaceWall(geometry, { ...wall, start: wall.end, end: wall.start }),
    openings: geometry.openings.map(opening => opening.wallId === wall.id
      ? { ...opening, offsetMm: wallLength(wall) - opening.offsetMm - opening.widthMm }
      : opening),
  };
}

export function slideOpening(geometry: PlanGeometry, id: string, offsetMm: number): PlanGeometry {
  const opening = geometry.openings.find(item => item.id === id);
  const wall = geometry.walls.find(item => item.id === opening?.wallId);
  if (!opening || !wall || !Number.isSafeInteger(offsetMm) ||
    offsetMm < 0 || offsetMm + opening.widthMm > wallLength(wall)) {
    throw new Error("Keep the opening within its wall and enter a whole millimetre offset.");
  }
  return { ...geometry, openings: geometry.openings.map(item => item.id === id ? { ...item, offsetMm } : item) };
}

export function splitWall(geometry: PlanGeometry, wall: PlanWall, offset: number): PlanGeometry {
  if (!Number.isSafeInteger(offset) || offset <= 0 || offset >= wallLength(wall)) {
    throw new Error("Enter a whole millimetre split strictly inside the wall.");
  }
  if (geometry.openings.some(item => item.wallId === wall.id &&
    item.offsetMm < offset && item.offsetMm + item.widthMm > offset)) {
    throw new Error("Move or remove the opening before splitting through it.");
  }
  const point = wallPoint(wall, offset);
  const first = { ...wall, id: crypto.randomUUID(), end: point };
  const second = { ...wall, id: crypto.randomUUID(), start: point };
  return {
    ...geometry,
    walls: geometry.walls.flatMap(item => item.id === wall.id ? [first, second] : [item]),
    openings: geometry.openings.map(item => {
      if (item.wallId !== wall.id) return item;
      return item.offsetMm < offset
        ? { ...item, wallId: first.id }
        : { ...item, wallId: second.id, offsetMm: item.offsetMm - offset };
    }),
  };
}

export function deleteWall(geometry: PlanGeometry, wall: PlanWall): PlanGeometry {
  return {
    ...geometry,
    walls: geometry.walls.filter(item => item.id !== wall.id),
    openings: geometry.openings.filter(item => item.wallId !== wall.id),
  };
}
