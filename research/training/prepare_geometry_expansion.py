"""Audit the remaining ResPlan families and package a new calibration and audit split."""

import argparse
import hashlib
import json
import random
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from shapely.errors import GEOSException

EVALUATION_DIR = Path(__file__).resolve().parents[1] / "evaluation"
sys.path.insert(0, str(EVALUATION_DIR))
from placement_data import placement_targets
from spatial_layout_prior import describe


def audit_row(row):
    request = json.loads(row["prompt"][-1]["content"])
    reference = json.loads(row["completion"][0]["content"])
    describe(request)
    placement_targets(request, reference)


def qualified_rows(path, expected_split, exclude):
    seen = set()
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            if row["split"] != expected_split or row["family_split"] != expected_split:
                raise ValueError(f"Unexpected split in {path}")
            family = row["family_id"]
            if family in exclude or family in seen:
                continue
            try:
                audit_row(row)
            except (ValueError, GEOSException):
                continue
            seen.add(family)
            yield row


def train_families(paths):
    families = set()
    for path in paths:
        with ZipFile(path) as archive, archive.open("train.jsonl") as rows:
            families.update(row["family_id"] for row in map(json.loads, rows) if not row.get("replayed_family"))
    return families


def held_families(archive, filename):
    if filename not in archive.namelist():
        return set()
    with archive.open(filename) as rows:
        return {row["family_id"] for row in map(json.loads, rows)}


def encode(rows):
    return "".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n" for row in rows).encode("utf-8")


def sample_holdout(path, split, excluded, count, seed):
    # Shuffle candidate identities before auditing to avoid auditing the entire holdout pool.
    with path.open(encoding="utf-8") as stream:
        by_family = {}
        for line in stream:
            row = json.loads(line)
            family = row["family_id"]
            if row["split"] != split or row["family_split"] != split:
                raise ValueError(f"Unexpected split in {path}")
            if family not in excluded:
                by_family.setdefault(family, row)
    keys = sorted(by_family)
    random.Random(seed).shuffle(keys)
    selected = []
    for family in keys:
        row = by_family[family]
        try:
            audit_row(row)
        except (ValueError, GEOSException):
            continue
        selected.append(row)
        if len(selected) == count:
            return selected
    raise ValueError(f"Only {len(selected)} {split} families passed the geometry audit")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sft-dir", type=Path, required=True)
    parser.add_argument("--geometry-bundle", action="append", type=Path, required=True)
    parser.add_argument("--older-adapter-bundle", action="append", type=Path, default=[])
    parser.add_argument("--holdout-bundle", type=Path, required=True)
    parser.add_argument("--previous-geometry-report", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    existing = train_families(args.geometry_bundle)
    seen_by_adapter = existing | train_families(args.older_adapter_bundle)
    with ZipFile(args.holdout_bundle) as archive:
        fixed = archive.read("test.jsonl")
        fixed_families = held_families(archive, "test.jsonl")
        earlier_calibration = held_families(archive, "calibration-layouts.jsonl") | held_families(archive, "validation-layouts.jsonl")
    for archive_path in args.geometry_bundle:
        with ZipFile(archive_path) as archive:
            earlier_calibration.update(held_families(archive, "calibration-layouts.jsonl"))
    with ZipFile(args.previous_geometry_report) as archive:
        recorded = json.loads(archive.read("summary.json"))
        previous_audit_ids = {plan["plan_id"] for plan in recorded["fresh_audit_plans"]}
    test_source = args.sft_dir / "test.jsonl"
    with test_source.open(encoding="utf-8") as stream:
        previous_audit = {row["family_id"] for row in map(json.loads, stream) if row["plan_id"] in previous_audit_ids}
    if len(previous_audit) != len(previous_audit_ids):
        raise ValueError("The preceding independent audit does not match the SFT export")

    reserved = fixed_families | earlier_calibration | previous_audit
    new = list(qualified_rows(args.sft_dir / "train.jsonl", "train", existing | reserved))
    if not new:
        raise ValueError("No unused training families passed the geometry audit")
    new_families = {row["family_id"] for row in new}
    excluded = reserved | existing | new_families
    calibration = encode(sample_holdout(args.sft_dir / "validation.jsonl", "val", excluded, 128, 642))
    audit = encode(sample_holdout(test_source, "test", excluded, 40, 643))
    manifest = {"train_count": len(new), "geometry_training_families": len(existing | new_families),
                "new_to_adapter_families": len(new_families - seen_by_adapter),
                "test_count": len(fixed_families), "test_sha256": hashlib.sha256(fixed).hexdigest(),
                "calibration_count": 128, "calibration_sha256": hashlib.sha256(calibration).hexdigest(),
                "audit_count": 40, "audit_sha256": hashlib.sha256(audit).hexdigest(),
                "source": "ResPlan"}
    ids = ({"plan_id": row["plan_id"], "family_id": row["family_id"]} for row in new)
    with ZipFile(args.output, "x", ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", json.dumps(manifest, indent=2) + "\n")
        archive.writestr("train.jsonl", encode(ids))
        archive.writestr("test.jsonl", fixed)
        archive.writestr("calibration-layouts.jsonl", calibration)
        archive.writestr("audit-layouts.jsonl", audit)
        archive.write(EVALUATION_DIR.parents[1] / "dataset/ResPlan/LICENSE", "ResPlan-LICENSE.txt")
    print(json.dumps(manifest, indent=2), flush=True)


if __name__ == "__main__":
    main()
