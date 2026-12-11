export type PointMm = [number, number];
export type RingMm = PointMm[];

export interface PlanRoom {
  id: string;
  type: string;
  polygon: RingMm;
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
}
