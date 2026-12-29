import { canonicalRingAreaMm2, ringAreaMm2 } from "../../../shared/contracts/geometry-guard";
import { roomBounds, roomParts, type PlanRoom, type RingMm } from "../../../shared/contracts/plan-geometry";

export type RoomMeasurements =
  | { kind: "rectangle"; widthMm: number; depthMm: number; areaMm2: number }
  | { kind: "polygon"; areaMm2: number }
  | { kind: "footprint"; widthMm: number; depthMm: number; areaMm2: number }
  | { kind: "unsupported" };

export function measureRoom(polygon: RingMm): RoomMeasurements {
  const areaMm2 = canonicalRingAreaMm2(polygon);
  if (areaMm2 === null) return { kind: "unsupported" };

  const x = polygon.map(point => point[0]);
  const y = polygon.map(point => point[1]);
  const widthMm = Math.max(...x) - Math.min(...x);
  const depthMm = Math.max(...y) - Math.min(...y);
  if (areaMm2 === widthMm * depthMm) return { kind: "rectangle", widthMm, depthMm, areaMm2 };
  return { kind: "polygon", areaMm2 };
}

export function measureZone(room: PlanRoom): RoomMeasurements {
  if ("polygon" in room) return measureRoom(room.polygon);
  const areaMm2 = roomParts(room).reduce((area, [outline, ...holes]) =>
    area + holes.reduce((partArea, hole) => partArea - ringAreaMm2(hole), ringAreaMm2(outline)), 0);
  const { left, bottom, right, top } = roomBounds(room);
  return { kind: "footprint", widthMm: right - left, depthMm: top - bottom, areaMm2 };
}
