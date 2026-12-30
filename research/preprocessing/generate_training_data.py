"""Generate training pairs from extracted ResPlan JSONL.

The default polygon export retains every source record and preserves arbitrary
outlines and graph relationships. Use --format buildgen for the constrained
editor representation, which verifies rectilinear walls, rooms, and openings.
Both formats use the estimated metric scale recorded during extraction.
"""

import argparse
import json
import math
from collections import Counter
from itertools import combinations, product
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import NAMESPACE_URL, uuid5

from jsonschema import Draft202012Validator, FormatChecker
from shapely import make_valid, set_precision
from shapely.affinity import affine_transform
from shapely.errors import GEOSException
from shapely.geometry import LineString, Polygon, box, mapping, shape
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

from extract_resplan import PROJECT_ROOT, RESEARCH_DATA_ROOT

CONTRACT = PROJECT_ROOT / "docs" / "contract-dtos.json"
GRID = 10
ROOM_TYPES = {"bedroom": "bedroom", "living": "living", "kitchen": "kitchen",
              "bathroom": "bathroom", "corridor": "corridor", "dining": "dining",
              "storage": "store", "balcony": "other", "stair": "other"}


class UnsupportedPlan(ValueError):
    """The source cannot be represented faithfully by the current contract."""


def snap(value, grid=GRID):
    return int(round(value / grid)) * grid


def polygon_parts(geometry):
    if geometry.is_empty:
        return []
    if geometry.geom_type == "Polygon":
        return [geometry]
    if hasattr(geometry, "geoms"):
        return [part for item in geometry.geoms for part in polygon_parts(item)]
    return []


def line_parts(geometry):
    if geometry.is_empty:
        return []
    if geometry.geom_type == "LineString":
        return [geometry]
    if hasattr(geometry, "geoms"):
        return [part for item in geometry.geoms for part in line_parts(item)]
    return []


def layer(record, name):
    data = record["output"]["layers"].get(name)
    return shape(data) if data else Polygon()


def canonical_ring_once(geometry, prefer_rectangles=True):
    parts = sorted(polygon_parts(geometry), key=lambda polygon: polygon.area, reverse=True)
    if parts and parts[0].area >= geometry.area * 0.99:
        geometry = parts[0]
    if geometry.geom_type != "Polygon" or geometry.is_empty or not geometry.is_valid or geometry.interiors:
        raise UnsupportedPlan("room is not a single valid polygon without holes")
    min_x, min_y, max_x, max_y = geometry.bounds
    bounding_rectangle = box(min_x, min_y, max_x, max_y)
    # Remove small wall-tracing notches only when the clear room is almost a
    # rectangle and the resulting rectangle is fully contained in it.
    if prefer_rectangles and geometry.area >= 0.98 * bounding_rectangle.area and not geometry.equals(bounding_rectangle):
        vertices = list(geometry.exterior.coords)
        left = sorted({snap(x) for x, _ in vertices if min_x <= x <= min_x + 40})
        right = sorted({snap(x) for x, _ in vertices if max_x - 40 <= x <= max_x}, reverse=True)
        bottom = sorted({snap(y) for _, y in vertices if min_y <= y <= min_y + 40})
        top = sorted({snap(y) for _, y in vertices if max_y - 40 <= y <= max_y}, reverse=True)
        best = None
        for x1, x2, y1, y2 in product(left, right, bottom, top):
            area = (x2 - x1) * (y2 - y1)
            if x1 >= x2 or y1 >= y2 or area < 0.97 * geometry.area or (best is not None and area <= best.area):
                continue
            candidate = box(x1, y1, x2, y2)
            if geometry.covers(candidate):
                best = candidate
        if best is not None:
            geometry = best
    points = [(snap(x), snap(y)) for x, y in orient(geometry, sign=1).exterior.coords[:-1]]
    points = [point for index, point in enumerate(points) if point != points[index - 1]]
    orthogonal = []
    for a, b in zip(points, points[1:] + points[:1]):
        orthogonal.append(a)
        if a[0] != b[0] and a[1] != b[1]:
            if min(abs(a[0] - b[0]), abs(a[1] - b[1])) > 30:
                raise UnsupportedPlan("room has a diagonal boundary beyond conversion tolerance")
            # CCW ring: choose the bend on the interior side of the edge.
            corner = (a[0], b[1]) if (b[0] - a[0]) * (b[1] - a[1]) > 0 else (b[0], a[1])
            orthogonal.append(corner)
    points = orthogonal
    reduced = []
    for i, point in enumerate(points):
        before, after = points[i - 1], points[(i + 1) % len(points)]
        if (before[0] == point[0] == after[0]) or (before[1] == point[1] == after[1]):
            continue
        reduced.append(point)
    if not 4 <= len(reduced) <= 64:
        raise UnsupportedPlan(f"polygon corner count outside BuildGen limits ({len(reduced)})")
    for a, b in zip(reduced, reduced[1:] + reduced[:1]):
        if (a[0] == b[0]) == (a[1] == b[1]):
            raise UnsupportedPlan("polygon has a diagonal or zero-length edge")
    first = min(range(len(reduced)), key=reduced.__getitem__)
    reduced = reduced[first:] + reduced[:first]
    ring = [list(point) for point in reduced + reduced[:1]]
    rebuilt = Polygon(ring)
    if not rebuilt.is_valid or rebuilt.symmetric_difference(geometry).area > 0.03 * geometry.area:
        raise UnsupportedPlan("room normalization changes its clear geometry")
    return ring


