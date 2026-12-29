import { roomParts, translateRoom, type PlanGeometry, type PlanRoom, type PlanWall, type PointMm, type RingMm } from "../../../shared/contracts/plan-geometry";
import { isWorkingGeometry } from "../../../shared/contracts/geometry-guard";
import { moveWall } from "../../../shared/contracts/wall-geometry";

type Axis = 0 | 1;
type Segment = readonly [PointMm, PointMm];

export const sides = ["west", "east", "south", "north"] as const;
export type Side = typeof sides[number];
export type RoomEdit = { roomId: string; side?: Side };

const attachmentError = "This edit would change a modeled wall attachment.";
const sharedError = "Resize requires one unjoined wall covering the full edge of two rectangles.";
const boundsError = "Keep the room within the coordinate limits and wider than zero on both axes.";

export function snapDisplacement(mm: number): number {
  // Allow floating-point noise in the inverted screen transform around a tie.
  const snapped = Math.round((Math.abs(mm) + 1e-8) / 10) * 10;
  return snapped === 0 ? 0 : Math.sign(mm) * snapped;
}

function edges(ring: RingMm): Segment[] {
  return ring.map((point, index) => [point, ring[(index + 1) % ring.length]]);
}

export function rectangleBounds(ring: RingMm) {
  if (ring.length !== 4 || !edges(ring).every(([a, b]) => (a[0] === b[0]) !== (a[1] === b[1]))) return null;
  const x = [...new Set(ring.map(point => point[0]))].sort((a, b) => a - b);
  const y = [...new Set(ring.map(point => point[1]))].sort((a, b) => a - b);
  return x.length === 2 && y.length === 2 ? { x, y } : null;
}

function edgeFor(bounds: NonNullable<ReturnType<typeof rectangleBounds>>, side: Side) {
  const axis: Axis = side === "west" || side === "east" ? 0 : 1;
  const lower = side === "west" || side === "south";
  const [min, max] = axis === 0 ? bounds.x : bounds.y;
  const [start, end] = axis === 0 ? bounds.y : bounds.x;
  const coordinate = lower ? min : max;
  const segment: Segment = axis === 0 ? [[coordinate, start], [coordinate, end]]
    : [[start, coordinate], [end, coordinate]];
  return { axis, lower, coordinate, opposite: lower ? max : min, segment };
}

function contact([a, b]: Segment, [c, d]: Segment): Segment | null {
  const start: PointMm = [Math.max(Math.min(a[0], b[0]), Math.min(c[0], d[0])),
    Math.max(Math.min(a[1], b[1]), Math.min(c[1], d[1]))];
  const end: PointMm = [Math.min(Math.max(a[0], b[0]), Math.max(c[0], d[0])),
    Math.min(Math.max(a[1], b[1]), Math.max(c[1], d[1]))];
  return start[0] <= end[0] && start[1] <= end[1] ? [start, end] : null;
}

const wallSegment = (wall: PlanWall): Segment => [wall.start, wall.end];
const sameSegment = (a: Segment, b: Segment) => String(a) === String(b);

function positiveLength(segment: Segment | null): segment is Segment {
  return segment !== null && String(segment[0]) !== String(segment[1]);
}

function attachmentKey(polygon: RingMm, wall: PlanWall) {
  // Ignore duplicate endpoint hits from adjacent edges, including endpoints
  // already contained in a longer boundary contact.
  // Compute each intersection as a segment so that a crossing remains distinct from an overlap.
  const segments = edges(polygon).map(edge => contact(edge, wallSegment(wall)))
    .filter((hit): hit is Segment => hit !== null);
  const overlaps = segments.filter(positiveLength);
  const exposed = segments.filter(hit => !overlaps.some(overlap =>
    !positiveLength(hit) && contact(hit, overlap)));
  return [...new Set(exposed.map(segment => String(segment)))].sort().join(";");
}

function resizeSupport(geometry: PlanGeometry, room: PlanRoom, side: Side,
  bounds: NonNullable<ReturnType<typeof rectangleBounds>>) {
  const edge = edgeFor(bounds, side);
  const modeled = geometry.walls.filter(wall => positiveLength(contact(edge.segment, wallSegment(wall))));
  if (!modeled.length) return { edge };
  const [wall] = modeled;
  const neighbors = geometry.rooms.filter(other => other.id !== room.id
    && roomParts(other).flat(1).some(ring => edges(ring).some(segment => positiveLength(contact(segment, edge.segment)))));
  const [neighbor] = neighbors;
  const neighborBounds = neighbor && "polygon" in neighbor && rectangleBounds(neighbor.polygon);
  const opposite: Record<Side, Side> = { west: "east", east: "west", south: "north", north: "south" };
  if (modeled.length !== 1 || !sameSegment(contact(wallSegment(wall), wallSegment(wall))!, edge.segment)
      || neighbors.length !== 1 || !neighborBounds
      || !sameSegment(edgeFor(neighborBounds, opposite[side]).segment, edge.segment)
      || geometry.walls.some(other => other !== wall && contact(wallSegment(other), wallSegment(wall)))) {
    throw new Error(sharedError);
  }
  return { edge, wall, neighbor };
}

