"""Fit a placement correction conditioned on the requested room connection graph."""

import argparse
import json
import sys
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import torch
from safetensors import safe_open
from safetensors.torch import load_file, save_file
from scipy.io import loadmat
from shapely import contains_xy
from torch import nn
from torch.nn import functional as F

from layout_template_prior import ORIENTATIONS
from layout_view_model import (CENTER_CELLS, CENTER_POINTS, MASK_CELLS, LayoutViewModel, center_loss, encode, network, transform_batch)
from spatial_layout_prior import COARSE_X, COARSE_Y, RESOLUTION, LayoutPrior, describe, layout_context, training_records


EDGE_WEIGHTS = {"direct": 1.0, "via_door": 0.85, "adjacency": 0.55, "via_window": 0.35}


def graph(request):
    spaces = request["rooms"] + request["entrances"]
    position = {room["id"]: index for index, room in enumerate(spaces)}
    adjacency = np.zeros((len(spaces), len(spaces)), dtype=np.float32)
    for edge in request["connections"]:
        first, second = position.get(edge["from"]), position.get(edge["to"])
        if first is not None and second is not None and first != second:
            weight = EDGE_WEIGHTS.get(edge["type"], 0.45)
            adjacency[first, second] = adjacency[second, first] = max(weight, adjacency[first, second])
    return adjacency


class GraphCorrection(nn.Module):
    def __init__(self, input_width, baseline):
        super().__init__()
        self.baseline = baseline.requires_grad_(False).eval()
        self.input = nn.Sequential(nn.Linear(input_width, 144), nn.LayerNorm(144), nn.GELU())
        self.connect = nn.Sequential(nn.Linear(3 * 144, 144), nn.LayerNorm(144), nn.GELU(), nn.Dropout(0.10))
        self.decode = nn.Sequential(nn.Linear(3 * 144, 192), nn.GELU(), nn.Dropout(0.10), nn.Linear(192, MASK_CELLS + CENTER_CELLS))
        nn.init.zeros_(self.decode[-1].weight)
        nn.init.zeros_(self.decode[-1].bias)

    def forward(self, inputs, adjacency, valid):
        self.baseline.eval()
        with torch.no_grad():
            baseline = self.baseline(inputs[valid])
        degree = adjacency.sum(dim=-1, keepdim=True).clamp(min=1)
        edges = adjacency / degree
        count = valid.sum(dim=1, keepdim=True).clamp(min=1)

        def pool(nodes):
            plan = (nodes * valid[..., None]).sum(dim=1, keepdim=True) / count[..., None]
            return torch.cat((nodes, edges @ nodes, plan.expand_as(nodes)), dim=-1)

        nodes = self.input(inputs)
        connected = nodes + self.connect(pool(nodes))
        return baseline + self.decode(pool(connected)[valid])


def checked_graphs(requests, types, offsets):
    matrices = []
    for index, request in enumerate(requests):
        start, end = offsets[index:index + 2]
        kinds = [room["type"] for room in request["rooms"] + request["entrances"]]
        if kinds != types[start:end].tolist():
            raise ValueError(f"Room order differs from the audited arrays at training layout {index}")
        matrices.append(graph(request))
    if len(matrices) != len(offsets) - 1:
        raise ValueError("Some training graphs are absent from the source")
    return matrices


def alternate_requests(bundle, source):
    with ZipFile(bundle) as archive:
        ids = [json.loads(line)["plan_id"] for line in archive.read("training-views.jsonl").splitlines()]
    pending = set(ids)
    requests = {}
    for split in ("train", "augmented"):
        with (source / f"{split}.jsonl").open(encoding="utf-8") as stream:
            for row in map(json.loads, stream):
                identity = row["plan_id"]
                if identity in pending and row["family_split"] == "train":
                    pending.remove(identity)
                    requests[identity] = json.loads(row["prompt"][-1]["content"])
    if pending:
        raise ValueError("An alternate training identity could not be resolved")
    return (requests[identity] for identity in ids)


