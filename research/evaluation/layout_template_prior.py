"""Retrieve complete training layouts and align rooms by type, size, and connections."""

import numpy as np
from scipy.ndimage import gaussian_filter
from scipy.optimize import linear_sum_assignment
from shapely import contains_xy

from placement_data import GRID_MAX
from spatial_layout_prior import COARSE_X, COARSE_Y, ROOM_TYPES, describe, layout_context


ORIGINAL = (False, False, False)
ORIENTATIONS = tuple((swap, flip_x, flip_y) for swap in (False, True) for flip_x in (False, True) for flip_y in (False, True))


def orient_mask(mask, orientation):
    swap, flip_x, flip_y = orientation
    transformed = mask.swapaxes(-2, -1) if swap else mask
    return transformed[..., ::-1 if flip_y else 1, ::-1 if flip_x else 1]


def orient_point(point, orientation):
    swap, flip_x, flip_y = orientation
    x, y = point[::-1] if swap else point
    return [GRID_MAX - x if flip_x else x, GRID_MAX - y if flip_y else y]


def match_spaces(features, context, types, candidate_features, candidate_context, candidate_types):
    same_type = np.asarray(types)[:, None] == candidate_types
    shape = features[:, None, :5] - candidate_features[:, :5]
    links = context[:, None, 2 * len(ROOM_TYPES):] - candidate_context[:, 2 * len(ROOM_TYPES):]
    cost = (shape**2).sum(axis=2) + 0.5 * (links**2).sum(axis=2)
    rows, columns = linear_sum_assignment(np.where(same_type, cost, 10.0))
    valid = same_type[rows, columns]
    return rows[valid], columns[valid], cost


class LayoutTemplatePrior:
    def __init__(self, prior):
        if prior.contexts is None or prior.offsets is None:
            raise ValueError("Complete-layout retrieval needs the fitted plan boundaries and room connections")
        self.prior = prior
        first_room = prior.offsets[:-1]
        self.plan_envelopes = prior.envelopes[first_room]
        self.plan_programs = prior.contexts[first_room, :2 * len(ROOM_TYPES)]
        self.plan_aspects = prior.features[first_room, -1]

    def matches(self, features, context, types, envelope, hints=None, confidence=None):
        prior = self.prior
        program = context[0, :2 * len(ROOM_TYPES)]
        envelope_distance = (self.plan_envelopes != envelope).mean(axis=1)
        program_distance = ((self.plan_programs - program) ** 2).mean(axis=1)
        aspect_distance = (self.plan_aspects - features[0, -1]) ** 2
        distance = 1.7 * envelope_distance + 2.3 * program_distance + aspect_distance
        pool = np.argpartition(distance, min(95, len(distance) - 1))[:96]
        results = []
        for plan in pool:
            candidates = np.arange(prior.offsets[plan], prior.offsets[plan + 1])
            rows, columns, cost = match_spaces(features, context, types, prior.features[candidates],
                                               prior.contexts[candidates], prior.types[candidates])
            if not len(rows):
                continue
            coverage_penalty = 0.30 * (1 - len(rows) / max(len(features), len(candidates)))
            combined = distance[plan] + 1.9 * cost[rows, columns].mean() + coverage_penalty
            if hints is not None:
                shifts = (prior.points[candidates[columns]] - hints[rows]) / GRID_MAX
                combined += 0.85 * (confidence[rows] * np.minimum((shifts**2).sum(axis=1), 0.35)).mean()
            results.append((combined, int(plan), rows, candidates[columns], ORIGINAL))
        return sorted(results, key=lambda item: (item[0], item[1]))[:12]

    def query_envelope(self, grid, envelope):
        return envelope

    def predict(self, request, blend=0.65, hints=None, confidence=None):
        prior = self.prior
        envelope, frame, grid, spaces, baseline_masks, neighbors = prior.predict(request)
        _, _, _, _, types, features, coarse = describe(request)
        context = layout_context(request, spaces, frame)
        matches = self.matches(features, context, types, self.query_envelope(grid, coarse), hints, confidence)
        if not matches:
            return envelope, frame, grid, spaces, baseline_masks, neighbors
        scores = np.array([match[0] for match in matches])
        weights = np.exp(-(scores - scores.min()) / max(0.015, 0.45 * np.median(scores)))
        masks = baseline_masks.copy()
        room_matches = [[] for _ in spaces]
        for weight, (_, _, indices, source, orientation) in zip(weights, matches, strict=True):
            for index, source_index in zip(indices, source, strict=True):
                room_matches[index].append((source_index, weight, orientation))

        for index, picks in enumerate(room_matches):
            if not picks:
                continue
            weights = np.array([weight for _, weight, _ in picks])
            weights /= weights.sum()
            room_masks = np.stack([orient_mask(prior.masks[source], orientation) for source, _, orientation in picks])
            room_points = np.array([orient_point(prior.points[source], orientation) for source, _, orientation in picks])
            exemplar_mask = gaussian_filter(np.einsum("i,ijk->jk", weights, room_masks), 0.7)
            masks[index] = (1 - blend) * masks[index] + blend * exemplar_mask
            base_points, base_weights = neighbors[index]
            neighbors[index] = (np.concatenate((base_points, room_points)),
                                np.concatenate(((1 - blend) * base_weights, blend * weights)))
        return envelope, frame, grid, spaces, masks, neighbors


