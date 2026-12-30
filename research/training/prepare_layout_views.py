"""Prepare additional training views and new holdouts for the layout model."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np
from shapely import contains_xy
from shapely.errors import GEOSException

from prepare_geometry_expansion import encode, held_families, sample_holdout
from placement_data import placement_targets, reference_spaces, to_grid
from spatial_layout_prior import COARSE_X, COARSE_Y, X, Y, describe, layout_context


def collect_primary(bundles):
    primary = {}
    reserved = set()
    fixed_test = None
    for path in bundles:
        with ZipFile(path) as archive:
            raw_test = archive.read("test.jsonl")
            if fixed_test is not None and raw_test != fixed_test:
                raise ValueError(f"Fixed holdout differs in {path}")
            fixed_test = raw_test
            for name in ("test.jsonl", "validation-layouts.jsonl", "calibration-layouts.jsonl", "audit-layouts.jsonl"):
                reserved.update(held_families(archive, name))
            for row in map(json.loads, archive.read("train.jsonl").splitlines()):
                if row.get("replayed_family"):
                    continue
                if row["family_id"] in primary:
                    raise ValueError(f"Duplicate primary family in {path}")
                primary[row["family_id"]] = row["plan_id"]
    if reserved.intersection(primary):
        raise ValueError("An existing holdout family is in the training corpus")
    return primary, reserved, fixed_test


def layout_arrays(row):
    request = json.loads(row["prompt"][-1]["content"])
    reference = json.loads(row["completion"][0]["content"])
    _, frame, grid, spaces, types, features, _ = describe(request)
    targets = np.asarray(placement_targets(request, reference), dtype=np.uint8)
    masks = np.stack([contains_xy(to_grid(geometry, frame), X, Y)
                      for _, _, geometry in reference_spaces(request, reference)])
    context = layout_context(request, spaces, frame)
    coarse = contains_xy(grid, COARSE_X, COARSE_Y)
    return np.asarray(types), features, context, coarse, targets, masks


def collect_variants(sft_dir, primary):
    candidates = []
    for name in ("train", "augmented"):
        with (sft_dir / f"{name}.jsonl").open(encoding="utf-8") as source:
            for row in map(json.loads, source):
                family = row["family_id"]
                if row["split"] != name:
                    raise ValueError(f"Unexpected source split in {name}.jsonl")
                if row["family_split"] == "train" and family in primary and row["plan_id"] != primary[family]:
                    candidates.append(row)

    families = {row["family_id"] for row in candidates}
    seen = {family: set() for family in families}

    def fingerprint(arrays):
        types, features, context, coarse, points, masks = arrays
        return (types.tobytes(), np.round(features, 4).tobytes(), np.round(context, 4).tobytes(),
                np.packbits(coarse).tobytes(), points.tobytes(), np.packbits(masks).tobytes())

    with (sft_dir / "train.jsonl").open(encoding="utf-8") as source:
        for row in map(json.loads, source):
            family = row["family_id"]
            if family in seen and row["plan_id"] == primary[family]:
                seen[family].add(fingerprint(layout_arrays(row)))

    records, used = [], []
    for row in candidates:
        try:
            arrays = layout_arrays(row)
        except (ValueError, GEOSException):
            continue
        key = fingerprint(arrays)
        family = row["family_id"]
        if key in seen[family]:
            continue
        seen[family].add(key)
        used.append({key: row[key] for key in ("plan_id", "family_id", "split")})
        records.append(arrays)
    return used, records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sft-dir", type=Path, required=True)
    parser.add_argument("--primary-bundle", type=Path, action="append", required=True)
    parser.add_argument("--previous-report", type=Path, action="append", default=[])
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--variant-arrays", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists() or args.variant_arrays.exists():
        raise FileExistsError("Choose new output paths for the data bundle and variant arrays")

    primary, reserved, fixed_test = collect_primary(args.primary_bundle)
    previous_test_ids = set()
    for path in args.previous_report:
        with ZipFile(path) as archive:
            report = json.loads(archive.read("summary.json"))
        previous_test_ids.update(plan["plan_id"] for plan in report["fresh_audit_plans"])
    with (args.sft_dir / "test.jsonl").open(encoding="utf-8") as source:
        prior_audit = {row["plan_id"]: row["family_id"] for row in map(json.loads, source)
                       if row["plan_id"] in previous_test_ids}
    if set(prior_audit) != previous_test_ids:
        raise ValueError("Some earlier audit plans are missing from the test split")
    excluded = set(primary) | reserved | set(prior_audit.values())

    used, records = collect_variants(args.sft_dir, primary)
    if not records:
        raise ValueError("No additional training views passed the audit")
    types, features, contexts, envelopes, points, masks = zip(*records, strict=True)
    counts = [len(item) for item in types]
    variant_rows = encode(used)
    variant_sha256 = hashlib.sha256(variant_rows).hexdigest()
    test_sha256 = hashlib.sha256(fixed_test).hexdigest()
    with args.variant_arrays.open("xb") as output:
        np.savez_compressed(output, types=np.concatenate(types), features=np.concatenate(features),
                            contexts=np.concatenate(contexts), centered_envelopes=np.stack(envelopes),
                            points=np.concatenate(points), masks=np.concatenate(masks),
                            offsets=np.r_[0, np.cumsum(counts)], variant_sha256=variant_sha256,
                            test_sha256=test_sha256)

    calibration = sample_holdout(args.sft_dir / "validation.jsonl", "val", excluded, 144, 712)
    audit = sample_holdout(args.sft_dir / "test.jsonl", "test", excluded | {row["family_id"] for row in calibration}, 64, 713)
    calibration_bytes, audit_bytes = encode(calibration), encode(audit)
    manifest = {"source": "ResPlan", "geometry_training_families": len(primary),
                "additional_source_views": len(used), "additional_source_views_by_split": dict(Counter(row["split"] for row in used)),
                "additional_view_families": len({row["family_id"] for row in used}), "additional_spaces": sum(counts),
                "variant_sha256": variant_sha256, "test_count": len(fixed_test.splitlines()), "test_sha256": test_sha256,
                "calibration_count": len(calibration), "calibration_sha256": hashlib.sha256(calibration_bytes).hexdigest(),
                "audit_count": len(audit), "audit_sha256": hashlib.sha256(audit_bytes).hexdigest()}
    with ZipFile(args.output, "x", ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", json.dumps(manifest, indent=2) + "\n")
        archive.writestr("training-views.jsonl", variant_rows)
        archive.writestr("test.jsonl", fixed_test)
        archive.writestr("calibration-layouts.jsonl", calibration_bytes)
        archive.writestr("audit-layouts.jsonl", audit_bytes)
        archive.write(Path(__file__).resolve().parents[2] / "dataset/ResPlan/LICENSE", "ResPlan-LICENSE.txt")
    print(json.dumps(manifest, indent=2), flush=True)


if __name__ == "__main__":
    main()
