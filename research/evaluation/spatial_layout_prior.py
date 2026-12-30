"""Fit and apply a geometric layout prior using only packaged training families."""

import argparse
import json
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from scipy.ndimage import gaussian_filter
from scipy.optimize import linear_sum_assignment
from shapely import contains_xy, intersects_xy, make_valid
from shapely.affinity import affine_transform
from shapely.geometry import Point, box
from shapely.ops import nearest_points, unary_union

from placement_data import GRID_MAX, envelope_frame, placement_targets, reference_spaces, to_grid
from retest_polygons import assemble_layout, polygon_parts


RESOLUTION = 32
STEP = GRID_MAX / RESOLUTION
X, Y = np.meshgrid((np.arange(RESOLUTION) + 0.5) * STEP, (np.arange(RESOLUTION) + 0.5) * STEP)
COARSE_X, COARSE_Y = np.meshgrid((np.arange(RESOLUTION // 2) + 0.5) * 2 * STEP,
                                 (np.arange(RESOLUTION // 2) + 0.5) * 2 * STEP)
ROOM_TYPES = ("balcony", "bathroom", "bedroom", "front_door", "kitchen", "living", "stair", "storage")


def measurements(request, space, frame):
    _, _, width, height = frame
    if request["units"] == "mm":
        keys = ("bounding_width_mm", "bounding_depth_mm", "area_mm2")
    else:
        keys = ("bounding_width_source_units", "bounding_depth_source_units", "area_source_units_squared")
    return [space["measurements"][key] / scale for key, scale in zip(keys, (width, height, width * height), strict=True)]


def describe(request):
    envelope, frame = envelope_frame(request)
    grid = unary_union(polygon_parts(to_grid(make_valid(envelope), frame)))
    spaces = request["rooms"] + request["entrances"]
    types = [space["type"] for space in spaces]
    connected = Counter()
    for connection in request["connections"]:
        connected.update((connection["from"], connection["to"]))
    ordinal = Counter()
    features = []
    for space in spaces:
        width, depth, area = measurements(request, space, frame)
        room_type = space["type"]
        index = ordinal[room_type]
        ordinal[room_type] += 1
        features.append([1.8 * width, 1.8 * depth, 2 * area**0.5, connected[space["id"]] * 0.09,
                         index * 0.18, len(spaces) * 0.06, np.log(frame[2] / frame[3]) * 0.28])
    coarse = contains_xy(grid, X[1::2, 1::2], Y[1::2, 1::2]).ravel()
    return envelope, frame, grid, spaces, types, np.array(features, dtype=np.float32), coarse


def layout_context(request, spaces, frame):
    types = {space["id"]: space["type"] for space in spaces}
    counts = Counter(types.values())
    areas = Counter()
    links = {space["id"]: Counter() for space in spaces}
    for space in spaces:
        areas[space["type"]] += measurements(request, space, frame)[2]
    for edge in request["connections"]:
        first, second = edge["from"], edge["to"]
        if first in links and second in links:
            factor = 1.0 if edge["type"] == "direct" else 0.4
            links[first][types[second]] += factor
            links[second][types[first]] += factor
    program = [counts[kind] * 0.12 for kind in ROOM_TYPES] + [areas[kind] * 0.9 for kind in ROOM_TYPES]
    return np.array([program + [links[space["id"]][kind] * 0.20 for kind in ROOM_TYPES] for space in spaces], dtype=np.float32)


def training_records(bundles, sft_train):
    selected = {}
    test_checksum = None
    for path in bundles:
        with ZipFile(path) as archive:
            manifest = json.loads(archive.read("manifest.json"))
            rows = list(map(json.loads, archive.read("train.jsonl").splitlines()))
        picked = {row["plan_id"]: row["family_id"] for row in rows if not row.get("replayed_family")}
        if (len(rows) != manifest["train_count"] or len(picked) != manifest.get("new_train_families", manifest["train_count"])
                or picked.keys() & selected.keys()):
            raise ValueError("The packaged training plans must have distinct identities")
        if test_checksum and manifest["test_sha256"] != test_checksum:
            raise ValueError("The geometry training bundles must share the same holdout")
        test_checksum = manifest["test_sha256"]
        selected.update(picked)
    if len(set(selected.values())) != len(selected):
        raise ValueError("The packaged training plans must represent distinct families")

    found = set()
    with sft_train.open(encoding="utf-8") as source:
        for line in source:
            row = json.loads(line)
            plan_id = row["plan_id"]
            if plan_id not in selected:
                continue
            if plan_id in found or row["family_id"] != selected[plan_id] or row["split"] != "train" or row["family_split"] != "train":
                raise ValueError(f"Training identity changed for plan {plan_id}")
            found.add(plan_id)
            yield json.loads(row["prompt"][-1]["content"]), json.loads(row["completion"][0]["content"]), test_checksum
    if len(found) != len(selected):
        raise ValueError(f"Found {len(found)} of {len(selected)} packaged training plans")


def fit(bundle, sft_train, output, additional_bundles=()):
    all_types, all_features, all_envelopes, all_points, all_masks, all_contexts = [], [], [], [], [], []
    offsets = [0]
    centered_envelopes = []
    count = 0
    for request, reference, test_checksum in training_records((bundle, *additional_bundles), sft_train):
        _, frame, grid, spaces, types, features, coarse = describe(request)
        centered_envelopes.append(contains_xy(grid, COARSE_X, COARSE_Y))
        all_types.extend(types)
        all_features.extend(features)
        all_envelopes.extend([coarse] * len(spaces))
        all_points.extend(placement_targets(request, reference))
        all_contexts.extend(layout_context(request, spaces, frame))
        for _, _, geometry in reference_spaces(request, reference):
            all_masks.append(contains_xy(to_grid(geometry, frame), X, Y))
        offsets.append(len(all_types))
        count += 1
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("xb") as stream:
        np.savez_compressed(stream, types=np.array(all_types), features=np.array(all_features), envelopes=np.array(all_envelopes),
                            points=np.array(all_points, dtype=np.uint8), masks=np.array(all_masks), train_count=count,
                            test_sha256=test_checksum, contexts=np.array(all_contexts), offsets=np.array(offsets),
                            centered_envelopes=np.array(centered_envelopes))
    print(f"Fitted geometry prior on {count} training plans and {len(all_points)} spaces: {output}")


class LayoutPrior:
    def __init__(self, filename):
        with np.load(filename, allow_pickle=False) as data:
            self.train_count = int(data["train_count"])
            self.test_sha256 = str(data["test_sha256"])
            self.types = data["types"]
            self.features = data["features"]
            self.envelopes = data["envelopes"]
            self.points = data["points"].astype(float)
            self.masks = data["masks"]
            self.contexts = data["contexts"] if "contexts" in data.files else None
            self.offsets = data["offsets"] if "offsets" in data.files else None
            self.centered_envelopes = data["centered_envelopes"] if "centered_envelopes" in data.files else None

    def neighbors(self, room_type, features, envelope, count, context):
        pool = np.flatnonzero(self.types == room_type)
        if not len(pool):
            pool = np.arange(len(self.types))
        feature_distance = ((self.features[pool] - features) ** 2).sum(axis=1)
        shape_distance = (self.envelopes[pool] != envelope).mean(axis=1)
        distance = feature_distance + 1.4 * shape_distance
        if self.contexts is not None:
            distance += 0.7 * ((self.contexts[pool] - context) ** 2).sum(axis=1)
        shortlist = np.argsort(distance, kind="stable")[:count]
        weights = np.exp(-(distance[shortlist] - distance[shortlist[0]]) / max(0.025, np.median(distance[shortlist])))
        return pool[shortlist], weights / weights.sum()

    def predict(self, request):
        envelope, frame, grid, spaces, types, features, coarse = describe(request)
        probabilities, neighbors = [], []
        contexts = layout_context(request, spaces, frame)
        for room_type, values, context in zip(types, features, contexts, strict=True):
            indices, weights = self.neighbors(room_type, values, coarse, 24, context)
            probabilities.append(gaussian_filter(np.einsum("i,ijk->jk", weights, self.masks[indices]), 0.8))
            neighbors.append((self.points[indices], weights))
        return envelope, frame, grid, spaces, np.stack(probabilities), neighbors


def entrance_region(grid, guesses, weights, hint, size, used):
    width, depth, _ = size
    width, depth = max(width * GRID_MAX, 0.5), max(depth * GRID_MAX, 0.5)
    boundary = unary_union([polygon.exterior for polygon in polygon_parts(grid)])
    points = []
    for candidate in ([hint, *guesses] if hint is not None else guesses):
        location = Point(candidate)
        if not grid.covers(location):
            location = nearest_points(grid, location)[0]
        edge = nearest_points(boundary, location)[0]
        radius = max(width, depth) / 2
        if location.distance(edge) <= radius:
            points.append((location.x, location.y))
        for dx, dy in ((0, -depth / 3), (0, depth / 3), (-width / 3, 0), (width / 3, 0)):
            neighbor = Point(edge.x + dx, edge.y + dy)
            if grid.covers(neighbor):
                points.append((neighbor.x, neighbor.y))
    if not points:
        edge = nearest_points(boundary, Point(hint if hint is not None else guesses[0]))[0]
        points.append((edge.x, edge.y))
    points = np.array(points)
    d2 = ((points[:, None] - guesses) ** 2).sum(axis=2)
    scores = np.exp(-d2 / (2 * 19**2)) @ weights
    if hint is not None:
        scores += 0.16 * np.exp(-((points - hint) ** 2).sum(axis=1) / (2 * 43**2))
    for index in np.argsort(-scores, kind="stable"):
        x, y = points[index]
        candidate = grid.intersection(box(x - width / 2, y - depth / 2, x + width / 2, y + depth / 2)).difference(used)
        region = max(polygon_parts(candidate), key=lambda part: part.area, default=None)
        if region is not None and region.area > 0:
            point = Point(x, y) if region.contains(Point(x, y)) else region.representative_point()
            return region, (point.x, point.y)
    raise ValueError("Could not place entrance inside the envelope")


def room_quotas(areas, cells):
    desired = np.array(areas) / (STEP**2)
    # Retain some space for circulation or walls if the requested areas leave room.
    budget = min(cells, max(len(areas), round(desired.sum())))
    if budget < len(areas):
        raise ValueError("The envelope is too small for this room grid")
    proportion = desired / desired.sum() * (budget - len(areas))
    quotas = np.floor(proportion).astype(int) + 1
    additions = np.argsort(-(proportion % 1), kind="stable")[:budget - quotas.sum()]
    quotas[additions] += 1
    return quotas


def render(request, prediction, hints=None, hint_weight=0.0, entrance_ranker=None, center_weight=0.0, center_hint_weights=None,
           entrance_prediction=None):
    envelope, frame, grid, spaces, probabilities, neighbors = prediction
    room_count = len(request["rooms"])
    sizes = [measurements(request, space, frame) for space in spaces]
    hints = np.asarray(hints, dtype=float) if hints is not None else None
    door_prediction = prediction if entrance_prediction is None else entrance_prediction
    entrances, entrance_centers = [], []
    used = unary_union([])
    for index in range(room_count, len(spaces)):
        guesses, weights = door_prediction[-1][index]
        hint = hints[index] if hints is not None and hint_weight else None
        ranked = entrance_ranker(request, door_prediction, index, sizes[index], hint, used) if entrance_ranker else None
        region, point = ranked if ranked is not None else entrance_region(grid, guesses, weights, hint, sizes[index], used)
        entrances.append(region)
        entrance_centers.append(point)
        used = used.union(region)
    available = grid.difference(used)
    inside = intersects_xy(available, X, Y)
    cell_indices = np.flatnonzero(inside)
    sites = np.column_stack((X[inside], Y[inside]))
    quotas = room_quotas([size[2] * GRID_MAX**2 for size in sizes[:room_count]], len(sites))
    members = np.repeat(np.arange(room_count), quotas)
    assignment_score = np.log(0.015 + probabilities[:room_count, inside])
    if hints is not None and hint_weight:
        assignment_score -= hint_weight * ((sites - hints[:room_count, None, :]) ** 2).sum(axis=2) / (GRID_MAX**2)
    rows, slots = linear_sum_assignment(-assignment_score[members].T)
    room_regions, room_centers = [], []
    for index in range(room_count):
        selected = rows[members[slots] == index]
        tiles = cell_indices[selected]
        columns, lines = tiles % RESOLUTION, tiles // RESOLUTION
        outline = unary_union([box(x * STEP, y * STEP, (x + 1) * STEP, (y + 1) * STEP)
                              for x, y in zip(columns, lines, strict=True)])
        region = max(polygon_parts(available.intersection(outline)), key=lambda part: part.area, default=None)
        if region is None or region.area <= 0:
            raise ValueError("A room lost its area during layout construction")
        point_scores = assignment_score[index, selected].copy()
        if center_weight:
            exemplar_centers, exemplar_weights = neighbors[index]
            width, depth, _ = sizes[index]
            bandwidth = np.maximum(0.42 * GRID_MAX * np.array([width, depth]), STEP)
            offsets = (sites[selected, None, :] - exemplar_centers[None, :, :]) / bandwidth
            density = np.exp(-0.5 * (offsets**2).sum(axis=2)) @ exemplar_weights
            point_scores += center_weight * np.log(0.02 + density)
        if hints is not None and center_hint_weights is not None and region.covers(Point(hints[index])):
            width, depth, _ = sizes[index]
            scale = max(2 * STEP, min(width, depth) * GRID_MAX / 2)
            error = ((sites[selected] - hints[index]) ** 2).sum(axis=1) / (scale**2)
            point_scores -= 0.35 * center_hint_weights[index] * np.minimum(error, 4)
        ordered = selected[np.argsort(-point_scores, kind="stable")]
        center = next((tuple(sites[which]) for which in ordered if region.contains(Point(sites[which]))), None)
        if center is None:
            point = region.representative_point()
            center = (point.x, point.y)
        room_regions.append(region)
        room_centers.append(center)

    min_x, min_y, width, height = frame
    transform = (width / GRID_MAX, 0, 0, height / GRID_MAX, min_x, min_y)
    regions = {index: affine_transform(region, transform) for index, region in enumerate(room_regions + entrances)}
    centers = [(min_x + x * width / GRID_MAX, min_y + y * height / GRID_MAX) for x, y in room_centers + entrance_centers]
    layout, spatial = assemble_layout(request, envelope, make_valid(envelope), regions, centers)
    return layout, spatial, centers


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--additional-bundle", type=Path, action="append", default=[])
    parser.add_argument("--sft-train", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    fit(args.bundle, args.sft_train, args.output, args.additional_bundle)


if __name__ == "__main__":
    main()
