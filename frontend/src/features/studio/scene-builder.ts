import {
  BufferGeometry, DoubleSide, Float32BufferAttribute, Group, LineBasicMaterial, LineLoop,
  Mesh, MeshLambertMaterial, Path, Shape, ShapeGeometry, Vector2, Vector3,
} from "three";
import { roomParts, type PlanOpening, type PlanWall, type PointMm, type RingMm } from "../../shared/contracts/plan-geometry";
import { wallLength } from "../../shared/contracts/wall-geometry";
import type { StudioPlanSnapshot } from "./contracts";

function point([x, y]: PointMm) {
  return new Vector3(x / 1000, 0, -y / 1000);
}

function roomSurface([exterior, ...holes]: RingMm[]) {
  const vectors = (ring: RingMm) => ring.map(([x, y]) => new Vector2(x / 1000, y / 1000));
  const outline = new Shape(vectors(exterior));
  outline.holes = holes.map(hole => new Path(vectors(hole)));
  const surface = new ShapeGeometry(outline);
  surface.rotateX(-Math.PI / 2);
  const positions = surface.getAttribute("position");
  for (let i = 0; i < positions.count; i++) positions.setY(i, 0);
  surface.computeVertexNormals();
  return surface;
}

function sortedCuts(limit: number, edges: number[]) {
  return [...new Set([0, limit, ...edges])].sort((a, b) => a - b);
}

function wallSolid(wall: PlanWall, openings: PlanOpening[]) {
  const along = sortedCuts(wallLength(wall), openings.flatMap(o => [o.offsetMm, o.offsetMm + o.widthMm]));
  const up = sortedCuts(wall.heightMm, openings.flatMap(o => [o.sillMm, o.sillMm + o.heightMm]));
  const column = new Map(along.map((cut, i) => [cut, i]));
  const row = new Map(up.map((cut, i) => [cut, i]));
  const coverage = new Int16Array(along.length * up.length);
  const index = (x: number, y: number) => x * up.length + y;
  for (const o of openings) {
    const left = column.get(o.offsetMm)!;
    const right = column.get(o.offsetMm + o.widthMm)!;
    const bottom = row.get(o.sillMm)!;
    const top = row.get(o.sillMm + o.heightMm)!;
    coverage[index(left, bottom)]++;
    coverage[index(right, bottom)]--;
    coverage[index(left, top)]--;
    coverage[index(right, top)]++;
  }
  for (let x = 0; x < along.length; x++) {
    for (let y = 0; y < up.length; y++) {
      coverage[index(x, y)] += (x ? coverage[index(x - 1, y)] : 0)
        + (y ? coverage[index(x, y - 1)] : 0) - (x && y ? coverage[index(x - 1, y - 1)] : 0);
    }
  }
  const solid = (x: number, y: number) => x >= 0 && x < along.length - 1
    && y >= 0 && y < up.length - 1 && coverage[index(x, y)] === 0;
  const positions: number[] = [];
  const indices: number[] = [];
  const quad = (a: number[], b: number[], c: number[], d: number[]) => {
    const start = positions.length / 3;
    positions.push(...a, ...b, ...c, ...d);
    indices.push(start, start + 1, start + 2, start, start + 2, start + 3);
  };
  const front = wall.thicknessMm / 2000;
  const back = -front;
  for (let x = 0; x < along.length - 1; x++) {
    const l = along[x] / 1000;
    const r = along[x + 1] / 1000;
    for (let y = 0; y < up.length - 1; y++) {
      if (!solid(x, y)) continue;
      const b = up[y] / 1000;
      const t = up[y + 1] / 1000;
      quad([l, b, front], [r, b, front], [r, t, front], [l, t, front]);
      quad([r, b, back], [l, b, back], [l, t, back], [r, t, back]);
      if (!solid(x - 1, y)) quad([l, b, back], [l, b, front], [l, t, front], [l, t, back]);
      if (!solid(x + 1, y)) quad([r, b, front], [r, b, back], [r, t, back], [r, t, front]);
      if (!solid(x, y - 1)) quad([l, b, back], [r, b, back], [r, b, front], [l, b, front]);
      if (!solid(x, y + 1)) quad([l, t, front], [r, t, front], [r, t, back], [l, t, back]);
    }
  }
  const geometry = new BufferGeometry();
  geometry.setAttribute("position", new Float32BufferAttribute(positions, 3));
  geometry.setIndex(indices);
  geometry.computeVertexNormals();
  return geometry;
}

export function buildStudioScene({ geometry }: StudioPlanSnapshot) {
  const model = new Group();
  const plot = new LineLoop(new BufferGeometry().setFromPoints(geometry.plot.map(point)),
    new LineBasicMaterial({ color: 0x5b5b5b }));
  plot.name = "plot";
  plot.renderOrder = 1;
  model.add(plot);

  for (const room of [...geometry.rooms, ...(geometry.entrances ?? [])]) {
    for (const part of roomParts(room)) {
      const entrance = room.type === "front_door";
      const zone = new Mesh(roomSurface(part), new MeshLambertMaterial({
        color: entrance ? 0xfed7aa : 0xd6e0f4, side: DoubleSide,
        polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1,
      }));
      zone.name = room.id;
      model.add(zone);
      for (const ring of part) {
        model.add(new LineLoop(new BufferGeometry().setFromPoints(ring.map(point)),
          new LineBasicMaterial({ color: entrance ? 0x9a3412 : 0x3b60c5 })));
      }
    }
  }

  for (const wall of geometry.walls) {
    const mesh = new Mesh(wallSolid(wall, geometry.openings.filter(o => o.wallId === wall.id)),
      new MeshLambertMaterial({ color: 0xf0d6af }));
    mesh.name = wall.id;
    mesh.position.copy(point(wall.start));
    mesh.rotation.y = Math.atan2(wall.end[1] - wall.start[1], wall.end[0] - wall.start[0]);
    model.add(mesh);
  }
  model.updateMatrixWorld(true);
  return model;
}

export function disposeStudioScene(model: Group) {
  for (const element of model.children) {
    if (element instanceof Mesh || element instanceof LineLoop) {
      element.geometry.dispose();
      element.material.dispose();
    }
  }
  model.clear();
}