function replaceRoom(geometry: PlanGeometry, room: PlanRoom, polygon: RingMm) {
  return { ...geometry, rooms: geometry.rooms.map(item => item === room ? { ...room, polygon } : item) };
}

export function editRoom(geometry: PlanGeometry, { roomId, side }: RoomEdit, displacement: PointMm): PlanGeometry {
  const [dx, dy] = displacement.map(snapDisplacement);
  if (!dx && !dy) return geometry;
  const room = geometry.rooms.find(item => item.id === roomId);
  if (!room) throw new Error("Select a room to move or resize.");
  if ("geometry" in room) {
    if (side) throw new Error("Edge resizing requires a rectangular room.");
    const moved = translateRoom(room, dx, dy);
    const attachment = (zone: PlanRoom, wall: PlanWall) =>
      roomParts(zone).flat(1).some(ring => Boolean(attachmentKey(ring, wall)));
    if (geometry.walls.some(wall => attachment(room, wall) || attachment(moved, wall))) {
      throw new Error(attachmentError);
    }
    const next = { ...geometry, rooms: geometry.rooms.map(item => item === room ? moved : item) };
    if (!isWorkingGeometry(next)) throw new Error(boundsError);
    return next;
  }
  const bounds = rectangleBounds(room.polygon);
  if (!bounds) throw new Error("Select a rectangular room to move or resize.");
  let next: PlanGeometry;
  let movedWall: PlanWall | undefined;
  let neighbor: PlanRoom | undefined;
  if (side) {
    const { axis } = edgeFor(bounds, side);
    const delta = axis === 0 ? dx : dy;
    if (!delta) return geometry;
    const support = resizeSupport(geometry, room, side, bounds);
    const { coordinate, lower, opposite } = support.edge;
    const destination = coordinate + delta;
    if (lower ? destination >= opposite : destination <= opposite) throw new Error(boundsError);
    movedWall = support.wall;
    neighbor = support.neighbor;
    if (movedWall) {
      next = moveWall(geometry, movedWall, destination);
      const shifted = next.walls.find(wall => wall.id === movedWall?.id)!;
      if (next.walls.some(wall => wall !== shifted && contact(wallSegment(wall), wallSegment(shifted)))) {
        throw new Error("The shared wall would meet another wall.");
      }
    } else {
      next = replaceRoom(geometry, room, room.polygon.map(point =>
        point[axis] !== coordinate ? point : axis === 0 ? [destination, point[1]] : [point[0], destination]));
    }
  } else {
    next = replaceRoom(geometry, room, room.polygon.map(([x, y]) => [x + dx, y + dy]));
  }

  for (const [index, original] of geometry.rooms.entries()) {
    const updated = next.rooms[index];
    if ("geometry" in original || "geometry" in updated) continue;
    if (original !== room && original !== neighbor && String(original.polygon) !== String(updated.polygon)) {
      throw new Error(sharedError);
    }
    for (const [wallIndex, wall] of geometry.walls.entries()) {
      if (wall === movedWall && (original === room || original === neighbor)) continue;
      if (wall !== movedWall && original !== room && original !== neighbor) continue;
      if (attachmentKey(original.polygon, wall) !== attachmentKey(updated.polygon, next.walls[wallIndex])) {
        throw new Error(attachmentError);
      }
    }
  }
  if (!isWorkingGeometry(next)) throw new Error(boundsError);
  return next;
}

export function resizeHandles(geometry: PlanGeometry, room: PlanRoom) {
  if ("geometry" in room) return [];
  const bounds = rectangleBounds(room.polygon);
  if (!bounds) return [];
  return sides.flatMap(side => {
    const { axis } = edgeFor(bounds, side);
    const roomEdit = { roomId: room.id, side };
    const canMove = [-10, 10].some(delta => {
      try {
        editRoom(geometry, roomEdit, axis === 0 ? [delta, 0] : [0, delta]);
        return true;
      } catch {
        return false;
      }
    });
    return canMove ? [{ side, axis }] : [];
  });
}

export function resizeHandlePoint(bounds: NonNullable<ReturnType<typeof rectangleBounds>>, side: Side): PointMm {
  const { segment: [a, b] } = edgeFor(bounds, side);
  return [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
}
