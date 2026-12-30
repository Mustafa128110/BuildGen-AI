"""Create a fresh family-disjoint ResPlan split and train-only geometry arrays."""

import argparse
import hashlib
import json
import random
import sys
from collections import defaultdict
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np
from shapely import contains_xy
from shapely.errors import GEOSException

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evaluation"))
from placement_data import placement_targets, reference_spaces, to_grid
from spatial_layout_prior import COARSE_X, COARSE_Y, X, Y, describe, layout_context


def encode(rows):
    return "".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n" for row in rows).encode("utf-8")


def digest(content):
    return hashlib.sha256(content).hexdigest()


def read_rows(path):
    with path.open(encoding="utf-8") as stream:
        return list(map(json.loads, stream))


def choose_families(groups, target, seed, reserved=()):
    picked = set(reserved)
    count = sum(len(groups[family]) for family in picked)
    if count > target:
        raise ValueError("Required test families exceed the target split size")
    candidates = sorted(groups.keys() - picked)
    random.Random(seed).shuffle(candidates)
    for family in candidates:
        size = len(groups[family])
        if count + size <= target:
            count += size
            picked.add(family)
        if count == target:
            return picked
    if count == target:
        return picked
    raise ValueError(f"Whole-family selection reached {count} records, expected {target}")


def retag(row, split):
    return {**row, "previous_family_split": row["family_split"], "split": split, "family_split": split}


def extract(row):
    request = json.loads(row["prompt"][-1]["content"])
    reference = json.loads(row["completion"][0]["content"])
    _, frame, grid, spaces, types, features, coarse = describe(request)
    if not request["rooms"] or grid.is_empty:
        raise ValueError("The layout needs an envelope and at least one room")
    targets = np.asarray(placement_targets(request, reference), dtype=np.uint8)
    masks = np.stack([contains_xy(to_grid(geometry, frame), X, Y) for _, _, geometry in reference_spaces(request, reference)])
    return np.asarray(types), features, layout_context(request, spaces, frame), contains_xy(grid, COARSE_X, COARSE_Y), coarse, targets, masks


def audited_sample(rows, reserved, count, seed):
    eligible = [row for row in rows if row["family_id"] not in reserved]
    random.Random(seed).shuffle(eligible)
    selected, seen = [], set()
    for row in eligible:
        family = row["family_id"]
        if family in seen:
            continue
        try:
            extract(row)
        except (ValueError, GEOSException):
            continue
        seen.add(family)
        selected.append(row)
        if len(selected) == count:
            return selected
    raise ValueError(f"Only {len(selected)} audit plans passed geometry checks")


