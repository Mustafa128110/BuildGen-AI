import { roomBounds, translateRoom, type PlanGeometry, type PlanRoom } from "../../../shared/contracts/plan-geometry";
import { isWorkingGeometry } from "../../../shared/contracts/geometry-guard";
export { isWorkingGeometry } from "../../../shared/contracts/geometry-guard";

export function movedZone(geometry: PlanGeometry, room: PlanRoom, x: number, y: number): PlanGeometry {
  const { left, bottom } = roomBounds(room);
  const dx = x - left;
  const dy = y - bottom;
  if (dx === 0 && dy === 0) return geometry;
  const next = { ...geometry, rooms: geometry.rooms.map(item => item.id === room.id ? translateRoom(item, dx, dy) : item) };
  if (!isWorkingGeometry(next)) throw new Error("Keep the room within the supported coordinate range.");
  return next;
}
