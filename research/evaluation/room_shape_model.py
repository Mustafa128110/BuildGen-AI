"""Learn room occupancy around an interior point from audited layout masks."""

import argparse
import time
from pathlib import Path
from zipfile import is_zipfile

import numpy as np
import torch
from safetensors import safe_open
from safetensors.torch import load_file, save_file
from scipy.ndimage import uniform_filter
from torch import nn

from placement_data import GRID_MAX
from room_recovery_model import clean_size
from spatial_layout_prior import RESOLUTION, ROOM_TYPES, STEP, X, Y, LayoutPrior


def shape_features(cells, anchor, size, kind, inside):
    y, x = cells.T
    width, depth, area = size
    scale = np.maximum(np.array((width, depth)) * GRID_MAX, STEP)
    distance = np.abs((np.column_stack((X[y, x], Y[y, x])) - anchor) / scale)
    horizontal, vertical = distance.T
    near_edge = uniform_filter(inside.astype(np.float32), 5, mode="constant")[y, x]
    static = (width, depth, area, min(1.5, area / max(width * depth, 1e-6)), *(kind == label for label in ROOM_TYPES))
    return np.column_stack((horizontal, vertical, horizontal * vertical, distance.max(axis=1), near_edge,
                            np.broadcast_to(static, (len(cells), len(static))))).astype(np.float32)


def examples(types, features, envelopes, points, masks, offsets, rng):
    values, targets = [], []
    for start, end, envelope in zip(offsets[:-1], offsets[1:], envelopes, strict=True):
        inside = envelope.repeat(2, axis=0).repeat(2, axis=1)
        for index in range(start, end):
            kind, mask = types[index], masks[index]
            if kind == "front_door" or mask.sum() < 4:
                continue
            bounds = clean_size(features[index])
            room_x, room_y = points[index]
            near = ((np.abs(X - room_x) <= max(2 * STEP, bounds[0] * GRID_MAX * 1.05))
                    & (np.abs(Y - room_y) <= max(2 * STEP, bounds[1] * GRID_MAX * 1.05)))
            positive, negative = np.argwhere(mask & near), np.argwhere(inside & near & ~mask)
            if not len(positive) or not len(negative):
                continue
            selected = []
            for group in (positive, negative):
                selected.append(group[rng.choice(len(group), min(10, len(group)), replace=False)])
            values.append(shape_features(np.concatenate(selected), points[index], bounds, kind, inside))
            targets.append(np.repeat((1, 0), [len(group) for group in selected]))
    if not values:
        raise ValueError("No usable room occupancy examples")
    return np.concatenate(values), np.concatenate(targets).astype(np.float32)


def layers(columns):
    return nn.Sequential(nn.Linear(columns, 48), nn.GELU(), nn.Linear(48, 32), nn.GELU(), nn.Linear(32, 1))


def imported_examples(path, checksum, rng):
    with np.load(path, allow_pickle=False) as data:
        if str(data["test_sha256"]) != checksum:
            raise ValueError("Shape training arrays used a different fixed holdout")
        offsets = data["offsets"]
        values, labels = examples(data["types"], data["features"], data["centered_envelopes"], data["points"], data["masks"], offsets, rng)
        return values, labels, len(offsets) - 1, str(data["variant_sha256"])


def fit(args):
    torch.set_num_threads(3)
    torch.manual_seed(883)
    rng = np.random.default_rng(883)
    prior = LayoutPrior(args.prior)
    values, labels = examples(prior.types, prior.features, prior.centered_envelopes, prior.points, prior.masks, prior.offsets, rng)
    print(f"ResPlan families {prior.train_count}, occupancy samples {len(labels)}", flush=True)
    variants, variant_labels, variant_count, _ = imported_examples(args.variants, prior.test_sha256, rng)
    print(f"ResPlan alternate layouts {variant_count}, occupancy samples {len(variant_labels)}", flush=True)
    if args.wait_for_rplan and not is_zipfile(args.rplan):
        print("Waiting for the audited RPLAN arrays", flush=True)
        deadline = time.monotonic() + args.wait_for_rplan
        while not is_zipfile(args.rplan) and time.monotonic() < deadline:
            time.sleep(2)
    external, external_labels, layout_count, identity = imported_examples(args.rplan, prior.test_sha256, rng)
    print(f"RPLAN layouts {layout_count}, occupancy samples {len(external_labels)}", flush=True)
    target_count = len(values) + len(variants)
    samples = torch.from_numpy(np.concatenate((values, variants, external)))
    expected = torch.from_numpy(np.concatenate((labels, variant_labels, external_labels)))
    weights = torch.ones(len(samples))
    weights[target_count:] = 0.65
    model = layers(samples.shape[1])
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.002, weight_decay=0.004)
    for epoch in range(5):
        running = 0.0
        count = target_count if epoch == 4 else len(samples)
        for indices in torch.randperm(count).split(4096):
            logits = model(samples[indices]).squeeze(-1)
            loss = nn.functional.binary_cross_entropy_with_logits(logits, expected[indices], weight=weights[indices])
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            optimizer.step()
            running += float(loss.detach()) * len(indices)
        print(f"Shape epoch {epoch + 1}/5, loss {running / count:.4f}", flush=True)
    save_file(model.state_dict(), args.output, metadata={"columns": str(samples.shape[1]), "rplan_layouts": str(layout_count),
              "resplan_layouts": str(prior.train_count + variant_count), "training_examples": str(len(samples)),
              "rplan_training_ids_sha256": identity, "test_sha256": prior.test_sha256})


class RoomShapeModel:
    def __init__(self, checkpoint):
        with safe_open(checkpoint, framework="pt") as archive:
            self.metadata = archive.metadata()
        self.model = layers(int(self.metadata["columns"]))
        self.model.load_state_dict(load_file(checkpoint))
        self.model.eval()

    def predict(self, cells, anchor, size, kind, inside):
        features = shape_features(cells, anchor, size, kind, inside)
        with torch.inference_mode():
            return self.model(torch.from_numpy(features)).squeeze(-1).sigmoid().numpy()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("prior", "variants", "rplan", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--wait-for-rplan", type=int, default=0)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    fit(args)


if __name__ == "__main__":
    main()