def canonical_ring(geometry, prefer_rectangles=True, enhanced=True):
    """Remove small tracing artifacts using a bounded, contained simplification."""
    try:
        return canonical_ring_once(geometry, prefer_rectangles)
    except UnsupportedPlan as error:
        if not enhanced or not str(error).startswith(("polygon corner count", "room has a diagonal", "polygon has a diagonal")):
            raise
        initial_error = error

    # Use the smallest successful correction. The accepted clear polygon must
    # stay inside the original clear space and retain at least 97% of its area.
    for tolerance in (10, 20, 30, 40, 50, 60):
        simplified = geometry.simplify(tolerance, preserve_topology=True)
        candidates = (
            geometry.buffer(-tolerance, join_style=2).buffer(tolerance, join_style=2),
            simplified.buffer(-GRID, join_style=2),
            simplified.buffer(-tolerance, join_style=2),
        )
        for candidate in candidates:
            if candidate.is_empty or candidate.area < 0.97 * geometry.area:
                continue
            try:
                ring = canonical_ring_once(set_precision(candidate, GRID), False)
            except (UnsupportedPlan, GEOSException):
                continue
            rebuilt = Polygon(ring)
            if geometry.covers(rebuilt) and rebuilt.area >= 0.97 * geometry.area:
                return ring
    raise initial_error


def cross_intervals(geometry, axis, position, bounds):
    """Intervals along axis 0 (x) or 1 (y) cut by a scan line."""
    lo, hi = bounds[axis] - 1000, bounds[axis + 2] + 1000
    segment = ([(lo, position), (hi, position)] if axis == 0
               else [(position, lo), (position, hi)])
    return [(line.bounds[axis], line.bounds[axis + 2])
            for line in line_parts(geometry.intersection(LineString(segment)))]


def intersect_intervals(left, right):
    return [(max(a, c), min(b, d)) for a, b in left for c, d in right
            if max(a, c) < min(b, d)]


def wall_rectangle(axis, center, start, end, thickness):
    half = thickness // 2
    if axis == 0:
        return box(start - half, center - half, end + half, center + half)
    return box(center - half, start - half, center + half, end + half)


def reconstruct_walls(fabric, thickness):
    """Recover uniform-thickness straight wall axes from structural polygons."""
    bounds = fabric.bounds
    vertices = [point for polygon in polygon_parts(fabric)
                for ring in [polygon.exterior, *polygon.interiors] for point in ring.coords]
    half = thickness // 2
    candidates = []
    # Scan perpendicular to each possible wall direction. A section matching
    # the source wall thickness identifies a possible centerline.
    padded = fabric.buffer(GRID, join_style=2)
    for axis in (0, 1):
        positions = sorted({point[axis] for point in vertices})
        centers = set()
        for a, b in zip(positions, positions[1:]):
            if b - a < GRID:
                continue
            for lo, hi in cross_intervals(fabric, 1 - axis, (a + b) / 2, bounds):
                if abs((hi - lo) - thickness) <= 30:
                    centers.add(snap((lo + hi) / 2))
        for center in sorted(centers):
            intervals = cross_intervals(padded, axis, center, bounds)
            for offset in (-half + GRID, half - GRID):
                intervals = intersect_intervals(intervals, cross_intervals(padded, axis, center + offset, bounds))
            for lo, hi in intervals:
                start = snap(lo + half)
                end = snap(hi - half)
                if end - start < GRID:
                    continue
                footprint = wall_rectangle(axis, center, start, end, thickness)
                coverage = footprint.intersection(fabric).area / footprint.area
                if coverage >= 0.85:
                    candidates.append((axis, center, start, end, footprint, coverage))
    selected = []
    for candidate in sorted(candidates, key=lambda item: item[4].area * item[5], reverse=True):
        axis, center, start, end, rectangle, coverage = candidate
        if any(axis == other[0] and rectangle.intersection(other[4]).area > 0
               for other in selected):
            continue
        selected.append(candidate)
    if not selected or len(selected) > 120:
        raise UnsupportedPlan("wall network could not be reconstructed")

    walls = []
    for index, (axis, center, start, end, rectangle, _) in enumerate(sorted(selected, key=lambda item: item[:4]), 1):
        points = ([start, center], [end, center]) if axis == 0 else ([center, start], [center, end])
        wall = {"id": f"w{index}", "start": points[0], "end": points[1], "thickness_mm": thickness}
        walls.append((wall, rectangle, axis))
    rebuilt = unary_union([rectangle for _, rectangle, _ in walls])
    iou = rebuilt.intersection(fabric).area / rebuilt.union(fabric).area
    if iou < 0.88:
        raise UnsupportedPlan(f"wall reconstruction IoU below 0.88 ({iou:.3f})")
    return walls, rebuilt, iou


