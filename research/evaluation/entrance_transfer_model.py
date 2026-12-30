"""Fine-tune entrance ranking on door polygons and facade segments."""

import argparse
import time
from pathlib import Path
from zipfile import is_zipfile

import numpy as np
import torch
from safetensors import safe_open
from safetensors.torch import load_file, save_file
from torch.nn import functional as F

from entrance_ranker import EntranceRanker, rank_model
from entrance_transfer_data import resplan_samples, rplan_samples
from room_gap_model import alternate_rows
from spatial_layout_prior import training_records


def collect_resplan(args, rng):
    records, checksum = [], None
    count = 0
    for request, reference, checksum in training_records(args.primary_bundle, args.sft_dir / "train.jsonl"):
        records.extend(resplan_samples(request, reference, rng))
        count += 1
        if count % 2048 == 0:
            print(f"Prepared entrance candidates for {count} ResPlan layouts", flush=True)
    for request, reference in alternate_rows(args.variant_bundle, args.sft_dir):
        records.extend(resplan_samples(request, reference, rng))
        count += 1
    return records, count, checksum


def collect_rplan(path, checksum, rng):
    with np.load(path, allow_pickle=False) as dataset:
        if str(dataset["test_sha256"]) != checksum:
            raise ValueError("Entrance data used a different fixed holdout")
        count, source_hash = int(dataset["rplan_layouts"]), str(dataset["rplan_training_ids_sha256"])
        arrays = [dataset[name] for name in ("coordinates", "offsets", "frames", "sizes", "contexts", "lines")]
        annotations = len(arrays[-1])
    records = []
    for sample in rplan_samples(*arrays, rng):
        records.append(sample)
        if len(records) % 5000 == 0:
            print(f"Prepared {len(records)} RPLAN facade segments", flush=True)
    return records, count, annotations, source_hash


def fit(args):
    torch.set_num_threads(3)
    torch.manual_seed(944)
    rng = np.random.default_rng(944)
    resplan, resplan_layouts, checksum = collect_resplan(args, rng)
    print(f"Prepared {len(resplan)} ResPlan door polygons from {resplan_layouts} layouts", flush=True)
    if args.wait_for_rplan and not is_zipfile(args.rplan):
        print("Waiting for the RPLAN facade annotations", flush=True)
        deadline = time.monotonic() + args.wait_for_rplan
        while not is_zipfile(args.rplan) and time.monotonic() < deadline:
            time.sleep(2)
    external, rplan_layouts, rplan_annotations, source_hash = collect_rplan(args.rplan, checksum, rng)
    print(f"Prepared {len(external)} of {rplan_annotations} RPLAN facade annotations", flush=True)
    target_count, external_count = len(resplan), len(external)
    if not target_count or not external_count:
        raise ValueError("Both sources must contribute training entrance labels")
    features = torch.from_numpy(np.stack([record[0] for record in resplan + external]))
    targets = torch.from_numpy(np.stack([record[1] for record in resplan + external]))
    valid = torch.from_numpy(np.stack([record[2] for record in resplan + external]))
    del resplan, external

    model = rank_model(features.shape[-1])
    old = load_file(args.initial_entrance)
    first = old["0.weight"]
    old["0.weight"] = F.pad(first, (0, 1))
    model.load_state_dict(old)
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.00065, weight_decay=0.005)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, 8, eta_min=0.00012)
    for epoch in range(8):
        ceiling = target_count if epoch >= 5 else len(targets)
        running = 0.0
        for batch in torch.randperm(ceiling).split(96):
            active = valid[batch]
            expected = targets[batch]
            logits = model(features[batch]).squeeze(-1)
            bce = (F.binary_cross_entropy_with_logits(logits, expected, reduction="none") * (1 + 2 * expected) * active).sum(dim=1)
            bce = bce / active.sum(dim=1)
            target_order = expected.pow(0.65)
            target_order = target_order / target_order.sum(dim=1, keepdim=True).clamp_min(1e-30)
            order = -(F.log_softmax(logits.masked_fill(~active, -1e4), dim=1) * target_order).sum(dim=1)
            domain_weight = torch.where(batch < target_count, 1.0, 0.45)
            loss = ((bce + 0.32 * order) * domain_weight).sum() / domain_weight.sum()
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            optimizer.step()
            running += float(loss.detach()) * len(batch)
        schedule.step()
        print(f"Entrance epoch {epoch + 1}/8, {'ResPlan' if epoch >= 5 else 'mixed'} loss {running / ceiling:.4f}", flush=True)
    save_file(model.state_dict(), args.output, metadata={"input_width": str(features.shape[-1]), "resplan_layouts": str(resplan_layouts),
              "rplan_layouts": str(rplan_layouts), "resplan_entrances": str(target_count), "rplan_entrances": str(external_count),
              "rplan_training_ids_sha256": source_hash, "test_sha256": checksum})


class EntranceTransferModel:
    def __init__(self, checkpoint):
        with safe_open(checkpoint, framework="pt") as archive:
            self.metadata = archive.metadata()
        self.model = rank_model(int(self.metadata["input_width"]))
        self.model.load_state_dict(load_file(checkpoint))
        self.model.eval()

    def scores(self, features):
        with torch.inference_mode():
            inputs = F.pad(torch.from_numpy(features), (0, 1))
            return self.model(inputs).squeeze(-1).sigmoid().numpy()


class BlendedEntranceRanker(EntranceRanker):
    def __init__(self, previous, prior, transfer, weight):
        super().__init__(previous, prior)
        self.transfer = transfer
        self.weight = weight

    def candidate_scores(self, features):
        old = super().candidate_scores(features)
        return (1 - self.weight) * old + self.weight * self.transfer.scores(features)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("sft-dir", "variant-bundle", "rplan", "initial-entrance", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--primary-bundle", action="append", type=Path, required=True)
    parser.add_argument("--wait-for-rplan", type=int, default=0)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new output checkpoint")
    fit(args)


if __name__ == "__main__":
    main()