def rplan_requests(bundle, source):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "training"))
    from prepare_rplan_transfer import geometry_payload

    with ZipFile(bundle) as archive:
        ids = [json.loads(line)["plan_id"] for line in archive.read("rplan-training-ids.jsonl").splitlines()]
    plans = {str(entry["name"]): entry for entry in loadmat(source, variable_names=("data",), simplify_cells=True)["data"]}
    return (geometry_payload(plans[identity])[0] for identity in ids)


def variant_block(path, requests, checksum):
    with np.load(path, allow_pickle=False) as block:
        if str(block["test_sha256"]) != checksum:
            raise ValueError("Training views must share the fixed holdout")
        types, offsets = block["types"], block["offsets"]
        graphs = checked_graphs(requests, types, offsets)
        return ((types, block["features"], block["contexts"], block["centered_envelopes"], block["points"], block["masks"], offsets),
                graphs, str(block["variant_sha256"]))


def batches(counts, max_index, rng):
    groups = np.digitize(counts[:max_index], (9, 13, 19, 28))
    shuffled = []
    for group in np.unique(groups):
        indices = rng.permutation(np.flatnonzero(groups == group))
        limit = max(8, 720 // int(counts[indices].max()))
        shuffled.extend(indices[start:start + limit] for start in range(0, len(indices), limit))
    return [shuffled[index] for index in rng.permutation(len(shuffled))]


def sample_batch(ids, counts, starts, types, features, contexts, envelopes, points, masks, graphs, rng):
    lengths = counts[ids]
    valid = np.arange(lengths.max())[None, :] < lengths[:, None]
    rows = (starts[ids, None] + np.arange(valid.shape[1]))[valid]
    views = np.where(rng.random(len(ids)) < 0.38, rng.integers(1, len(ORIENTATIONS), size=len(ids)), 0)
    batch_features, batch_envelopes = features[rows], np.repeat(envelopes[ids], lengths, axis=0)
    batch_points, batch_masks = points[rows], masks[rows]
    transform_batch(np.repeat(views, lengths), batch_features, batch_envelopes, batch_points, batch_masks)
    samples = encode(types[rows], batch_features, contexts[rows], batch_envelopes)
    padded = np.zeros((*valid.shape, samples.shape[1]), dtype=np.float32)
    padded[valid] = samples
    adjacency = np.zeros((len(ids), valid.shape[1], valid.shape[1]), dtype=np.float32)
    for index, (identity, count) in enumerate(zip(ids, lengths, strict=True)):
        adjacency[index, :count, :count] = graphs[identity]
    return tuple(torch.from_numpy(value) for value in (padded, adjacency, valid, batch_masks.reshape(-1, MASK_CELLS), batch_points))


def fit(args):
    torch.set_num_threads(3)
    torch.manual_seed(846)
    rng = np.random.default_rng(846)
    prior = LayoutPrior(args.prior)
    source = args.sft_dir
    primary_requests = (request for request, _, _ in training_records(args.primary_bundle, source / "train.jsonl"))
    graphs = checked_graphs(primary_requests, prior.types, prior.offsets)
    print(f"Loaded {len(graphs)} ResPlan connection graphs", flush=True)
    primary = (prior.types, prior.features, prior.contexts, prior.centered_envelopes, prior.points, prior.masks, prior.offsets)
    alternate, additional, alt_hash = variant_block(args.variants, alternate_requests(args.variant_bundle, source), prior.test_sha256)
    graphs.extend(additional)
    target_count = len(graphs)
    transfer, additional, rplan_hash = variant_block(args.rplan, rplan_requests(args.bundle, args.rplan_train), prior.test_sha256)
    graphs.extend(additional)
    print(f"Loaded {target_count} ResPlan and {len(additional)} RPLAN connection graphs", flush=True)
    blocks = (primary, alternate, transfer)
    types, features, contexts, envelopes, points, masks = [np.concatenate([block[index] for block in blocks]) for index in range(6)]
    counts = np.concatenate([np.diff(block[6]) for block in blocks])
    starts = np.r_[0, np.cumsum(counts[:-1])]
    points = points.astype(np.float32)
    width = encode(types[:1], features[:1], contexts[:1], envelopes[:1]).shape[1]
    original = LayoutViewModel(args.placement_weights, prior)
    if original.metadata["variant_sha256"] != alt_hash:
        raise ValueError("The baseline checkpoint used a different ResPlan variant set")
    model = GraphCorrection(width, original.model)
    optimizer = torch.optim.AdamW([parameter for parameter in model.parameters() if parameter.requires_grad], lr=0.0007, weight_decay=0.01)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, args.epochs, eta_min=0.00014)
    for epoch in range(args.epochs):
        total_loss = 0.0
        total_nodes = 0
        last = epoch == args.epochs - 1
        for ids in batches(counts, target_count if last else len(graphs), rng):
            inputs, edges, valid, expected_masks, expected_points = sample_batch(ids, counts, starts, types, features, contexts,
                                                                                envelopes, points, masks, graphs, rng)
            mask_logits, center_logits = model(inputs, edges, valid).split((MASK_CELLS, CENTER_CELLS), dim=1)
            expected_masks = expected_masks.float()
            probability = mask_logits.sigmoid()
            dice = 1 - (2 * (probability * expected_masks).sum(dim=1) + 1) / (probability.sum(dim=1) + expected_masks.sum(dim=1) + 1)
            mask_error = F.binary_cross_entropy_with_logits(mask_logits, expected_masks, reduction="none").mean(dim=1) + 0.4 * dice
            weights = torch.from_numpy(np.repeat(np.where(ids < target_count, 1.0, 0.40), counts[ids]).astype(np.float32))
            location_error = center_loss(center_logits, expected_points, reduction="none")
            loss = ((mask_error + 0.22 * location_error) * weights).sum() / weights.sum()
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            optimizer.step()
            total_loss += float(loss.detach()) * len(weights)
            total_nodes += len(weights)
        schedule.step()
        print(f"Graph epoch {epoch + 1}/{args.epochs}, {'ResPlan' if last else 'mixed'} loss {total_loss / total_nodes:.4f}", flush=True)
    save_file(model.state_dict(), args.output, metadata={"input_width": str(width), "resplan_layouts": str(target_count),
              "rplan_layouts": str(len(additional)), "rplan_training_ids_sha256": rplan_hash, "test_sha256": prior.test_sha256,
              "training_spaces": str(len(types)), "epochs": str(args.epochs)})


