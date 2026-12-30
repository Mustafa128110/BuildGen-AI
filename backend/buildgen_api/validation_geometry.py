
from collections import defaultdict
from dataclasses import dataclass, field
from itertools import combinations, pairwise

from shapely.geometry import LineString, Polygon

from .plan_geometry import Footprint, GeoJSONPolygon, Room, rectilinear


MEASURES = (
    ("WIDTH", "WidthMm", "mm"),
    ("DEPTH", "DepthMm", "mm"),
    ("AREA", "AreaMm2", "mm²"),
)


def bounds(ring):
    xs, ys = zip(*ring)
    return min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)


def measurements(ring):
    _, _, width, depth = bounds(ring)
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1])) // 2
    return width, depth, area


def footprint_has_diagonal_edges(footprint: Footprint) -> bool:
    parts = [footprint.coordinates] if isinstance(footprint, GeoJSONPolygon) else footprint.coordinates
    return any(
        start != end and not rectilinear(start, end)
        for rings in parts
        for ring in rings
        for start, end in pairwise(ring)
    )


def room_limits(requirement, room):
    if isinstance(room, Room):
        values = measurements(room.polygon)
    elif room:
        footprint = room.footprint()
        left, bottom, right, top = footprint.bounds
        values = right - left, top - bottom, footprint.area
    else:
        values = (None,) * len(MEASURES)
    for (kind, suffix, unit), value in zip(MEASURES, values):
        yield kind, unit, value, getattr(requirement, f"min{suffix}"), getattr(requirement, f"max{suffix}")


def within_bounds(value, minimum, maximum):
    return (minimum is None or minimum <= value) and (maximum is None or value <= maximum)


def wall_point(wall, offset):
    return tuple(start + offset * (end - start) // wall.length_mm for start, end in zip(wall.start, wall.end))


@dataclass
class RoomPair:
    overlap: float = 0
    shared: bool = False
    evidence: dict[str, list[str]] = field(default_factory=dict)


class GeometryEvidence:
    def __init__(self, geometry, *, relationships=True):
        self.rooms = {room.id: room for room in sorted(geometry.rooms, key=lambda room: room.id)}
        polygons = {room.id: room.footprint() for room in self.rooms.values()}
        plot = Polygon(geometry.plot)
        self.covered = {key: plot.covers(polygon) for key, polygon in polygons.items()}
        walls = [(wall, LineString([wall.start, wall.end])) for wall in sorted(geometry.walls, key=lambda wall: wall.id)]
        wall_lines = [(wall.id, line, line.bounds) for wall, line in walls]
        doors = defaultdict(list)
        hosts = {wall.id: wall for wall in geometry.walls}
        for opening in sorted(geometry.openings, key=lambda item: item.id):
            if opening.kind == "door" and opening.sillMm == 0:
                wall = hosts[opening.wallId]
                span = LineString([wall_point(wall, opening.offsetMm),
                                   wall_point(wall, opening.offsetMm + opening.widthMm)])
                doors[wall.id].append((opening.id, span))

        self.pairs = {}
        for (left_id, left), (right_id, right) in combinations(polygons.items(), 2):
            pair = (left_id, right_id)
            evidence = RoomPair()
            self.pairs[pair] = evidence
            if not left.intersects(right):
                continue
            overlap = left.intersection(right).area
            if overlap > 1e-6:
                evidence.overlap = overlap
                continue
            if not relationships:
                continue
            boundary = left.boundary.intersection(right.boundary)
            if boundary.length == 0:
                continue
            evidence.shared = True
            left_x, bottom_y, right_x, top_y = boundary.bounds
            for wall_id, line, (min_x, min_y, max_x, max_y) in wall_lines:
                if max_x < left_x or min_x > right_x or max_y < bottom_y or min_y > top_y:
                    continue
                if boundary.intersection(line).length == 0:
                    continue
                evidence.evidence.setdefault("shared_wall", [*pair, wall_id])
                for door_id, span in doors[wall_id]:
                    if boundary.covers(span):
                        evidence.evidence.setdefault("direct_door", [*pair, wall_id, door_id])
                        break
                if "direct_door" in evidence.evidence:
                    break

    def relationship_evidence(self):
        return {(*pair, kind): ids for pair, evidence in self.pairs.items()
                for kind, ids in evidence.evidence.items()}