def opening_connections(wall, axis, offset, width, rooms, expected_pairs=None):
    """Identify clear rooms against opposite faces of the wall opening."""
    start = wall["start"][axis] + offset
    end = start + width
    center = wall["start"][1 - axis]
    half = wall["thickness_mm"] // 2
    faces = (center - half, center + half)
    connections = []
    candidates = []
    for side, face in zip((-1, 1), faces):
        lo, hi = sorted((face, face + side * 60))
        probe = box(start, lo, end, hi) if axis == 0 else box(lo, start, hi, end)
        hits = [(geometry.intersection(probe).area, room["id"]) for room, geometry in rooms]
        area, room_id = max(hits, default=(0, "exterior"))
        connections.append(room_id if area >= probe.area * 0.25 else "exterior")
        if expected_pairs is not None:
            # A room at the edge of an opening can occupy less than one quarter
            # of the probe. Consider it only if it has measurable evidence.
            candidates.append([(room_id, area / probe.area) for area, room_id in hits
                               if area >= probe.area * 0.10])
    if expected_pairs is not None:
        matching = [(a_score + b_score, a, b) for a, a_score in candidates[0] for b, b_score in candidates[1]
                    if a != b and tuple(sorted((a, b))) in expected_pairs]
        if matching:
            _, a, b = max(matching)
            return [a, b]
    return connections


def reconstruct_openings(source_openings, walls, rooms, expected_pairs=None, exterior_spaces=(),
                         excluded_openings=None, indoor_source_rooms=()):
    openings = []
    for kind, geometry in source_openings:
        if geometry.is_empty or geometry.area < 1000:
            continue
        min_x, min_y, max_x, max_y = geometry.bounds
        axis = 0 if max_x - min_x >= max_y - min_y else 1
        matches = [(geometry.intersection(rectangle).area, wall)
                   for wall, rectangle, direction in walls if direction == axis]
        area, wall = max(matches, key=lambda item: item[0], default=(0, None))
        if wall is None or area / geometry.area < 0.80:
            raise UnsupportedPlan(f"{kind} could not be assigned to a wall")
        bounds = geometry.bounds
        wall_length = wall["end"][axis] - wall["start"][axis]
        offset = max(0, snap(bounds[axis] - wall["start"][axis]))
        end = min(wall_length, snap(bounds[axis + 2] - wall["start"][axis]))
        width = end - offset
        if not 100 <= width <= 5000 or width < 0.8 * (bounds[axis + 2] - bounds[axis]):
            raise UnsupportedPlan(f"{kind} width is outside supported wall segment")
        connects = opening_connections(wall, axis, offset, width, rooms,
                                       expected_pairs if kind == "door" else None)
        if connects == ["exterior", "exterior"] and exterior_spaces:
            # Openings entirely in retained outdoor balcony geometry do not
            # belong to the enclosed room model. Keep them in provenance.
            nearby_indoor = any(geometry.buffer(60, join_style=2).intersection(room).area >= 0.05 * geometry.area
                                for room in indoor_source_rooms)
            if not nearby_indoor and any(geometry.distance(outdoor) <= 30 for outdoor in exterior_spaces):
                excluded_openings.append({"kind": kind, "wall_id": wall["id"],
                                          "offset_mm": offset, "width_mm": width})
                continue
        if connects[0] == connects[1] or (kind == "window" and "exterior" not in connects):
            raise UnsupportedPlan(f"{kind} has unsupported room connectivity")
        if any(other["wall_id"] == wall["id"] and
               max(other["offset_mm"], offset) < min(other["offset_mm"] + other["width_mm"], end)
               for other in openings):
            raise UnsupportedPlan("openings overlap on the same wall")
        openings.append({"id": f"o{len(openings) + 1}", "wall_id": wall["id"], "kind": kind,
                         "offset_mm": offset, "width_mm": width, "sill_mm": 0 if kind == "door" else 900,
                         "height_mm": 2100 if kind == "door" else 1200, "connects": connects})
    if len(openings) > 120:
        raise UnsupportedPlan("opening count exceeds BuildGen limit")
    return openings


