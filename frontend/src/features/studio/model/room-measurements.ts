import { canonicalRingAreaMm2 } from "../../../shared/contracts/geometry-guard";
import type { RingMm } from "../../../shared/contracts/plan-geometry";

export type RoomMeasurements =
  | { kind: "rectangle"; widthMm: number; depthMm: number; areaMm2: number }
  | { kind: "polygon"; areaMm2: number }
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
