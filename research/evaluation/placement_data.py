"""Shared grid encoding and reference targets for room placement training and inference."""

import json
import math
from itertools import product

from shapely import make_valid, set_precision
from shapely.affinity import affine_transform
from shapely.geometry import Point, box, shape

from retest_polygons import polygon_parts


GRID_MAX = 255
GRID_REFLECTIONS = ((False, False), (True, False), (False, True), (True, True))
SYSTEM_MESSAGE = (
    "Place rooms and entrances within the supplied building envelope. The envelope uses integer grid coordinates "
    "from 0 to 255 on each axis. Use the requested sizes and connections to choose interior points. "
    "Return only a compact JSON array of [x,y] integer pairs in the given room order followed by entrance order."
)


def compact_json(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def envelope_frame(request):
    envelope = shape(request["building_envelope"])
    min_x, min_y, max_x, max_y = envelope.bounds
    width, height = max_x - min_x, max_y - min_y
    if not all(math.isfinite(value) for value in (min_x, min_y, width, height)) or min(width, height) <= 0:
        raise ValueError("The requested envelope needs finite, positive dimensions")
    return envelope, (min_x, min_y, width, height)


def to_grid(geometry, frame):
    min_x, min_y, width, height = frame
    scale_x, scale_y = GRID_MAX / width, GRID_MAX / height
    return affine_transform(geometry, (scale_x, 0, 0, scale_y, -min_x * scale_x, -min_y * scale_y))


def to_plan_local(centers, frame):
    min_x, min_y, width, height = frame
    return [(min_x + x * width / GRID_MAX, min_y + y * height / GRID_MAX) for x, y in centers]


def reflect_grid_point(point, reflection):
    return [GRID_MAX - coordinate if flip else coordinate for coordinate, flip in zip(point, reflection, strict=True)]


def placement_messages(request, *, reflection=GRID_REFLECTIONS[0]):
    envelope, frame = envelope_frame(request)
    _, _, width, height = frame
    normalized = to_grid(make_valid(envelope), frame).simplify(2, preserve_topology=True)
    normalized = set_precision(normalized, 1)
    parts = polygon_parts(normalized)
    if not parts:
        raise ValueError("The envelope collapsed on the placement grid")
    def coordinates(ring):
        return [reflect_grid_point((int(x), int(y)), reflection) for x, y in ring.coords]

    rings = [coordinates(part.exterior) for part in parts]
    holes = [coordinates(ring) for part in parts for ring in part.interiors]
    spec = {"envelope": rings, "holes": holes, "connections": request["connections"]}
    metric = request["units"] == "mm"
    width_key = "bounding_width_mm" if metric else "bounding_width_source_units"
    depth_key = "bounding_depth_mm" if metric else "bounding_depth_source_units"
    area_key = "area_mm2" if metric else "area_source_units_squared"
    for group in ("rooms", "entrances"):
        spec[group] = [{"id": room["id"], "type": room["type"],
                        "width": round(GRID_MAX * room["measurements"][width_key] / width),
                        "depth": round(GRID_MAX * room["measurements"][depth_key] / height),
                        "area": round(GRID_MAX ** 2 * room["measurements"][area_key] / (width * height))}
                       for room in request[group]]
    count = len(spec["rooms"]) + len(spec["entrances"])
    return [{"role": "system", "content": f"{SYSTEM_MESSAGE} Return exactly {count} pairs."},
            {"role": "user", "content": compact_json(spec)}]


def reference_spaces(request, reference):
    if reference["coordinate_system"] != "plan_local" or reference["units"] != request["units"]:
        raise ValueError("Reference geometry must use the request's plan-local coordinate units")
    for group in ("rooms", "entrances"):
        reference_by_id = {space["id"]: space for space in reference[group]}
        if len(reference_by_id) != len(reference[group]) or set(reference_by_id) != {space["id"] for space in request[group]}:
            raise ValueError(f"Reference IDs differ from the requested {group}")
        for requested in request[group]:
            space = reference_by_id[requested["id"]]
            if space["type"] != requested["type"]:
                raise ValueError(f"Reference type differs for {requested['id']}")
            geometry = shape(space["geometry"])
            if geometry.is_empty or geometry.area <= 0 or not geometry.is_valid or not polygon_parts(geometry):
                raise ValueError(f"Reference polygon is invalid for {requested['id']}")
            yield group, requested["id"], geometry


def placement_targets(request, reference):
    _, frame = envelope_frame(request)
    targets = []
    for _, space_id, geometry in reference_spaces(request, reference):
        grid = to_grid(geometry, frame).intersection(box(0, 0, GRID_MAX, GRID_MAX))
        largest = max(polygon_parts(grid), key=lambda part: part.area, default=None)
        if largest is None:
            raise ValueError(f"Reference has no placement-grid area for {space_id}")
        center = largest.centroid
        if not largest.contains(center):
            center = largest.representative_point()
        x0, y0 = round(center.x), round(center.y)
        nearby = sorted(product(range(max(0, x0 - 3), min(GRID_MAX, x0 + 3) + 1),
                                range(max(0, y0 - 3), min(GRID_MAX, y0 + 3) + 1)),
                        key=lambda pair: math.hypot(pair[0] - center.x, pair[1] - center.y))
        for pair in nearby:
            if largest.covers(Point(pair)) and geometry.covers(Point(to_plan_local([pair], frame)[0])):
                targets.append(pair)
                break
        else:
            raise ValueError(f"Reference has no interior grid point near the center of {space_id}")
    return targets


def placement_pattern(count):
    coordinate = r"(0|[1-9][0-9]?|1[0-9]{2}|2[0-4][0-9]|25[0-5])"
    pair = rf"\[ ?{coordinate} ?, ?{coordinate} ?\]"
    return r"\[ ?" + r" ?, ?".join([pair] * count) + r" ?\]"