def align_opening_faces(rooms, walls, openings, wall_union, enhanced=True):
    """Fill small traced clear-space gaps so opening faces touch their rooms."""
    wall_by_id = {wall["id"]: (wall, axis) for wall, _, axis in walls}
    polygons = {room["id"]: geometry for room, geometry in rooms}
    original_areas = {room_id: geometry.area for room_id, geometry in polygons.items()}
    for opening in openings:
        wall, axis = wall_by_id[opening["wall_id"]]
        start = wall["start"][axis] + opening["offset_mm"]
        end = start + opening["width_mm"]
        center = wall["start"][1 - axis]
        half = wall["thickness_mm"] // 2
        for side, room_id in zip((-1, 1), opening["connects"]):
            if room_id == "exterior":
                continue
            face = center + side * half
            face_points = [(start, face), (end, face)] if axis == 0 else [(face, start), (face, end)]
            opening_face = LineString(face_points)
            room = polygons[room_id]
            if room.boundary.intersection(opening_face).length > 0:
                continue
            candidates = []
            for a, b in zip(room.exterior.coords, list(room.exterior.coords)[1:]):
                if a[1 - axis] != b[1 - axis]:
                    continue
                gap = side * (a[1 - axis] - face)
                lo = max(min(a[axis], b[axis]), wall["start"][axis])
                hi = min(max(a[axis], b[axis]), wall["end"][axis])
                overlap = min(hi, end) - max(lo, start)
                if 0 < gap <= 60 and overlap > 0:
                    candidates.append((overlap, -gap, lo, hi, a[1 - axis]))
            if not candidates:
                raise UnsupportedPlan("opening face cannot be aligned to its connected room")
            _, _, lo, hi, edge = max(candidates)
            low, high = sorted((face, edge))
            bridge = box(lo, low, hi, high) if axis == 0 else box(low, lo, high, hi)
            occupied = unary_union([wall_union, *(other for key, other in polygons.items() if key != room_id)])
            available = bridge.difference(occupied)
            usable = [part for part in polygon_parts(available)
                      if part.boundary.intersection(room.boundary).length > 0]
            aligned = room.union(unary_union(usable))
            if aligned.boundary.intersection(opening_face).length <= 0:
                raise UnsupportedPlan("aligning opening face would cause a geometry overlap")
            if aligned.area > original_areas[room_id] * 1.03:
                raise UnsupportedPlan("opening alignment exceeds room conversion tolerance")
            polygons[room_id] = aligned
    result = []
    for room, _ in rooms:
        polygon = polygons[room["id"]]
        ring = canonical_ring(polygon, prefer_rectangles=False, enhanced=enhanced)
        result.append(({**room, "ring": ring}, Polygon(ring)))
    final_polygons = {room["id"]: polygon for room, polygon in result}
    for opening in openings:
        wall, axis = wall_by_id[opening["wall_id"]]
        start = wall["start"][axis] + opening["offset_mm"]
        end = start + opening["width_mm"]
        for side, room_id in zip((-1, 1), opening["connects"]):
            if room_id == "exterior":
                continue
            face = wall["start"][1 - axis] + side * wall["thickness_mm"] // 2
            points = [(start, face), (end, face)] if axis == 0 else [(face, start), (face, end)]
            if final_polygons[room_id].boundary.intersection(LineString(points)).length <= 0:
                raise UnsupportedPlan("opening lost room-face contact during normalization")
    return result


