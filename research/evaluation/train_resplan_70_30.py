"""Train new ResPlan occupancy and placement models from a clean family split."""

import argparse
import time
from pathlib import Path
from zipfile import is_zipfile

import numpy as np
import torch
from safetensors import safe_open
from safetensors.torch import load_file, save_file
from torch.nn import functional as F

from layout_template_prior import ORIENTATIONS
from layout_view_model import CENTER_CELLS, MASK_CELLS, center_loss, encode, network, transform_batch


def fit(args):
    torch.set_num_threads(args.threads)
    torch.manual_seed(7030)
    rng = np.random.default_rng(7030)
    if args.wait_for_data and not is_zipfile(args.arrays):
        deadline = time.monotonic() + args.wait_for_data
        while not is_zipfile(args.arrays) and time.monotonic() < deadline:
            time.sleep(2)
    with np.load(args.arrays, allow_pickle=False) as data:
        types, features, contexts, offsets, silhouettes, points, masks = [data[key] for key in (
            "types", "features", "contexts", "offsets", "centered_envelopes", "points", "masks")]
        prior_count, original_count = int(data["prior_count"]), int(data["original_count"])
        split_sha256, test_sha256 = str(data["split_sha256"]), str(data["test_sha256"])
    layouts = len(offsets) - 1 if args.augment else original_count
    spaces = int(offsets[layouts])
    space_layouts = np.repeat(np.arange(layouts), np.diff(offsets[:layouts + 1]))
    points = points.astype(np.float32)
    inputs = encode(types[:1], features[:1], contexts[:1], silhouettes[:1]).shape[1]
    model = network(inputs)
    if args.initial:
        with safe_open(args.initial, framework="pt") as checkpoint:
            if checkpoint.metadata()["split_sha256"] != split_sha256 or checkpoint.metadata()["mode"] != "native":
                raise ValueError("The replay run must start from the native checkpoint on this exact split")
        model.load_state_dict(load_file(args.initial))
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.00055 if args.initial else 0.00125, weight_decay=0.012)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, args.epochs, eta_min=0.00013)
    label = "augmented" if args.augment else "native"
    origin = "the clean native checkpoint" if args.initial else "fresh weights"
    print(f"Training {label} model from {origin} on {layouts} layout records and {spaces} space labels", flush=True)
    for epoch in range(args.epochs):
        totals = np.zeros(2)
        replay = bool(args.initial)
        epoch_size = 2 * spaces if replay else spaces
        order = rng.permutation(epoch_size)
        for start in range(0, epoch_size, 768):
            batch = order[start:start + 768]
            indices = batch % spaces
            owners = space_layouts[indices]
            batch_features, batch_envelopes = features[indices], silhouettes[owners]
            batch_points, batch_masks = points[indices], masks[indices]
            if replay:
                orientation = np.where(batch < spaces, 0, 1 + (owners + epoch) % (len(ORIENTATIONS) - 1))
                transform_batch(orientation, batch_features, batch_envelopes, batch_points, batch_masks)
            elif args.augment and epoch < len(ORIENTATIONS):
                transform_batch((owners + epoch) % len(ORIENTATIONS), batch_features, batch_envelopes, batch_points, batch_masks)
            values = torch.from_numpy(encode(types[indices], batch_features, contexts[indices], batch_envelopes))
            expected = torch.from_numpy(batch_masks.reshape(-1, MASK_CELLS)).float()
            mask_logits, center_logits = model(values).split((MASK_CELLS, CENTER_CELLS), dim=1)
            mask_probability = mask_logits.sigmoid()
            dice = 1 - (2 * (mask_probability * expected).sum(dim=1) + 1) / (mask_probability.sum(dim=1) + expected.sum(dim=1) + 1)
            masks_loss = F.binary_cross_entropy_with_logits(mask_logits, expected, reduction="none").mean(dim=1) + 0.40 * dice
            centers_loss = center_loss(center_logits, torch.from_numpy(batch_points), reduction="none")
            weights = torch.from_numpy(np.where(batch < spaces, 0.80, 0.20).astype(np.float32)) if replay else torch.ones(len(batch))
            masks_loss, centers_loss = (loss.dot(weights) / weights.sum() for loss in (masks_loss, centers_loss))
            optimizer.zero_grad(set_to_none=True)
            (masks_loss + 0.18 * centers_loss).backward()
            optimizer.step()
            totals += np.array((masks_loss.item(), centers_loss.item())) * len(indices)
        schedule.step()
        occupancy, placement = totals / epoch_size
        print(f"{label} epoch {epoch + 1}/{args.epochs}, mask loss {occupancy:.4f}, center loss {placement:.4f}", flush=True)
    views = min(args.epochs + int(bool(args.initial)), len(ORIENTATIONS)) if args.augment else 1
    save_file(model.state_dict(), args.output, metadata={"input_width": str(inputs), "train_count": str(prior_count),
              "training_originals": str(original_count), "training_source_variants": str(layouts - original_count),
              "training_spaces": str(spaces), "training_layout_views": str(layouts * views), "orientations": str(views),
              "epochs": str(args.epochs), "mode": label, "native_replay": str(bool(args.initial)).lower(),
              "split_sha256": split_sha256, "test_sha256": test_sha256})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arrays", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--augment", action="store_true")
    parser.add_argument("--initial", type=Path, help="Continue the clean native model with native examples and transformed views")
    parser.add_argument("--epochs", type=int, default=10)
    parser.add_argument("--threads", type=int, default=2)
    parser.add_argument("--wait-for-data", type=int, default=0)
    args = parser.parse_args()
    if args.output.exists() or min(args.epochs, args.threads) < 1:
        parser.error("Use a new checkpoint and positive epoch and thread counts")
    if args.initial and not args.augment:
        parser.error("Native replay requires geometric augmentation")
    fit(args)


if __name__ == "__main__":
    main()
