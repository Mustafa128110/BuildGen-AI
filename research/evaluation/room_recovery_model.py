"""Train a local occupancy model to recover missing parts of room polygons."""

import argparse
from pathlib import Path

import numpy as np
import torch
from safetensors import safe_open
from safetensors.torch import load_file, save_file
from scipy.ndimage import binary_dilation, uniform_filter
from torch import nn

from spatial_layout_prior import RESOLUTION, ROOM_TYPES, LayoutPrior


AXIS = np.arange(RESOLUTION)
YY, XX = np.meshgrid(AXIS, AXIS, indexing="ij")
SIDES = (XX, YY, RESOLUTION - 1 - XX, RESOLUTION - 1 - YY)
NEIGHBORS = ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1))


def cell_features(room, other, inside, size, kind, cells):
    y, x = cells[:, 0], cells[:, 1]
    contact = np.pad(room, 1)
    borders = [contact[y + 1 + dy, x + 1 + dx] for dy, dx in NEIGHBORS]
    room_density = [uniform_filter(room.astype(np.float32), count, mode="constant")[y, x] for count in (3, 5, 9)]
    context = [uniform_filter(mask.astype(np.float32), count, mode="constant")[y, x]
               for mask in (other, inside) for count in (3, 5)]
    room_y, room_x = np.nonzero(room)
    width, depth, area = size
    width, depth = max(width * RESOLUTION, 1), max(depth * RESOLUTION, 1)
    horizontal = np.maximum(room_x.min() - x, x - room_x.max()).clip(0) / width
    vertical = np.maximum(room_y.min() - y, y - room_y.max()).clip(0) / depth
    relative = [abs(x - room_x.mean()) / width, abs(y - room_y.mean()) / depth, horizontal, vertical]
    constants = [width / RESOLUTION, depth / RESOLUTION, area, np.clip(room.sum() / max(area * RESOLUTION**2, 1), 0, 2),
                 (np.ptp(room_x) + 1) / width,
                 (np.ptp(room_y) + 1) / depth, *[kind == room_type for room_type in ROOM_TYPES]]
    return np.column_stack((*borders, *room_density, *context, *relative,
                            np.broadcast_to(constants, (len(cells), len(constants))))).astype(np.float32)


def clean_size(features):
    return features[0] / 1.8, features[1] / 1.8, (features[2] / 2) ** 2


def examples(types, features, envelopes, masks, offsets, rng):
    values, labels = [], []
    for start, stop, coarse in zip(offsets[:-1], offsets[1:], envelopes, strict=True):
        inside = coarse.repeat(2, axis=0).repeat(2, axis=1)
        occupied = masks[start:stop].sum(axis=0)
        for index in range(start, stop):
            kind, target = types[index], masks[index]
            if kind == "front_door" or target.sum() < 4:
                continue
            distance_map = SIDES[rng.integers(len(SIDES))]
            cut = distance_map[target].min() + rng.integers(1, 4)
            visible = target & (distance_map >= cut)
            if visible.sum() < max(2, target.sum() / 2):
                visible = target & (distance_map > distance_map[target].min())
            if not visible.any():
                continue
            other = occupied > target
            ring = binary_dilation(visible, iterations=2) & (inside | target) & ~other & ~visible
            positive, negative = np.argwhere(ring & target), np.argwhere(ring & ~target)
            if not len(positive) or not len(negative):
                continue
            positive = positive[rng.choice(len(positive), min(8, len(positive)), replace=False)]
            negative = negative[rng.choice(len(negative), min(16, len(negative)), replace=False)]
            cells = np.concatenate((positive, negative))
            values.append(cell_features(visible, other, inside, clean_size(features[index]), kind, cells))
            labels.append(np.repeat((1, 0), (len(positive), len(negative))))
    return np.concatenate(values), np.concatenate(labels).astype(np.float32)


def model_layers(columns):
    return nn.Sequential(nn.Linear(columns, 48), nn.GELU(), nn.Linear(48, 32), nn.GELU(), nn.Linear(32, 1))


def variant_examples(path, checksum, rng):
    with np.load(path, allow_pickle=False) as archive:
        if str(archive["test_sha256"]) != checksum:
            raise ValueError("Training data must share the fixed holdout identity")
        offsets = archive["offsets"]
        identity = str(archive["variant_sha256"])
        columns, targets = examples(archive["types"], archive["features"], archive["centered_envelopes"], archive["masks"], offsets, rng)
    return columns, targets, len(offsets) - 1, identity


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("prior", "variants", "rplan", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    torch.set_num_threads(3)
    torch.manual_seed(821)
    rng = np.random.default_rng(821)
    prior = LayoutPrior(args.prior)
    domains, targets = [], []
    primary, labels = examples(prior.types, prior.features, prior.centered_envelopes, prior.masks, prior.offsets, rng)
    domains.append(primary)
    targets.append(labels)
    print(f"ResPlan training families: {prior.train_count}, boundary examples: {len(labels)}", flush=True)
    alternate, labels, alt_count, _ = variant_examples(args.variants, prior.test_sha256, rng)
    domains.append(alternate)
    targets.append(labels)
    print(f"ResPlan alternate layouts: {alt_count}, boundary examples: {len(labels)}", flush=True)
    imported, labels, rplan_count, identity = variant_examples(args.rplan, prior.test_sha256, rng)
    domains.append(imported)
    targets.append(labels)
    print(f"RPLAN training layouts: {rplan_count}, boundary examples: {len(labels)}", flush=True)

    values = torch.from_numpy(np.concatenate(domains))
    expected = torch.from_numpy(np.concatenate(targets))
    weights = torch.ones(len(values))
    weights[-len(imported):] = 0.65
    model = model_layers(values.shape[1])
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.002, weight_decay=0.005)
    for epoch in range(5):
        total = 0.0
        for batch in torch.randperm(len(values)).split(4096):
            logits = model(values[batch]).squeeze(-1)
            loss = nn.functional.binary_cross_entropy_with_logits(logits, expected[batch], weight=weights[batch])
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            optimizer.step()
            total += float(loss.detach()) * len(batch)
        print(f"Recovery epoch {epoch + 1}/5, loss {total / len(values):.4f}", flush=True)
    save_file(model.state_dict(), args.output, metadata={"columns": str(values.shape[1]), "rplan_layouts": str(rplan_count),
              "resplan_layouts": str(prior.train_count + alt_count), "rplan_training_ids_sha256": identity,
              "test_sha256": prior.test_sha256, "training_examples": str(len(values))})


class RoomRecoveryModel:
    def __init__(self, path):
        with safe_open(path, framework="pt") as checkpoint:
            self.metadata = checkpoint.metadata()
        self.model = model_layers(int(self.metadata["columns"]))
        self.model.load_state_dict(load_file(path))
        self.model.eval()

    def predict(self, room, other, inside, size, kind, cells):
        features = cell_features(room, other, inside, size, kind, cells)
        with torch.inference_mode():
            return self.model(torch.from_numpy(features)).squeeze(-1).sigmoid().numpy()


if __name__ == "__main__":
    main()
