"""Train room occupancy and placement distributions with aligned plan views."""

import argparse
from pathlib import Path

import numpy as np
import torch
from safetensors import safe_open
from safetensors.torch import load_file, save_file
from shapely import contains_xy
from torch import nn
from torch.nn import functional as F

from layout_template_prior import ORIENTATIONS, orient_mask
from placement_data import GRID_MAX
from spatial_layout_prior import COARSE_X, COARSE_Y, RESOLUTION, ROOM_TYPES, LayoutPrior, describe, layout_context


CENTER_SIZE = 16
MASK_CELLS = RESOLUTION**2
CENTER_CELLS = CENTER_SIZE**2
CENTER_AXIS = (np.arange(CENTER_SIZE) + 0.5) * GRID_MAX / CENTER_SIZE
CENTER_POINTS = np.column_stack([axis.ravel() for axis in np.meshgrid(CENTER_AXIS, CENTER_AXIS)])


def encode(types, features, contexts, envelopes):
    one_hot = np.asarray(types)[:, None] == np.asarray(ROOM_TYPES)[None, :]
    coarse = envelopes.reshape(len(types), -1)
    return np.concatenate((features, contexts, 0.7 * one_hot, 0.35 * coarse), axis=1).astype(np.float32)


def network(input_width):
    return nn.Sequential(nn.Linear(input_width, 256), nn.LayerNorm(256), nn.GELU(), nn.Dropout(0.10),
                         nn.Linear(256, 224), nn.GELU(), nn.Dropout(0.10), nn.Linear(224, MASK_CELLS + CENTER_CELLS))


def swap_dimensions(features):
    swapped = features[:, (1, 0, 2, 3, 4, 5, 6)].copy()
    swapped[:, -1] *= -1
    return swapped


def transform_batch(views, features, envelopes, points, masks):
    for index, orientation in enumerate(ORIENTATIONS[1:], 1):
        rows = np.flatnonzero(views == index)
        if not len(rows):
            continue
        swap, flip_x, flip_y = orientation
        if swap:
            features[rows] = swap_dimensions(features[rows])
            points[rows] = points[rows, ::-1]
        if flip_x:
            points[rows, 0] = GRID_MAX - points[rows, 0]
        if flip_y:
            points[rows, 1] = GRID_MAX - points[rows, 1]
        envelopes[rows] = orient_mask(envelopes[rows], orientation)
        masks[rows] = orient_mask(masks[rows], orientation)


def center_loss(logits, positions, *, reduction="mean"):
    coordinates = (positions * (CENTER_SIZE / GRID_MAX) - 0.5).clamp(0, CENTER_SIZE - 1)
    base = coordinates.floor().long()
    next_cell = (base + 1).clamp(max=CENTER_SIZE - 1)
    wx, wy = (coordinates - base).unbind(dim=1)
    x, y = base.unbind(dim=1)
    next_x, next_y = next_cell.unbind(dim=1)
    indices = torch.stack((y * CENTER_SIZE + x, y * CENTER_SIZE + next_x,
                           next_y * CENTER_SIZE + x, next_y * CENTER_SIZE + next_x), dim=1)
    weights = torch.stack(((1 - wx) * (1 - wy), wx * (1 - wy), (1 - wx) * wy, wx * wy), dim=1)
    loss = -(F.log_softmax(logits, dim=1).gather(1, indices) * weights).sum(dim=1)
    return loss.mean() if reduction == "mean" else loss


def variant_data(variant_path, test_sha256):
    with np.load(variant_path, allow_pickle=False) as variants:
        if str(variants["test_sha256"]) != test_sha256:
            raise ValueError("The variant data must share the exact same fixed test")
        variant_count = len(variants["offsets"]) - 1
        variant_sha256 = str(variants["variant_sha256"])
        arrays = (variants["types"], variants["features"], variants["contexts"], variants["points"], variants["masks"],
                  variants["centered_envelopes"].repeat(np.diff(variants["offsets"]), axis=0))
    return arrays, variant_count, variant_sha256


