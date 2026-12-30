"""Learn room occupancy from the training masks and request geometry."""

import argparse
from pathlib import Path

import numpy as np
import torch
from safetensors import safe_open
from safetensors.torch import load_file, save_file
from torch import nn

from spatial_layout_prior import ROOM_TYPES, RESOLUTION, LayoutPrior, describe, layout_context


def model_inputs(types, features, contexts, envelopes):
    type_encoding = np.asarray(types)[:, None] == np.asarray(ROOM_TYPES)[None, :]
    return np.concatenate((features, contexts, 0.7 * type_encoding, 0.35 * envelopes), axis=1).astype(np.float32)


def mask_network(input_width):
    return nn.Sequential(nn.Linear(input_width, 320), nn.LayerNorm(320), nn.GELU(), nn.Dropout(0.10),
                         nn.Linear(320, 256), nn.GELU(), nn.Dropout(0.10), nn.Linear(256, RESOLUTION**2))


def fit(prior_path, output, epochs):
    prior = LayoutPrior(prior_path)
    if prior.contexts is None:
        raise ValueError("Use a spatial prior containing room programs and adjacency features")
    torch.set_num_threads(4)
    torch.manual_seed(48)
    inputs = torch.from_numpy(model_inputs(prior.types, prior.features, prior.contexts, prior.envelopes))
    targets = torch.from_numpy(prior.masks.reshape(len(inputs), RESOLUTION**2))
    model = mask_network(inputs.shape[1])
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.001, weight_decay=0.02)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, epochs, eta_min=0.00015)
    for epoch in range(epochs):
        total = 0.0
        for indices in torch.randperm(len(inputs)).split(512):
            logits = model(inputs[indices])
            labels = targets[indices].float()
            probabilities = logits.sigmoid()
            overlap = (probabilities * labels).sum(dim=1)
            dice = 1 - ((2 * overlap + 1) / (probabilities.sum(dim=1) + labels.sum(dim=1) + 1)).mean()
            loss = nn.functional.binary_cross_entropy_with_logits(logits, labels) + 0.4 * dice
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            optimizer.step()
            total += float(loss.detach()) * len(indices)
        schedule.step()
        print(f"Room mask epoch {epoch + 1}/{epochs}, loss {total / len(inputs):.4f}", flush=True)
    if output.exists():
        raise FileExistsError(output)
    save_file(model.state_dict(), output, metadata={"input_width": str(inputs.shape[1]), "train_count": str(prior.train_count),
                                                     "test_sha256": prior.test_sha256})


class RoomMaskModel:
    def __init__(self, checkpoint, prior):
        with safe_open(checkpoint, framework="pt") as archive:
            metadata = archive.metadata()
        if int(metadata["train_count"]) != prior.train_count or metadata["test_sha256"] != prior.test_sha256:
            raise ValueError("Room mask weights and the spatial prior used different training bundles")
        self.model = mask_network(int(metadata["input_width"]))
        self.model.load_state_dict(load_file(checkpoint))
        self.model.eval()

    def predict(self, request, prediction, weight):
        envelope, frame, grid, spaces, prior_masks, neighbors = prediction
        _, _, _, _, types, features, coarse = describe(request)
        context = layout_context(request, spaces, frame)
        inputs = model_inputs(types, features, context, np.repeat(coarse[None, :], len(spaces), axis=0))
        with torch.inference_mode():
            masks = self.model(torch.from_numpy(inputs)).sigmoid().numpy().reshape(-1, RESOLUTION, RESOLUTION)
        return envelope, frame, grid, spaces, (1 - weight) * prior_masks + weight * masks, neighbors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prior", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--epochs", type=int, default=14)
    args = parser.parse_args()
    if args.epochs < 1:
        parser.error("Use at least one training epoch")
    fit(args.prior, args.output, args.epochs)


if __name__ == "__main__":
    main()
