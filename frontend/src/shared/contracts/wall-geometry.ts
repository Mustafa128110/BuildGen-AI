import type { PlanGeometry, PlanWall, PointMm } from "./plan-geometry";

export function wallLength(wall: PlanWall): number {
  return Math.abs(wall.end[0] - wall.start[0]) + Math.abs(wall.end[1] - wall.start[1]);
}

export function wallPoint(wall: PlanWall, offset: number): PointMm {
  return [
    wall.start[0] + offset * Math.sign(wall.end[0] - wall.start[0]),
    wall.start[1] + offset * Math.sign(wall.end[1] - wall.start[1]),
  ];
}

export function fixedAxis(wall: PlanWall): 0 | 1 {
  return wall.start[0] === wall.end[0] ? 0 : 1;
}

function onWall(point: PointMm, wall: PlanWall): boolean {
  const axis = fixedAxis(wall);
  const along = axis === 0 ? 1 : 0;
  return point[axis] === wall.start[axis] &&
    point[along] >= Math.min(wall.start[along], wall.end[along]) &&
    point[along] <= Math.max(wall.start[along], wall.end[along]);
}

export function replaceWall(geometry: PlanGeometry, wall: PlanWall): PlanGeometry {
  return { ...geometry, walls: geometry.walls.map(item => item.id === wall.id ? wall : item) };
}

export function moveWall(geometry: PlanGeometry, wall: PlanWall, coordinate: number): PlanGeometry {
  const axis = fixedAxis(wall);
  if (!Number.isSafeInteger(coordinate)) throw new Error("Enter a whole millimetre for the wall position.");
  if (geometry.walls.some(other => other.id !== wall.id &&
    ([other.start, other.end].some(point => onWall(point, wall)) ||
      [wall.start, wall.end].some(point => onWall(point, other))))) {
    throw new Error("Moving joined walls together is outside this editor. Choose a wall without a junction.");
  }
  const move = (point: PointMm): PointMm => axis === 0 ? [coordinate, point[1]] : [point[0], coordinate];
  return {
    ...replaceWall(geometry, { ...wall, start: move(wall.start), end: move(wall.end) }),
    rooms: geometry.rooms.map(room => "polygon" in room ? ({
      ...room,
      polygon: room.polygon.map((point, index, ring) =>
        onWall(point, wall) && (onWall(ring[(index + 1) % ring.length], wall) ||
          onWall(ring[(index + ring.length - 1) % ring.length], wall)) ? move(point) : point),
    }) : room),
  };
}
