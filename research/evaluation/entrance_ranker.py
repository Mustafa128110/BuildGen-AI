"""Learn to rank entrance positions along the building perimeter."""

import argparse
from pathlib import Path

import numpy as np
import torch
from safetensors import safe_open
from safetensors.torch import load_file, save_file
from shapely import distance, intersects_xy, points
from shapely.geometry import Point, box
from torch import nn

from placement_data import GRID_MAX, reference_spaces, to_grid
from retest_polygons import polygon_parts
from spatial_layout_prior import STEP, describe, layout_context, measurements, training_records


PROBE_DEPTHS = np.repeat((-8, -2, 2, 8, 20, 45), 3)
PROBE_ALONG = np.tile((-18, 0, 18), 6)


def entrance_candidates(grid, size, frame, context):
    width, depth, fraction = size
    aperture = np.maximum((np.array([width, depth]) * GRID_MAX), 0.5)
    locations, columns = [], []
    for polygon in polygon_parts(grid.simplify(0.65, preserve_topology=True)):
        ring = np.asarray(polygon.exterior.coords)
        # The signed area determines which segment normal faces the polygon interior.
        counterclockwise = polygon.exterior.is_ccw
        for start, end in zip(ring[:-1], ring[1:], strict=True):
            vector = end - start
            length = np.linalg.norm(vector)
            if length < 0.5:
                continue
            tangent = vector / length
            normal = np.array([-tangent[1], tangent[0]]) * (1 if counterclockwise else -1)
            span = np.abs(tangent) @ aperture
            thickness = np.abs(normal) @ aperture
            edge_offsets = np.linspace(0.07 * length, 0.93 * length, num=max(2, int(length / 3) + 1))
            fitting_end = min(length * 0.5, span * 0.5)
            offsets = np.unique(np.concatenate((edge_offsets, [fitting_end, length - fitting_end])))
            boundary = start + offsets[:, None] * tangent
            for ratio in (0.30, 0.55):
                inside = boundary + min(thickness * ratio, 12) * normal
                admissible = intersects_xy(grid, inside[:, 0], inside[:, 1])
                inside, edge, selected = inside[admissible], boundary[admissible], offsets[admissible]
                if not len(selected):
                    continue
                probes = edge[:, None, :] + PROBE_DEPTHS[None, :, None] * normal + PROBE_ALONG[None, :, None] * tangent
                local = intersects_xy(grid, probes[:, :, 0], probes[:, :, 1])
                normal_sign = np.broadcast_to(normal, (len(selected), 2))
                plan = np.broadcast_to([width, depth, fraction * 20, np.log(frame[2] / frame[3]),
                                        grid.area / GRID_MAX**2, span / (thickness + 0.5), length / GRID_MAX, ratio,
                                        *context], (len(selected), len(context) + 8))
                edge_features = np.column_stack((inside / GRID_MAX, normal_sign, selected / length,
                                                 np.minimum(selected, length - selected) / max(span, 1)))
                columns.append(np.column_stack((edge_features, plan, local)))
                locations.append(inside)
    if not locations:
        return np.empty((0, 2)), np.empty((0, 0))
    return np.concatenate(locations), np.concatenate(columns).astype(np.float32)


def rank_model(input_width):
    return nn.Sequential(nn.Linear(input_width, 64), nn.LayerNorm(64), nn.GELU(), nn.Linear(64, 48),
                         nn.GELU(), nn.Linear(48, 1))


