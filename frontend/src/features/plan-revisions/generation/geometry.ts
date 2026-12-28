import type { PlanGeometry, PlanRoom } from "@/shared/contracts/plan-geometry";
export { isWorkingGeometry } from "../../../shared/contracts/geometry-guard";

export function movedZone(geometry: PlanGeometry, room: PlanRoom, x: number, y: number): PlanGeometry {
  const polygon = room.polygon;
  const dx = x - Math.min(...polygon.map(point => point[0]));
  const dy = y - Math.min(...polygon.map(point => point[1]));
  if (dx === 0 && dy === 0) return geometry;
  return { ...geometry, rooms: geometry.rooms.map(item => item.id === room.id
    ? { ...item, polygon: polygon.map(([px, py]) => [px + dx, py + dy]) }
    : item) };
}
