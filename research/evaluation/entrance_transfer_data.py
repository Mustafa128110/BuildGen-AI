"""Prepare candidate labels from ResPlan door polygons and RPLAN doorway segments."""

import numpy as np
from shapely import distance, points
from shapely.affinity import translate
from shapely.geometry import LineString, Polygon, shape

from entrance_ranker import entrance_candidates
from placement_data import GRID_MAX, envelope_frame, reference_spaces, to_grid
from spatial_layout_prior import describe, layout_context, measurements


SLOTS = 56


def rplan_annotation(source, request, reference):
    boundary = np.asarray(source["boundary"], dtype=float)
    if not np.isfinite(boundary[:2, :2]).all():
        return None
    origin = boundary[boundary[:, 3] == 0, :2].min(axis=0)
    segment = LineString(boundary[:2, :2] - origin)
    envelope, frame = envelope_frame(request)
    if segment.length <= 1 or not envelope.boundary.buffer(0.51).covers(segment):
        return None
    grid = to_grid(envelope, frame)
    target = to_grid(segment, frame)
    a, b = np.asarray(target.coords)
    # RPLAN supplies a line along the facade. The narrow dimension is used only
    # for sampling inward candidate points, with labels taken from the line itself.
    width, depth = np.maximum(np.abs(a - b), 2.0) / GRID_MAX
    size = (width, depth, width * depth)
    doorway = {"id": "front_door_0", "type": "front_door", "measurements": {
        "bounding_width_source_units": width * frame[2], "bounding_depth_source_units": depth * frame[3],
        "area_source_units_squared": size[2] * frame[2] * frame[3]}}
    edges = list(request["connections"])
    adjacent = min(reference["rooms"], key=lambda room: shape(room["geometry"]).distance(segment))
    if shape(adjacent["geometry"]).distance(segment) <= 1.1:
        edges.append({"from": doorway["id"], "to": adjacent["id"], "type": "direct"})
    graph = {**request, "entrances": [doorway], "connections": edges}
    context = layout_context(graph, request["rooms"] + [doorway], frame)[-1]
    return np.asarray(grid.exterior.coords, dtype=np.float32), frame, size, context, np.asarray(target.coords, dtype=np.float32)


def candidate_sample(grid, size, frame, context, target, rng, *, external):
    positions, columns = entrance_candidates(grid, size, frame, context)
    if not len(positions):
        return None
    if external:
        aperture = np.maximum(np.asarray(size[:2]) * GRID_MAX, 0.5)
        normals = columns[:, 2:4]
        inward = np.minimum((np.abs(normals) @ aperture) * columns[:, 13], 12.0)
        edge_positions = positions - normals * inward[:, None]
        error = distance(target, points(edge_positions)) + 0.22 * distance(target.centroid, points(edge_positions))
        sigma = 2.8
    else:
        error = distance(target, points(positions))
        sigma = 2.1
    if error.min() > (8 if external else 22):
        return None

    order = np.argsort(error, kind="stable")
    nearest = order[:min(12, len(order))]
    hard = order[len(nearest):min(44, len(order))]
    remote = order[min(44, len(order)):]
    medium = rng.choice(hard, min(16, len(hard)), replace=False)
    diverse = rng.choice(remote, min(SLOTS - len(nearest) - len(medium), len(remote)), replace=False)
    chosen = np.concatenate((nearest, medium, diverse))
    if len(chosen) < SLOTS:
        unused = order[~np.isin(order, chosen)]
        chosen = np.r_[chosen, unused[:SLOTS - len(chosen)]]
    features = np.zeros((SLOTS, columns.shape[1] + 1), dtype=np.float32)
    targets = np.zeros(SLOTS, dtype=np.float32)
    active = np.arange(SLOTS) < len(chosen)
    features[active, :-1] = columns[chosen]
    features[active, -1] = float(external)
    targets[active] = np.exp(-0.5 * (error[chosen] / sigma) ** 2)
    return features, targets, active


def resplan_samples(request, reference, rng):
    _, frame, grid, spaces, _, _, _ = describe(request)
    contexts = layout_context(request, spaces, frame)
    targets = {name: to_grid(geometry, frame) for group, name, geometry in reference_spaces(request, reference) if group == "entrances"}
    for index in range(len(request["rooms"]), len(spaces)):
        room = spaces[index]
        sample = candidate_sample(grid, measurements(request, room, frame), frame, contexts[index], targets[room["id"]], rng, external=False)
        if sample is not None:
            yield sample


def rplan_samples(coordinates, offsets, frames, sizes, contexts, lines, rng):
    for index, (start, stop) in enumerate(zip(offsets[:-1], offsets[1:], strict=True)):
        grid = Polygon(coordinates[start:stop])
        sample = candidate_sample(grid, sizes[index], frames[index], contexts[index], LineString(lines[index]), rng, external=True)
        if sample is not None:
            yield sample
