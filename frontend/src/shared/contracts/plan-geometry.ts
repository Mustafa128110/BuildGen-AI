export type PointMm = [number, number];
export type RingMm = PointMm[];

export interface RectilinearRoom {
  id: string;
  type: string;
  polygon: RingMm;
}

export type GeoJSONFootprint =
  | { type: "Polygon"; coordinates: RingMm[] }
  | { type: "MultiPolygon"; coordinates: RingMm[][] };

export interface PolygonZone {
  id: string;
  type: string;
  geometry: GeoJSONFootprint;
}

export type PlanRoom = RectilinearRoom | PolygonZone;

export function footprintParts(geometry: GeoJSONFootprint): RingMm[][] {
  return geometry.type === "Polygon" ? [geometry.coordinates] : geometry.coordinates;
}

export function roomParts(room: PlanRoom): RingMm[][] {
  return "polygon" in room ? [[room.polygon]] : footprintParts(room.geometry);
}

export function translateRoom(room: PlanRoom, dx: number, dy: number): PlanRoom {
  const translate = (ring: RingMm): RingMm => ring.map(([x, y]) => [x + dx, y + dy]);
  if ("polygon" in room) return { ...room, polygon: translate(room.polygon) };
  const { geometry } = room;
  return { ...room, geometry: geometry.type === "Polygon"
    ? { ...geometry, coordinates: geometry.coordinates.map(translate) }
    : { ...geometry, coordinates: geometry.coordinates.map(part => part.map(translate)) } };
}

export function roomBounds(room: PlanRoom) {
  let left = Infinity, bottom = Infinity, right = -Infinity, top = -Infinity;
  for (const [outline] of roomParts(room)) {
    for (const [x, y] of outline) {
      left = Math.min(left, x);
      bottom = Math.min(bottom, y);
      right = Math.max(right, x);
      top = Math.max(top, y);
    }
  }
  return { left, bottom, right, top };
}

export interface PlanWall {
  id: string;
  start: PointMm;
  end: PointMm;
  thicknessMm: number;
  heightMm: number;
}

export interface PlanOpening {
  id: string;
  kind: "door" | "window";
  wallId: string;
  offsetMm: number;
  widthMm: number;
  heightMm: number;
  sillMm: number;
}

export interface PlanGeometry {
  schemaVersion: 1;
  units: "mm";
  plot: RingMm;
  rooms: PlanRoom[];
  walls: PlanWall[];
  openings: PlanOpening[];
  entrances?: PolygonZone[];
  interiorBoundary?: GeoJSONFootprint;
}