def pack_arrays(records):
    types, features, contexts, centered, envelopes, points, masks = zip(*(arrays for _, arrays in records), strict=True)
    sizes = np.array([len(room_types) for room_types in types])
    return {"types": np.concatenate(types), "features": np.concatenate(features), "contexts": np.concatenate(contexts),
            "centered_envelopes": np.stack(centered), "envelopes": np.repeat(np.stack(envelopes), sizes, axis=0),
            "points": np.concatenate(points), "masks": np.concatenate(masks), "offsets": np.r_[0, np.cumsum(sizes)]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("sft-dir", "fixed-test", "output", "training-arrays", "prior"):
        parser.add_argument(f"--{name}", required=True, type=Path)
    args = parser.parse_args()
    if any(path.exists() for path in (args.output, args.training_arrays, args.prior)):
        parser.error("Use new paths for the split, arrays, and prior")
    originals = sorted((row for name in ("train", "validation", "test") for row in read_rows(args.sft_dir / f"{name}.jsonl")),
                       key=lambda row: row["plan_id"])
    variants = read_rows(args.sft_dir / "augmented.jsonl")
    groups = defaultdict(list)
    for row in originals:
        groups[row["family_id"]].append(row)
    with ZipFile(args.fixed_test) as archive:
        original_test = archive.read("test.jsonl")
    previous_fixed = list(map(json.loads, original_test.splitlines()))
    by_id = {row["plan_id"]: row for row in originals}
    if any(by_id[row["plan_id"]]["family_id"] != row["family_id"] for row in previous_fixed):
        raise ValueError("The regression test belongs to a different family assignment")
    reserved = {row["family_id"] for row in previous_fixed}
    test_families = choose_families(groups, round(0.3 * len(originals)), 702026, reserved)
    train_groups = {family: members for family, members in groups.items() if family not in test_families}
    calibration_families = choose_families(train_groups, 160, 702027)
    fit_families = train_groups.keys() - calibration_families
    fit_original = [row for row in originals if row["family_id"] in fit_families]
    test = [retag(row, "test") for row in originals if row["family_id"] in test_families]
    calibration = [retag(row, "val") for row in originals if row["family_id"] in calibration_families]
    # The rendered audit is family-unique and comes from families that were
    # assigned to train in the previous split, outside older holdout audits.
    audit = audited_sample([row for row in test if row["previous_family_split"] == "train"], reserved, 96, 702028)
    train_variants = [row for row in variants if row["family_id"] in fit_families]
    split_identity = encode({"family_id": family, "partition": "test" if family in test_families else
                             "calibration" if family in calibration_families else "train"} for family in sorted(groups))
    test_bytes, calibration_bytes, audit_bytes = encode(test), encode(calibration), encode(audit)
    print(f"Allocated {len(originals) - len(test)} train-side and {len(test)} test originals by family", flush=True)

    records, first_by_family = [], {}
    source_views_used = 0
    for is_variant, rows in enumerate((fit_original, train_variants)):
        for row in rows:
            try:
                arrays = extract(row)
            except (ValueError, GEOSException):
                continue
            record = (row, arrays)
            records.append(record)
            if is_variant:
                source_views_used += 1
            else:
                first_by_family.setdefault(row["family_id"], record)
    original_used = len(records) - source_views_used
    manifest = {"source": "ResPlan", "seed": 702026, "original_records": len(originals), "source_augmented": len(variants),
                "train_side_originals": len(originals) - len(test), "test_originals": len(test), "train_side_families": len(train_groups),
                "test_families": len(test_families), "calibration_count": len(calibration), "calibration_families": len(calibration_families),
                "eligible_optimizer_originals": len(fit_original), "optimizer_originals": original_used, "optimizer_source_variants": source_views_used,
                "optimizer_layouts": len(records), "geometry_prior_families": len(first_by_family), "test_count": len(previous_fixed),
                "audit_count": len(audit), "test_sha256": digest(original_test), "full_test_sha256": digest(test_bytes),
                "calibration_sha256": digest(calibration_bytes), "audit_sha256": digest(audit_bytes), "split_sha256": digest(split_identity)}
    with args.training_arrays.open("xb") as out:
        np.savez_compressed(out, **pack_arrays(records), original_count=original_used, plan_ids=np.array([row["plan_id"] for row, _ in records]),
                            split_sha256=manifest["split_sha256"], test_sha256=manifest["test_sha256"], prior_count=len(first_by_family))
    with args.prior.open("xb") as out:
        np.savez_compressed(out, **pack_arrays(list(first_by_family.values())), train_count=len(first_by_family),
                            test_sha256=manifest["test_sha256"], split_sha256=manifest["split_sha256"])
    with ZipFile(args.output, "x", ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", json.dumps(manifest, indent=2) + "\n")
        archive.writestr("family-split.jsonl", split_identity)
        archive.writestr("train-ids.jsonl", encode({"plan_id": row["plan_id"], "family_id": row["family_id"],
                                                    "source_augmented": index >= original_used} for index, (row, _) in enumerate(records)))
        archive.writestr("calibration-layouts.jsonl", calibration_bytes)
        archive.writestr("test.jsonl", original_test)
        archive.writestr("full-test.jsonl", test_bytes)
        archive.writestr("audit-layouts.jsonl", audit_bytes)
        archive.write(Path(__file__).resolve().parents[2] / "dataset/ResPlan/LICENSE", "ResPlan-LICENSE.txt")
    print(json.dumps(manifest, indent=2), flush=True)


if __name__ == "__main__":
    main()