class RoomGraphModel:
    def __init__(self, checkpoint):
        with safe_open(checkpoint, framework="pt") as file:
            self.metadata = file.metadata()
        width = int(self.metadata["input_width"])
        self.model = GraphCorrection(width, network(width))
        self.model.load_state_dict(load_file(checkpoint))
        self.model.eval()

    def predict(self, request):
        _, frame, grid, spaces, types, features, _ = describe(request)
        contexts = layout_context(request, spaces, frame)
        envelope = np.broadcast_to(contains_xy(grid, COARSE_X, COARSE_Y), (len(spaces), *COARSE_X.shape))
        inputs = torch.from_numpy(encode(types, features, contexts, envelope))[None]
        edges = torch.from_numpy(graph(request))[None]
        valid = torch.ones((1, len(spaces)), dtype=torch.bool)
        with torch.inference_mode():
            occupancy, placement = self.model(inputs, edges, valid).split((MASK_CELLS, CENTER_CELLS), dim=1)
            masks = occupancy.sigmoid().numpy().reshape(-1, RESOLUTION, RESOLUTION)
            weights, points = placement.softmax(dim=1).topk(24, dim=1)
        centers = [(CENTER_POINTS[indices], values / values.sum()) for indices, values in zip(points.numpy(), weights.numpy(), strict=True)]
        return masks, centers


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("prior", "variants", "rplan", "bundle", "variant-bundle", "rplan-train", "sft-dir", "placement-weights", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--primary-bundle", type=Path, action="append", required=True)
    parser.add_argument("--epochs", type=int, default=4)
    args = parser.parse_args()
    if args.output.exists() or args.epochs < 2:
        parser.error("Use a new output path and at least two epochs")
    fit(args)


if __name__ == "__main__":
    main()
