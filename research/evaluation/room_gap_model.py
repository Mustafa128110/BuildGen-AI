"""Learn normalized room-to-room gaps from the audited connection labels."""

import argparse
import json
import time
from pathlib import Path
from zipfile import ZipFile, is_zipfile

import numpy as np
import torch
from safetensors import safe_open
from safetensors.torch import load_file, save_file
from torch import nn

from room_connections import gap_features, training_examples
from spatial_layout_prior import training_records


def quantiles(raw):
    median, span = nn.functional.softplus(raw).unbind(dim=1)
    return torch.stack((median, median + span), dim=1)


def layers(columns):
    return nn.Sequential(nn.Linear(columns, 64), nn.LayerNorm(64), nn.GELU(), nn.Linear(64, 48), nn.GELU(), nn.Linear(48, 2))


def alternate_rows(bundle, source):
    with ZipFile(bundle) as archive:
        ids = [json.loads(line)["plan_id"] for line in archive.read("training-views.jsonl").splitlines()]
    pending = set(ids)
    rows = {}
    for split in ("train", "augmented"):
        with (source / f"{split}.jsonl").open(encoding="utf-8") as stream:
            for row in map(json.loads, stream):
                plan_id = row["plan_id"]
                if plan_id in pending and row["family_split"] == "train":
                    pending.remove(plan_id)
                    rows[plan_id] = json.loads(row["prompt"][-1]["content"]), json.loads(row["completion"][0]["content"])
    if pending or len(rows) != len(ids):
        raise ValueError("A ResPlan alternate training layout did not resolve uniquely")
    return (rows[plan_id] for plan_id in ids)


def fit(args):
    torch.set_num_threads(3)
    torch.manual_seed(904)
    source = args.sft_dir
    columns, gaps = [], []
    checksum = None
    for request, reference, checksum in training_records(args.primary_bundle, source / "train.jsonl"):
        sample, gap = training_examples(request, reference)
        columns.append(sample)
        gaps.append(gap)
    for request, reference in alternate_rows(args.variant_bundle, source):
        sample, gap = training_examples(request, reference)
        columns.append(sample)
        gaps.append(gap)
    resplan_count = len(columns)
    resplan_values, resplan_gaps = np.concatenate(columns), np.concatenate(gaps)
    print(f"ResPlan layouts {resplan_count}, room connections {len(resplan_gaps)}", flush=True)
    if args.wait_for_rplan and not is_zipfile(args.rplan):
        print("Waiting for audited RPLAN room connections", flush=True)
        deadline = time.monotonic() + args.wait_for_rplan
        while not is_zipfile(args.rplan) and time.monotonic() < deadline:
            time.sleep(2)
    with np.load(args.rplan, allow_pickle=False) as data:
        if str(data["test_sha256"]) != checksum:
            raise ValueError("RPLAN room connections use a different fixed test")
        external_values, external_gaps = data["columns"], data["gap_pct"]
        rplan_count = int(data["rplan_layouts"])
        rplan_ids = str(data["rplan_training_ids_sha256"])
    print(f"RPLAN layouts {rplan_count}, room connections {len(external_gaps)}", flush=True)
    values = torch.from_numpy(np.concatenate((resplan_values, external_values)))
    labels = torch.from_numpy(np.log1p(np.concatenate((resplan_gaps, external_gaps))))
    count = len(resplan_gaps)
    weights = torch.ones(len(labels))
    weights[count:] = 0.55
    tails = torch.tensor([0.5, 0.75])
    model = layers(values.shape[1])
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.002, weight_decay=0.007)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, 14, eta_min=0.0003)
    for epoch in range(14):
        examples = count if epoch >= 11 else len(values)
        total = 0.0
        for batch in torch.randperm(examples).split(2048):
            prediction = quantiles(model(values[batch]))
            residual = labels[batch, None] - prediction
            error = torch.maximum(tails * residual, (tails - 1) * residual).mean(dim=1)
            loss = (error * weights[batch]).mean()
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            optimizer.step()
            total += float(loss.detach()) * len(batch)
        schedule.step()
        if epoch in (0, 4, 8, 10, 13):
            print(f"Connection epoch {epoch + 1}/14, quantile loss {total / examples:.4f}", flush=True)
    model.eval()
    save_file(model.state_dict(), args.output, metadata={"columns": str(values.shape[1]), "rplan_layouts": str(rplan_count),
              "resplan_layouts": str(resplan_count), "connection_examples": str(len(values)), "resplan_connection_examples": str(count),
              "rplan_training_ids_sha256": rplan_ids, "test_sha256": checksum})


class RoomGapModel:
    def __init__(self, checkpoint):
        with safe_open(checkpoint, framework="pt") as archive:
            self.metadata = archive.metadata()
        self.model = layers(int(self.metadata["columns"]))
        self.model.load_state_dict(load_file(checkpoint))
        self.model.eval()

    def predict(self, request, edges):
        values = gap_features(request, edges, rplan=False)
        with torch.inference_mode():
            predicted = quantiles(self.model(torch.from_numpy(values))).expm1().clamp(0, 35).numpy()
        return predicted


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("sft-dir", "variant-bundle", "rplan", "output"):
        parser.add_argument(f"--{name}", required=True, type=Path)
    parser.add_argument("--primary-bundle", type=Path, action="append", required=True)
    parser.add_argument("--wait-for-rplan", type=int, default=0)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Use a new checkpoint path")
    fit(args)


if __name__ == "__main__":
    main()