def fit(bundles, source, output, epochs):
    torch.manual_seed(49)
    torch.set_num_threads(4)
    rng = np.random.default_rng(49)
    records, targets = [], []
    count = 0
    for request, reference, test_checksum in training_records(bundles, source):
        _, frame, grid, spaces, _, _, _ = describe(request)
        room_count = len(request["rooms"])
        if room_count == len(spaces):
            count += 1
            continue
        contexts = layout_context(request, spaces, frame)
        entrances = {name: to_grid(geometry, frame) for group, name, geometry in reference_spaces(request, reference)
                     if group == "entrances"}
        for index in range(room_count, len(spaces)):
            space = spaces[index]
            locations, values = entrance_candidates(grid, measurements(request, space, frame), frame, contexts[index])
            if not len(locations):
                continue
            error = distance(entrances[space["id"]], points(locations))
            nearest = np.argsort(error, kind="stable")[:16]
            negative_pool = np.flatnonzero(error > 2)
            negatives = rng.choice(negative_pool, min(64, len(negative_pool)), replace=False)
            chosen = np.union1d(nearest, negatives)
            records.append(values[chosen])
            targets.append(np.exp(-0.5 * (error[chosen] / 2.0) ** 2).astype(np.float32))
        count += 1
        if count % 1024 == 0:
            print(f"Prepared perimeter candidates for {count} training plans", flush=True)

    features = torch.from_numpy(np.concatenate(records))
    labels = torch.from_numpy(np.concatenate(targets))
    model = rank_model(features.shape[1])
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.002, weight_decay=0.005)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, epochs, eta_min=0.0002)
    for epoch in range(epochs):
        running_loss = 0.0
        for indices in torch.randperm(len(features)).split(2048):
            expected = labels[indices]
            loss = nn.functional.binary_cross_entropy_with_logits(model(features[indices]).squeeze(-1), expected,
                                                                  weight=1 + 2 * expected)
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            optimizer.step()
            running_loss += float(loss.detach()) * len(indices)
        schedule.step()
        print(f"Entrance epoch {epoch + 1}/{epochs}, loss {running_loss / len(features):.4f}", flush=True)
    if output.exists():
        raise FileExistsError(output)
    save_file(model.state_dict(), output, metadata={"input_width": str(features.shape[1]), "train_count": str(count),
                                                     "test_sha256": test_checksum})


class EntranceRanker:
    def __init__(self, checkpoint, prior):
        with safe_open(checkpoint, framework="pt") as archive:
            metadata = archive.metadata()
        if int(metadata["train_count"]) != prior.train_count or metadata["test_sha256"] != prior.test_sha256:
            raise ValueError("Entrance weights and geometry prior used different training bundles")
        self.model = rank_model(int(metadata["input_width"]))
        self.model.load_state_dict(load_file(checkpoint))
        self.model.eval()

    def candidate_scores(self, features):
        with torch.inference_mode():
            return self.model(torch.from_numpy(features)).squeeze(-1).sigmoid().numpy()

    def __call__(self, request, prediction, index, size, hint, used):
        _, frame, grid, spaces, probabilities, neighbors = prediction
        context = layout_context(request, spaces, frame)[index]
        positions, features = entrance_candidates(grid, size, frame, context)
        if not len(positions):
            return None
        scores = self.candidate_scores(features)
        guesses, weights = neighbors[index]
        scores += 0.36 * (np.exp(-((positions[:, None] - guesses) ** 2).sum(axis=2) / (2 * 18**2)) @ weights)
        if hint is not None:
            scores += 0.08 * np.exp(-((positions - hint) ** 2).sum(axis=1) / (2 * 40**2))
        entrance_id = spaces[index]["id"]
        adjacent = {edge["to"] if edge["from"] == entrance_id else edge["from"] for edge in request["connections"]
                    if edge["type"] == "direct" and entrance_id in (edge["from"], edge["to"])}
        for room_index, room in enumerate(request["rooms"]):
            if room["id"] in adjacent:
                inward = positions + 2 * STEP * features[:, 2:4]
                cells = np.clip((inward / STEP).astype(int), 0, probabilities.shape[-1] - 1)
                scores += 0.12 * probabilities[room_index, cells[:, 1], cells[:, 0]]
        width, depth = np.maximum(np.array(size[:2]) * GRID_MAX, 0.5)
        for choice in np.argsort(-scores, kind="stable"):
            x, y = positions[choice]
            polygon = grid.intersection(box(x - width / 2, y - depth / 2, x + width / 2, y + depth / 2)).difference(used)
            region = max(polygon_parts(polygon), key=lambda part: part.area, default=None)
            if region is not None and region.area > 0:
                point = Point(x, y) if region.contains(Point(x, y)) else region.representative_point()
                return region, (point.x, point.y)
        return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, action="append", required=True)
    parser.add_argument("--sft-train", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--epochs", type=int, default=12)
    args = parser.parse_args()
    if args.epochs < 1:
        parser.error("Use at least one training epoch")
    fit(args.bundle, args.sft_train, args.output, args.epochs)


if __name__ == "__main__":
    main()