def room_requirements(room, polygon):
    min_x, min_y, max_x, max_y = polygon.bounds
    width = int(max_x - min_x)
    depth = int(max_y - min_y)
    area = int(round(polygon.area))
    if area < 10000 or area > 10000000000:
        raise UnsupportedPlan("room area outside BuildGen limits")
    # Width/depth are unambiguous only for rectangular clear interiors.
    if polygon.area != width * depth:
        width = depth = None
    elif min(width, depth) < 100:
        raise UnsupportedPlan("room dimension outside BuildGen limits")
    return {"id": room["requirement_room_id"], "type": room["type"],
            "min_width_mm": width, "max_width_mm": width, "min_depth_mm": depth, "max_depth_mm": depth,
            "min_area_mm2": area, "max_area_mm2": area}


def convert_variant(record, enhanced=False, exterior_balconies=False):
    scale = record["source"]["metric_scale"]["estimated_mm_per_source_unit"]
    if scale is None or not math.isfinite(scale) or scale <= 0:
        raise UnsupportedPlan("metric scale unavailable")
    thickness = snap(record["source"]["wall_depth_source_units"] * scale, 20)
    if not 100 <= thickness <= 600:
        raise UnsupportedPlan("wall thickness outside BuildGen limits")
    raw_layers = {name: layer(record, name) for name in ("wall", "door", "window", "front_door", "inner")}
    nodes = [node for node in record["output"]["graph"]["nodes"] if node["type"] != "front_door"]
    if not 1 <= len(nodes) <= 30:
        raise UnsupportedPlan("room count outside BuildGen limits")
    raw_rooms = [shape(node["geometry"]) for node in nodes]
    geometries = [g for g in [*raw_layers.values(), *raw_rooms] if not g.is_empty]
    origin_x = min(g.bounds[0] for g in geometries) - 40 / scale
    origin_y = min(g.bounds[1] for g in geometries) - 40 / scale

    def transform(geometry):
        metric = affine_transform(geometry, [scale, 0, 0, scale, -origin_x * scale, -origin_y * scale])
        if not metric.is_valid:
            repaired = unary_union(polygon_parts(make_valid(metric)))
            if abs(repaired.area - metric.area) > 0.01 * max(metric.area, 1):
                raise UnsupportedPlan("invalid source polygon")
            metric = repaired
        return set_precision(metric, GRID)

    layers = {name: transform(geometry) for name, geometry in raw_layers.items()}
    fabric = unary_union([layers[name] for name in ("wall", "door", "window", "front_door")])
    if fabric.is_empty:
        raise UnsupportedPlan("no structural geometry")
    walls, wall_union, iou = reconstruct_walls(fabric, thickness)
    rooms = []
    source_ids = {}
    raw_by_room = {}
    source_clear_rooms = {}
    outdoor_polygons = []
    outdoor_metadata = []
    for index, (node, raw) in enumerate(zip(nodes, raw_rooms), 1):
        room_type = ROOM_TYPES.get(node["type"])
        if room_type is None:
            raise UnsupportedPlan(f"unmapped room type {node['type']}")
        original = transform(raw)
        if exterior_balconies and node["type"] == "balcony" and original.area > 0 and original.intersection(layers["inner"]).area <= 0.05 * original.area:
            # ResPlan's inner layer excludes these open-air spaces. Preserve
            # them explicitly outside the enclosed room vocabulary.
            outdoor_polygons.append(original)
            outdoor_metadata.append({"source_room_id": node["id"], "type": "balcony",
                                     "geometry_mm": mapping(original)})
            continue
        clear = original.difference(wall_union)
        source_clear = original.difference(fabric)
        if source_clear.is_empty or clear.symmetric_difference(source_clear).area > 0.05 * source_clear.area:
            raise UnsupportedPlan("wall conversion materially changes a room")
        ring = canonical_ring(clear, enhanced=enhanced)
        room = {"id": f"r{index}", "requirement_room_id": f"need{index}", "type": room_type,
                "label": node["type"].replace("_", " ").title(), "ring": ring}
        source_ids[node["id"]] = room["id"]
        raw_by_room[room["id"]] = original
        source_clear_rooms[room["id"]] = source_clear
        rebuilt_room = Polygon(ring)
        if rebuilt_room.intersection(wall_union).area > 0:
            raise UnsupportedPlan("normalized room overlaps reconstructed wall")
        rooms.append((room, rebuilt_room))
    if not rooms:
        raise UnsupportedPlan("no enclosed rooms remain")
    outdoor_ids = {space["source_room_id"] for space in outdoor_metadata}
    outdoor_edges = [edge for edge in record["output"]["graph"]["edges"]
                     if edge["from"] in outdoor_ids or edge["to"] in outdoor_ids]
    if any(a.intersection(b).area > 0 for (_, a), (_, b) in combinations(rooms, 2)):
        raise UnsupportedPlan("converted rooms overlap")

    # The entrance may also be included in the door layer. Union avoids
    # double-counting the same physical opening.
    source_openings = [("door", part) for part in polygon_parts(layers["door"].union(layers["front_door"]))]
    source_openings += [("window", part) for part in polygon_parts(layers["window"])]
    expected_door_pairs = set()
    for edge in record["output"]["graph"]["edges"]:
        a, b = source_ids.get(edge["from"]), source_ids.get(edge["to"])
        if a and b and edge["type"] == "via_door":
            expected_door_pairs.add(tuple(sorted((a, b))))
    excluded_openings = []
    openings = reconstruct_openings(source_openings, walls, rooms,
                                    expected_door_pairs if enhanced else None, outdoor_polygons, excluded_openings,
                                    tuple(raw_by_room.values()))
    rooms = align_opening_faces(rooms, walls, openings, wall_union, enhanced=enhanced)
    if any(polygon.intersection(wall_union).area > 0 for _, polygon in rooms) or any(
            a.intersection(b).area > 0 for (_, a), (_, b) in combinations(rooms, 2)):
        raise UnsupportedPlan("opening alignment created overlapping geometry")
    max_room_delta = max(polygon.symmetric_difference(source_clear_rooms[room["id"]]).area /
                         source_clear_rooms[room["id"]].area for room, polygon in rooms)
    if enhanced and max_room_delta > 0.10:
        raise UnsupportedPlan("combined room normalization exceeds source geometry tolerance")
    requirements_by_room = {room["id"]: room["requirement_room_id"] for room, _ in rooms}
    room_polygons = {room["id"]: polygon for room, polygon in rooms}
    door_pairs = {tuple(sorted(opening["connects"])) for opening in openings
                  if opening["kind"] == "door" and "exterior" not in opening["connects"]}
    adjacencies = []
    unmatched_edges = []
    verified_source_door_pairs = set()
    unsupported_source_doors = []
    for edge in record["output"]["graph"]["edges"]:
        a, b = source_ids.get(edge["from"]), source_ids.get(edge["to"])
        if a is None or b is None or edge["type"] not in ("via_door", "adjacency"):
            continue
        pair = tuple(sorted((a, b)))
        if edge["type"] == "via_door":
            verified = pair in door_pairs
            relation = "door"
            if verified:
                verified_source_door_pairs.add(pair)
            elif enhanced:
                # Graph annotations are not infallible. A missing graph edge
                # is a fatal error only when the source's opening geometry
                # independently contacts both of its rooms.
                supported = any(kind == "door" and opening.area > 0 and
                                all(opening.buffer(60, join_style=2).intersection(raw_by_room[room_id]).area >= 0.05 * opening.area
                                    for room_id in pair) for kind, opening in source_openings)
                if not supported:
                    unsupported_source_doors.append(edge)
                    continue
        else:
            # Physical opposite faces of the same wall, with longitudinal overlap.
            verified = False
            for wall, rectangle, axis in walls:
                center = wall["start"][1 - axis]
                half = thickness // 2
                lo = wall["start"][axis]
                hi = wall["end"][axis]
                sides = []
                for face in (center - half, center + half):
                    points = [(lo, face), (hi, face)] if axis == 0 else [(face, lo), (face, hi)]
                    sides.append(LineString(points))
                for first, second in (sides, sides[::-1]):
                    left = room_polygons[a].boundary.intersection(first)
                    right = room_polygons[b].boundary.intersection(second)
                    if any(min(l.bounds[axis + 2], r.bounds[axis + 2]) > max(l.bounds[axis], r.bounds[axis])
                           for l in line_parts(left) for r in line_parts(right)):
                        verified = True
                        break
                if verified:
                    break
            relation = "wall"
        if not verified:
            unmatched_edges.append(edge)
            continue
        adjacencies.append({"room_a": requirements_by_room[a], "room_b": requirements_by_room[b],
                            "relation": relation, "strength": "hard"})
    if any(edge["type"] == "via_door" for edge in unmatched_edges):
        raise UnsupportedPlan("source door relationship was not preserved")
    if enhanced:
        for a, b in sorted(door_pairs - verified_source_door_pairs):
            adjacencies.append({"room_a": requirements_by_room[a], "room_b": requirements_by_room[b],
                                "relation": "door", "strength": "hard"})

    extent = unary_union([wall_union, *(polygon for _, polygon in rooms), *outdoor_polygons]).bounds
    plot_width = math.ceil(extent[2] / GRID) * GRID
    plot_depth = math.ceil(extent[3] / GRID) * GRID
    if min(extent[:2]) < 0 or max(plot_width, plot_depth) > 100000:
        raise UnsupportedPlan("building exceeds BuildGen coordinate bounds")
    plot = {"ring": [[0, 0], [plot_width, 0], [plot_width, plot_depth], [0, plot_depth], [0, 0]]}
    counts = Counter(room["type"] for room, _ in rooms)
    brief = "Design a single-storey layout with " + ", ".join(f"{count} {name}" for name, count in sorted(counts.items())) + "."
    requirements = {"schema_version": "1.0", "brief": brief, "plot": plot,
                    "rooms": [room_requirements(room, polygon) for room, polygon in rooms],
                    "adjacencies": adjacencies, "preferences": {"orientation_note": ""},
                    "storeys": 1, "jurisdiction": None, "plot_category": None}
    plan_id = record["plan_id"]
    geometry = {"schema_version": "1.0", "requirements_version_id": str(uuid5(NAMESPACE_URL, f"buildgen:resplan:{plan_id}")),
                "units": "mm", "grid_mm": GRID, "coordinate_system": {"origin": "plot_south_west", "x": "east", "y": "north"},
                "storey": {"index": 0, "elevation_mm": 0, "height_mm": 3000, "slab_thickness_mm": 150},
                "plot": plot, "rooms": [room for room, _ in rooms], "walls": [wall for wall, _, _ in walls],
                "openings": openings, "constraints": {"required_adjacencies": adjacencies, "locked_element_ids": []},
                "source": {"kind": "retrieval", "reference": f"ResPlan:{plan_id}", "dataset_release": "local ResPlan.pkl",
                           "model_id": None, "model_version": None, "seed": None, "calibration": None}}
    return {"plan_id": plan_id, "split": record["split"], "input": requirements, "output": geometry,
            "metadata": {"metric_scale": record["source"]["metric_scale"], "plot_is_synthetic": True,
                         "wall_reconstruction_iou": round(iou, 6), "unmatched_wall_adjacencies": unmatched_edges,
                         "source_room_count": len(nodes), "outdoor_spaces": outdoor_metadata,
                         "outdoor_connections": outdoor_edges, "outdoor_only_openings": excluded_openings,
                         "unverified_source_door_edges": unsupported_source_doors,
                         "source_room_ids": source_ids, "max_room_geometry_delta": round(max_room_delta, 6),
                         "conversion_method": "enhanced" if enhanced else "standard",
                         "assumed_vertical_dimensions": True}}