def fit(prior_path, variant_path, checkpoint, epochs, *, transfer_path=None, initial_weights=None, adapt_epochs=0):
    if checkpoint.exists():
        raise FileExistsError(checkpoint)
    torch.manual_seed(715)
    torch.set_num_threads(3)
    rng = np.random.default_rng(715)
    prior = LayoutPrior(prior_path)
    if prior.centered_envelopes is None:
        raise ValueError("Training needs centered plan silhouettes")
    primary = (prior.types, prior.features, prior.contexts, prior.points, prior.masks,
               prior.centered_envelopes.repeat(np.diff(prior.offsets), axis=0))
    variants, variant_count, variant_sha256 = variant_data(variant_path, prior.test_sha256)
    datasets = [primary, variants]
    target_spaces = len(prior.types) + len(variants[0])
    if transfer_path:
        transfer, transfer_count, transfer_sha256 = variant_data(transfer_path, prior.test_sha256)
        datasets.append(transfer)
    types, features, contexts, points, masks, envelopes = [np.concatenate(blocks) for blocks in zip(*datasets, strict=True)]
    points = points.astype(np.float32)
    input_width = encode(types[:1], features[:1], contexts[:1], envelopes[:1]).shape[1]
    model = network(input_width)
    if initial_weights:
        seed = LayoutViewModel(initial_weights, prior)
        if seed.metadata["variant_sha256"] != variant_sha256:
            raise ValueError("The initialization checkpoint used different ResPlan variant data")
        model.load_state_dict(seed.model.state_dict())
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.00055 if initial_weights else 0.0012, weight_decay=0.01)
    total_epochs = epochs + adapt_epochs
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, total_epochs, eta_min=0.00012 if initial_weights else 0.00015)
    print(f"Training on {prior.train_count} ResPlan families and {variant_count} alternate layouts", flush=True)
    if transfer_path:
        print(f"Adding {transfer_count} RPLAN layouts with {len(transfer[0])} room polygons", flush=True)
    for epoch in range(total_epochs):
        losses = np.zeros(2)
        count = len(types) if epoch < epochs else target_spaces
        # Every space appears once in its original orientation and once in a different view each epoch.
        order = rng.permutation(2 * count)
        for start in range(0, len(order), 768):
            ids = order[start:start + 768]
            rows = ids % count
            views = np.where(ids < count, 0, 1 + (rows + epoch) % (len(ORIENTATIONS) - 1))
            batch_features, batch_envelopes, batch_points, batch_masks = features[rows], envelopes[rows], points[rows], masks[rows]
            transform_batch(views, batch_features, batch_envelopes, batch_points, batch_masks)
            sample = torch.from_numpy(encode(types[rows], batch_features, contexts[rows], batch_envelopes))
            targets = torch.from_numpy(batch_masks.reshape(-1, MASK_CELLS)).float()
            mask_logits, center_logits = model(sample).split((MASK_CELLS, CENTER_CELLS), dim=1)
            probability = mask_logits.sigmoid()
            dice = 1 - ((2 * (probability * targets).sum(dim=1) + 1) / (probability.sum(dim=1) + targets.sum(dim=1) + 1)).mean()
            mask_loss = F.binary_cross_entropy_with_logits(mask_logits, targets) + 0.4 * dice
            placement_loss = center_loss(center_logits, torch.from_numpy(batch_points))
            optimizer.zero_grad(set_to_none=True)
            (mask_loss + 0.18 * placement_loss).backward()
            optimizer.step()
            losses += np.array([mask_loss.item(), placement_loss.item()]) * len(ids)
        schedule.step()
        mask_mean, center_mean = losses / len(order)
        mode = "mixed" if transfer_path and epoch < epochs else "ResPlan"
        print(f"Epoch {epoch + 1}/{total_epochs} ({mode}), mask loss {mask_mean:.4f}, placement loss {center_mean:.4f}", flush=True)

    metadata = {"input_width": str(input_width), "train_count": str(prior.train_count), "additional_source_views": str(variant_count),
                "variant_sha256": variant_sha256, "test_sha256": prior.test_sha256, "training_spaces": str(len(types)),
                "epochs": str(total_epochs), "views_per_epoch": "2",
                "unique_orientation_views": str(min(total_epochs + 1, len(ORIENTATIONS)) * (prior.train_count + variant_count))}
    if transfer_path:
        metadata.update(rplan_training_ids_sha256=transfer_sha256, rplan_layouts=str(transfer_count),
                        mixed_epochs=str(epochs), resplan_adaptation_epochs=str(adapt_epochs))
    save_file(model.state_dict(), checkpoint, metadata=metadata)


