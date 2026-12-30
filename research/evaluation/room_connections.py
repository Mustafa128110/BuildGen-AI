"""Measure room-to-room spacing with the plan envelope as the scale."""

import math

import numpy as np
from shapely.geometry import shape

from placement_data import envelope_frame
from spatial_layout_prior import ROOM_TYPES, measurements


EDGE_TYPES = ("direct", "adjacency", "via_door")


def room_edges(request):
    indices = {room["id"]: index for index, room in enumerate(request["rooms"])}
    pairs = {}
    for edge in request["connections"]:
        first, second = indices.get(edge["from"]), indices.get(edge["to"])
        kind = edge["type"]
        if first is None or second is None or first == second or kind not in EDGE_TYPES:
            continue
        pair = tuple(sorted((first, second)))
        if pair not in pairs or EDGE_TYPES.index(kind) < EDGE_TYPES.index(pairs[pair]):
            pairs[pair] = kind
    return [(first, second, kind) for (first, second), kind in sorted(pairs.items())]


def ordered_rooms(request, layout):
    by_id = {room["id"]: shape(room["geometry"]) for room in layout["rooms"]}
    return [by_id[room["id"]] for room in request["rooms"]]


def connection_stats(request, layout, reference):
    _, (_, _, width, height) = envelope_frame(request)
    diagonal = math.hypot(width, height)
    predicted = ordered_rooms(request, layout)
    actual = ordered_rooms(request, reference)
    errors, gaps = [], []
    for first, second, _ in room_edges(request):
        gap = predicted[first].distance(predicted[second]) * 100 / diagonal
        expected = actual[first].distance(actual[second]) * 100 / diagonal
        errors.append(abs(expected - gap))
        gaps.append(gap)
    return errors, gaps


def gap_features(request, edges, *, rplan):
    _, frame = envelope_frame(request)
    rooms = request["rooms"]
    sizes = np.array([measurements(request, room, frame) for room in rooms])
    degree = np.zeros(len(rooms))
    for first, second, _ in edges:
        degree[[first, second]] += 1
    width, height = frame[2:]
    context = (min(width, height) / max(width, height), sizes[:, 2].sum(), len(rooms) / 12, float(rplan))
    data = []
    for first, second, kind in edges:
        a, b = sizes[first], sizes[second]
        type_a, type_b = rooms[first]["type"], rooms[second]["type"]
        counts = [int(type_a == name) + int(type_b == name) for name in ROOM_TYPES]
        data.append((*np.minimum(a, b), *np.maximum(a, b), abs(a[2] - b[2]), min(degree[first], degree[second]) / 8,
                     max(degree[first], degree[second]) / 8, *counts, *(kind == name for name in EDGE_TYPES), *context))
    return np.asarray(data, dtype=np.float32).reshape(-1, 9 + len(ROOM_TYPES) + len(EDGE_TYPES) + len(context))


def training_examples(request, reference, *, rplan=False):
    edges = room_edges(request)
    values = gap_features(request, edges, rplan=rplan)
    if not edges:
        return values, np.empty(0, dtype=np.float32)
    rooms = ordered_rooms(request, reference)
    _, frame = envelope_frame(request)
    diagonal = math.hypot(*frame[2:])
    gaps = [rooms[first].distance(rooms[second]) * 100 / diagonal for first, second, _ in edges]
    return values, np.asarray(gaps, dtype=np.float32)