def convert_record(record, prior_rejection=None):
    """Preserve standard conversions and retry supported source artifacts."""
    if prior_rejection is None:
        try:
            return convert_variant(record)
        except (UnsupportedPlan, GEOSException) as error:
            initial_error = error
    else:
        initial_error = UnsupportedPlan(prior_rejection)
    if isinstance(initial_error, UnsupportedPlan) and not str(initial_error).startswith((
            "polygon corner count", "room has a diagonal", "polygon has a diagonal",
            "room normalization", "window has unsupported room connectivity", "door has unsupported room connectivity",
            "source door relationship", "opening lost room-face contact")):
        raise initial_error
    # All enhanced routes use the same schema and geometric acceptance checks.
    # First preserve the full room inventory. Only outdoor-balcony window
    # conflicts permit the explicit enclosed-space fallback.
    try:
        return convert_variant(record, enhanced=True)
    except (UnsupportedPlan, GEOSException) as error:
        if str(error) in ("window has unsupported room connectivity", "source door relationship was not preserved") and any(
                node["type"] == "balcony" for node in record["output"]["graph"]["nodes"]):
            return convert_variant(record, enhanced=True, exterior_balconies=True)
        raise error from initial_error


def schema_validators():
    with CONTRACT.open(encoding="utf-8") as file:
        schemas = json.load(file)
    return [Draft202012Validator({"$defs": schemas["$defs"], "$ref": f"#/$defs/{name}"},
                                format_checker=FormatChecker())
            for name in ("RequirementsPayload", "GeometryInput")]