class LayoutViewModel:
    def __init__(self, checkpoint, prior):
        with safe_open(checkpoint, framework="pt") as archive:
            self.metadata = archive.metadata()
        if int(self.metadata["train_count"]) != prior.train_count or self.metadata["test_sha256"] != prior.test_sha256:
            raise ValueError("The layout view model and spatial prior cover different data")
        self.model = network(int(self.metadata["input_width"]))
        self.model.load_state_dict(load_file(checkpoint))
        self.model.eval()

    def predict(self, request, *, ensemble=False):
        _, frame, grid, spaces, types, features, _ = describe(request)
        context = layout_context(request, spaces, frame)
        coarse = np.repeat(contains_xy(grid, COARSE_X, COARSE_Y)[None, :, :], len(spaces), axis=0)
        views = ORIENTATIONS if ensemble else ORIENTATIONS[:1]
        samples = [encode(types, swap_dimensions(features) if view[0] else features, context, orient_mask(coarse, view))
                   for view in views]
        with torch.inference_mode():
            mask_logits, center_logits = self.model(torch.from_numpy(np.concatenate(samples))).split((MASK_CELLS, CENTER_CELLS), dim=1)
            mask_views = mask_logits.sigmoid().numpy().reshape(len(views), len(spaces), RESOLUTION, RESOLUTION)
            center_views = center_logits.softmax(dim=1).numpy().reshape(len(views), len(spaces), CENTER_SIZE, CENTER_SIZE)
        if ensemble:
            # Retain half of the native prediction, then invert each alternate view before averaging.
            inverses = [(swap, flip_y, flip_x) if swap else (swap, flip_x, flip_y) for swap, flip_x, flip_y in views[1:]]
            masks = 0.5 * (mask_views[0] + np.mean([orient_mask(mask, view) for mask, view in zip(mask_views[1:], inverses, strict=True)], axis=0))
            center_grid = 0.5 * (center_views[0] + np.mean([orient_mask(center, view) for center, view in zip(center_views[1:], inverses, strict=True)], axis=0))
        else:
            masks, center_grid = mask_views[0], center_views[0]
        center_weights, center_indices = torch.from_numpy(center_grid.reshape(-1, CENTER_CELLS)).topk(24, dim=1)
        centers = [(CENTER_POINTS[indices], weights / weights.sum())
                   for indices, weights in zip(center_indices.numpy(), center_weights.numpy(), strict=True)]
        return masks, centers


def mix_learned_view(request, geometry, learned, room_weight, entrance_weight, *, room_center_weight=None):
    envelope, frame, grid, spaces, masks, neighbors = geometry
    learned_masks, learned_centers = learned
    room_count = len(request["rooms"])
    mixed_masks, mixed_neighbors = [], []
    for index, ((points, weights), (new_points, new_weights)) in enumerate(zip(neighbors, learned_centers, strict=True)):
        weight = room_weight if index < room_count else entrance_weight
        mixed_masks.append((1 - weight) * masks[index] + weight * learned_masks[index])
        center_weight = room_center_weight if index < room_count and room_center_weight is not None else weight
        if center_weight:
            mixed_neighbors.append((np.concatenate((points, new_points)),
                                    np.concatenate(((1 - center_weight) * weights, center_weight * new_weights))))
        else:
            mixed_neighbors.append((points, weights))
    return envelope, frame, grid, spaces, np.stack(mixed_masks), mixed_neighbors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prior", type=Path, required=True)
    parser.add_argument("--variants", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--epochs", type=int, default=8)
    parser.add_argument("--transfer-training", type=Path)
    parser.add_argument("--initial-weights", type=Path)
    parser.add_argument("--adapt-epochs", type=int, default=0)
    args = parser.parse_args()
    if args.epochs < 1 or args.adapt_epochs < 0 or (args.adapt_epochs and not args.transfer_training):
        parser.error("Use at least one training epoch and add transfer data before requesting adaptation epochs")
    fit(args.prior, args.variants, args.output, args.epochs, transfer_path=args.transfer_training,
        initial_weights=args.initial_weights, adapt_epochs=args.adapt_epochs)


if __name__ == "__main__":
    main()