class OrientedTemplatePrior(LayoutTemplatePrior):
    """Search rotations and reflections while retaining one vote per training plan."""

    def __init__(self, prior, orientation_penalty, exemplar_count=12):
        super().__init__(prior)
        if prior.centered_envelopes is None:
            raise ValueError("Orientation matching requires centered training envelope grids")
        self.orientation_penalty = orientation_penalty
        self.exemplar_count = exemplar_count
        self.oriented_envelopes = np.stack([orient_mask(prior.centered_envelopes, view).reshape(prior.train_count, -1)
                                            for view in ORIENTATIONS])

    def query_envelope(self, grid, envelope):
        return contains_xy(grid, COARSE_X, COARSE_Y).ravel()

    def matches(self, features, context, types, envelope, hints=None, confidence=None):
        prior = self.prior
        program = context[0, :2 * len(ROOM_TYPES)]
        program_distance = ((self.plan_programs - program) ** 2).mean(axis=1)
        envelope_distance = (self.oriented_envelopes != envelope).mean(axis=2)
        aspect_sign = np.array([-1 if orientation[0] else 1 for orientation in ORIENTATIONS])
        aspect_distance = (aspect_sign[:, None] * self.plan_aspects - features[0, -1]) ** 2
        penalty = np.array([self.orientation_penalty * (1.35 if swap else 1) * (swap or flip_x or flip_y)
                            for swap, flip_x, flip_y in ORIENTATIONS])
        distance = 1.7 * envelope_distance + 2.3 * program_distance + aspect_distance + penalty[:, None]
        flat = distance.ravel()
        pool = np.argpartition(flat, min(191, len(flat) - 1))[:192]
        best = {}
        for flat_index in pool:
            orientation_index, plan = divmod(int(flat_index), prior.train_count)
            orientation = ORIENTATIONS[orientation_index]
            candidates = np.arange(prior.offsets[plan], prior.offsets[plan + 1])
            room_features = prior.features[candidates]
            if orientation[0]:
                room_features = room_features[:, (1, 0, 2, 3, 4, 5, 6)]
            rows, columns, cost = match_spaces(features, context, types, room_features, prior.contexts[candidates], prior.types[candidates])
            if not len(rows):
                continue
            coverage = 0.30 * (1 - len(rows) / max(len(features), len(candidates)))
            score = float(flat[flat_index] + 1.9 * cost[rows, columns].mean() + coverage)
            previous = best.get(plan)
            if previous is None or (score, orientation) < (previous[0], previous[-1]):
                best[plan] = (score, plan, rows, candidates[columns], orientation)
        return sorted(best.values(), key=lambda entry: (entry[0], entry[1]))[:self.exemplar_count]


def combine_predictions(request, baseline, expanded, room_blend):
    envelope, frame, grid, spaces, masks, neighbors = baseline
    expanded_envelope, expanded_frame, _, expanded_spaces, expanded_masks, expanded_neighbors = expanded
    if frame != expanded_frame or spaces != expanded_spaces or not envelope.equals(expanded_envelope):
        raise ValueError("Both geometry predictions must correspond to the same floor-plan request")
    rooms = len(request["rooms"])
    combined_masks = np.concatenate(((1 - room_blend) * masks[:rooms] + room_blend * expanded_masks[:rooms],
                                     expanded_masks[rooms:]))
    combined_neighbors = []
    for (old_points, old_weights), (new_points, new_weights) in zip(neighbors[:rooms], expanded_neighbors[:rooms], strict=True):
        combined_neighbors.append((np.concatenate((old_points, new_points)),
                                   np.concatenate(((1 - room_blend) * old_weights, room_blend * new_weights))))
    combined_neighbors.extend(expanded_neighbors[rooms:])
    return envelope, frame, grid, spaces, combined_masks, combined_neighbors
