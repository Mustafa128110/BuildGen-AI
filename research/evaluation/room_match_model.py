"""Train a same-type room-to-polygon compatibility model."""

import argparse
import time
from pathlib import Path
from zipfile import is_zipfile

import numpy as np
import torch
from safetensors import safe_open
from safetensors.torch import load_file, save_file
from torch import nn

from spatial_layout_prior import RESOLUTION, ROOM_TYPES, LayoutPrior


def context_by_bounds(bounds, types):
    mins, maxs = bounds[:, :2], bounds[:, 2:]
    separation = np.maximum(np.maximum(mins[:, None, :] - maxs[None, :, :], mins[None, :, :] - maxs[:, None, :]), 0)
    distance = np.sqrt((separation**2).sum(axis=2))
    affinity = np.exp(-distance / 0.08)
    np.fill_diagonal(affinity, 0)
    kinds = np.asarray(types)[:, None] == np.asarray(ROOM_TYPES)[None, :]
    return (affinity @ kinds.astype(np.float32)) * 0.20


def descriptor(wanted, observed, requested_context, observed_context, owners, replacements, rplan):
    ratio = np.log(np.maximum(observed[replacements], 1e-5) / np.maximum(wanted[owners], 1e-5)).clip(-2, 2)
    requested_links, contacts = requested_context[owners], observed_context[replacements]
    return np.column_stack((ratio, abs(ratio), wanted[owners], requested_links, contacts,
                            abs(requested_links - contacts), np.full(len(owners), float(rplan)))).astype(np.float32)


def raster_descriptors(masks):
    occupied_x = masks.any(axis=1)
    occupied_y = masks.any(axis=2)
    x0, y0 = occupied_x.argmax(axis=1), occupied_y.argmax(axis=1)
    x1 = RESOLUTION - occupied_x[:, ::-1].argmax(axis=1)
    y1 = RESOLUTION - occupied_y[:, ::-1].argmax(axis=1)
    bounds = np.column_stack((x0, y0, x1, y1)) / RESOLUTION
    fraction = masks.mean(axis=(1, 2))
    return bounds, np.column_stack((bounds[:, 2:] - bounds[:, :2], fraction)), fraction > 0


def training_rows(types, features, contexts, masks, offsets, rng, rplan):
    bounds, measured, active = raster_descriptors(masks)
    wanted = np.column_stack((features[:, 0] / 1.8, features[:, 1] / 1.8, (features[:, 2] / 2)**2))
    links = contexts[:, 2 * len(ROOM_TYPES):]
    values, labels, weights = [], [], []
    for start, stop in zip(offsets[:-1], offsets[1:], strict=True):
        kinds = types[start:stop]
        room_mask = active[start:stop] & (kinds != "front_door")
        eligible = (kinds[:, None] == kinds[None, :]) & room_mask[:, None] & room_mask[None, :]
        repeated = eligible.sum(axis=1) > 1
        owners, alternatives = np.nonzero(eligible & repeated[:, None])
        if not len(owners):
            continue
        noisy = measured[start:stop] * np.exp(rng.normal(0.0, (0.14, 0.14, 0.065), size=(stop - start, 3)))
        observed_links = context_by_bounds(bounds[start:stop], kinds)
        values.append(descriptor(wanted[start:stop], noisy, links[start:stop], observed_links, owners, alternatives, rplan))
        positive = owners == alternatives
        labels.append(positive)
        weights.append(np.where(positive, np.maximum(1, eligible.sum(axis=1)[owners] - 1), 1))
    if not values:
        raise ValueError("No repeated room types contributed matching examples")
    return np.concatenate(values), np.concatenate(labels).astype(np.float32), np.concatenate(weights).astype(np.float32)


def read_variants(path, test_sha256, rng, rplan=False):
    with np.load(path, allow_pickle=False) as archive:
        if str(archive["test_sha256"]) != test_sha256:
            raise ValueError("Training data were prepared with a different fixed holdout")
        offsets = archive["offsets"]
        data = training_rows(archive["types"], archive["features"], archive["contexts"], archive["masks"], offsets, rng, rplan)
        return data, len(offsets) - 1, str(archive["variant_sha256"])


def layers(columns):
    return nn.Sequential(nn.Linear(columns, 48), nn.LayerNorm(48), nn.GELU(), nn.Linear(48, 32), nn.GELU(), nn.Linear(32, 1))


def fit(args):
    torch.set_num_threads(3)
    torch.manual_seed(981)
    rng = np.random.default_rng(981)
    prior = LayoutPrior(args.prior)
    original = training_rows(prior.types, prior.features, prior.contexts, prior.masks, prior.offsets, rng, False)
    variants, alternate_count, _ = read_variants(args.variants, prior.test_sha256, rng)
    print(f"ResPlan layouts {prior.train_count + alternate_count}, polygon matches {len(original[1]) + len(variants[1])}", flush=True)
    if args.wait_for_rplan and not is_zipfile(args.rplan):
        print("Waiting for expanded RPLAN arrays", flush=True)
        deadline = time.monotonic() + args.wait_for_rplan
        while not is_zipfile(args.rplan) and time.monotonic() < deadline:
            time.sleep(2)
    external, external_count, external_identity = read_variants(args.rplan, prior.test_sha256, rng, rplan=True)
    print(f"RPLAN layouts {external_count}, polygon matches {len(external[1])}", flush=True)
    features, targets, weights = (torch.from_numpy(np.concatenate(parts)) for parts in zip(original, variants, external, strict=True))
    target_count = len(original[1]) + len(variants[1])
    weights[target_count:] *= 0.6
    model = layers(features.shape[1])
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.00125, weight_decay=0.005)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, 9, eta_min=0.00020)
    for epoch in range(9):
        count = target_count if epoch >= 7 else len(features)
        total = 0.0
        for indices in torch.randperm(count).split(3072):
            logits = model(features[indices]).squeeze(-1)
            loss = nn.functional.binary_cross_entropy_with_logits(logits, targets[indices], weight=weights[indices], reduction="sum") / weights[indices].sum()
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            optimizer.step()
            total += float(loss.detach()) * len(indices)
        schedule.step()
        print(f"Room matching epoch {epoch + 1}/9, {'ResPlan' if epoch >= 7 else 'mixed'} loss {total / count:.4f}", flush=True)
    save_file(model.state_dict(), args.output, metadata={"columns": str(features.shape[1]), "rplan_layouts": str(external_count),
              "resplan_layouts": str(prior.train_count + alternate_count), "matching_examples": str(len(features)),
              "rplan_training_ids_sha256": external_identity, "test_sha256": prior.test_sha256})


class RoomMatchModel:
    def __init__(self, checkpoint):
        with safe_open(checkpoint, framework="pt") as archive:
            self.metadata = archive.metadata()
        self.model = layers(int(self.metadata["columns"]))
        self.model.load_state_dict(load_file(checkpoint))
        self.model.eval()

    def predict(self, columns):
        with torch.inference_mode():
            return self.model(torch.from_numpy(columns)).squeeze(-1).numpy()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("prior", "variants", "rplan", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--wait-for-rplan", type=int, default=0)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Use a new model checkpoint path")
    fit(args)


if __name__ == "__main__":
    main()
