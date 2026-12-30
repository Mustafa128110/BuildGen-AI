"""Fit perimeter ranking from entrance polygons on the clean training side."""

import argparse
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import torch
from safetensors.torch import save_file
from torch.nn import functional as F

from entrance_ranker import rank_model
from entrance_transfer_data import resplan_samples


def fit(args):
    torch.set_num_threads(2)
    torch.manual_seed(7031)
    rng = np.random.default_rng(7031)
    with ZipFile(args.bundle) as archive:
        info = json.loads(archive.read("manifest.json"))
        partition = {row["family_id"]: row["partition"] for row in map(json.loads, archive.read("family-split.jsonl").splitlines())}
        training_ids = {row["plan_id"]: row["family_id"] for row in map(json.loads, archive.read("train-ids.jsonl").splitlines())}
    if any(partition.get(family) != "train" for family in training_ids.values()):
        raise ValueError("An entrance training ID was assigned outside the optimizer split")
    records, seen = [], set()
    for split in ("train", "validation", "test", "augmented"):
        with (args.sft_dir / f"{split}.jsonl").open(encoding="utf-8") as source:
            for row in map(json.loads, source):
                identity = row["plan_id"]
                if identity not in training_ids:
                    continue
                if row["family_id"] != training_ids[identity] or identity in seen:
                    raise ValueError("An entrance training ID does not match the clean family split")
                seen.add(identity)
                request = json.loads(row["prompt"][-1]["content"])
                reference = json.loads(row["completion"][0]["content"])
                records.extend(resplan_samples(request, reference, rng))
                if len(seen) % 2048 == 0:
                    print(f"Prepared training-only entrance candidates for {len(seen)} layouts", flush=True)
    if seen != set(training_ids):
        raise ValueError("Some selected training plans are missing")

    samples, target, valid = (torch.from_numpy(np.stack(component)) for component in zip(*records, strict=True))
    samples = samples[:, :, :-1].contiguous()
    del records
    model = rank_model(samples.shape[-1])
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.0015, weight_decay=0.006)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, 8, eta_min=0.00015)
    for epoch in range(8):
        running = 0.0
        for batch in torch.randperm(len(samples)).split(96):
            active, expected = valid[batch], target[batch]
            logits = model(samples[batch]).squeeze(-1)
            bce = (F.binary_cross_entropy_with_logits(logits, expected, reduction="none") * (1 + 2 * expected) * active).sum(dim=1)
            order = expected.pow(0.65)
            order = order / order.sum(dim=1, keepdim=True).clamp_min(1e-30)
            ranking = -(F.log_softmax(logits.masked_fill(~active, -1e4), dim=1) * order).sum(dim=1)
            loss = (bce / active.sum(dim=1) + 0.32 * ranking).mean()
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            optimizer.step()
            running += float(loss.detach()) * len(batch)
        schedule.step()
        print(f"Clean entrance epoch {epoch + 1}/8, loss {running / len(samples):.4f}", flush=True)
    save_file(model.state_dict(), args.output, metadata={"input_width": str(samples.shape[-1]), "train_count": str(info["geometry_prior_families"]),
              "entrance_labels": str(len(samples)), "split_sha256": info["split_sha256"], "test_sha256": info["test_sha256"]})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("bundle", "sft-dir", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Use a new checkpoint path")
    fit(args)


if __name__ == "__main__":
    main()