def load_previous_results(previous_path):
    """Load a previous run's accepted pairs and rejection reasons by source ID."""
    accepted = {}
    rejected = {}
    for path, destination in ((previous_path, accepted),
                              (previous_path.with_suffix(".rejected.jsonl"), rejected)):
        with path.open(encoding="utf-8") as file:
            for line in file:
                row = json.loads(line)
                key = (row["split"], row["plan_id"])
                if key in accepted or key in rejected:
                    raise ValueError(f"Duplicate source ID in previous results: {key}")
                destination[key] = row
    return accepted, rejected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--format", choices=("polygon", "buildgen"),
                        help="Polygon exports every source record; BuildGen exports editor-compatible geometry")
    parser.add_argument("--input", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--split", choices=("train", "val", "test", "augmented"),
                        help="Filter a combined extraction to the selected split")
    parser.add_argument("--limit", type=int, help="Maximum number of accepted pairs")
    parser.add_argument("--retry-from", type=Path,
                        help="Reuse accepted pairs and retry rejected plans from a previous run on the same extracted data")
    args = parser.parse_args()
    if args.limit is not None and args.limit <= 0:
        parser.error("--limit must be positive")
    mode = args.format or ("buildgen" if args.retry_from else "polygon")
    if mode == "polygon":
        if args.retry_from:
            parser.error("--retry-from is only used for BuildGen conversions")
        from polygon_training_data import generate_polygon_pairs
        source = args.input or RESEARCH_DATA_ROOT / "extracted" / "all.jsonl"
        destination = args.output or RESEARCH_DATA_ROOT / "training" / "polygon" / f"{args.split or 'all'}.jsonl"
        generate_polygon_pairs(source, destination, args.limit, args.split)
        return
    selected_split = args.split or ("train" if args.input is None else None)
    args.input = args.input or RESEARCH_DATA_ROOT / "extracted" / "all.jsonl"
    args.output = args.output or RESEARCH_DATA_ROOT / "training" / "buildgen" / f"{selected_split or 'all'}.jsonl"
    if args.input.resolve() == args.output.resolve():
        parser.error("--input and --output must be different files")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    rejected_path = args.output.with_suffix(".rejected.jsonl")
    if args.input.resolve() == rejected_path.resolve():
        parser.error("the rejection log cannot overwrite the input file")
    validators = schema_validators()
    previous_accepted, previous_rejected = load_previous_results(args.retry_from) if args.retry_from else ({}, {})
    counts = Counter()
    errors = Counter()
    methods = Counter()
    processed = 0
    with TemporaryDirectory(dir=args.output.parent) as directory:
        temporary_output = Path(directory) / "accepted.jsonl"
        temporary_rejected = Path(directory) / "rejected.jsonl"
        with args.input.open(encoding="utf-8") as source, temporary_output.open("w", encoding="utf-8") as output, temporary_rejected.open("w", encoding="utf-8") as rejected:
            for line in source:
                record = json.loads(line)
                if selected_split is not None and record["split"] != selected_split:
                    continue
                processed += 1
                record_key = (record["split"], record["plan_id"])
                try:
                    previous = previous_accepted.get(record_key)
                    if previous is not None and previous["metadata"]["metric_scale"] == record["source"]["metric_scale"]:
                        pair = previous
                        pair["metadata"].setdefault("source_room_count", len(record["input"]["rooms"]))
                        pair["metadata"].setdefault("conversion_method", "standard")
                        method = "reused"
                    else:
                        prior = previous_rejected.get(record_key)
                        pair = convert_record(record, prior["reason"] if prior is not None else None)
                        method = pair["metadata"]["conversion_method"]
                    for key, validator in zip(("input", "output"), validators):
                        error = next(validator.iter_errors(pair[key]), None)
                        if error is not None:
                            raise UnsupportedPlan(f"{key} schema validation failed ({error.json_path}: {error.message})")
                except (UnsupportedPlan, GEOSException) as error:
                    reason = str(error)
                    errors[reason.split(" (")[0]] += 1
                    rejected.write(json.dumps({"plan_id": record["plan_id"], "split": record["split"], "reason": reason}) + "\n")
                else:
                    output.write(json.dumps(pair, allow_nan=False, separators=(",", ":")) + "\n")
                    counts[pair["split"]] += 1
                    methods[method] += 1
                if processed % 500 == 0:
                    print(f"Processed {processed}: accepted {counts.total()}, rejected {errors.total()}", flush=True)
                if args.limit is not None and counts.total() >= args.limit:
                    break
        temporary_output.replace(args.output)
        temporary_rejected.replace(rejected_path)
    print(f"Accepted {counts.total()} pairs: {dict(counts)}")
    print(f"Conversion methods: {dict(methods)}")
    print(f"Rejected {errors.total()} plans: {dict(errors)}")
    print(f"Training pairs: {args.output}")
    print(f"Rejection log: {rejected_path}")


if __name__ == "__main__":
    main()
