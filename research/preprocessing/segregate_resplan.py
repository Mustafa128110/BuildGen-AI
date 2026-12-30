"""Separate extracted ResPlan data into aligned input and output JSONL files.

Every source plan is retained. Existing conversion results are attached as
metadata, and rejected records are also exported to their own aligned files.
"""

import argparse
import json
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from extract_resplan import ROOT, RESEARCH_DATA_ROOT, load_split_map


def conversion_status(accepted_path):
    statuses = {}
    rejected_path = accepted_path.with_suffix(".rejected.jsonl")
    for path, status in ((accepted_path, "accepted"), (rejected_path, "rejected")):
        with path.open(encoding="utf-8") as file:
            for line in file:
                record = json.loads(line)
                plan_id = record["plan_id"]
                if plan_id in statuses:
                    raise ValueError(f"Duplicate plan in conversion results: {plan_id}")
                statuses[plan_id] = {
                    "split": record["split"],
                    "status": status,
                    "reason": record.get("reason") if status == "rejected" else None,
                }
    return statuses


def json_line(record):
    return json.dumps(record, allow_nan=False, separators=(",", ":")) + "\n"


def segregate(input_path, accepted_path, split_path, output_dir):
    expected_splits = load_split_map(split_path)
    statuses = conversion_status(accepted_path)
    for plan_id, status in statuses.items():
        if expected_splits.get(plan_id) != status["split"]:
            raise ValueError(f"Conversion split mismatch for plan {plan_id}")

    output_dir.mkdir(parents=True, exist_ok=True)
    names = ("inputs.jsonl", "outputs.jsonl", "rejected_inputs.jsonl", "rejected_outputs.jsonl")
    if input_path.resolve() in {(output_dir / name).resolve() for name in names}:
        raise ValueError("The output files cannot replace the extracted source")

    seen = set()
    counts = Counter()
    split_counts = Counter()
    status_counts_by_split = {}
    with TemporaryDirectory(dir=output_dir) as temporary:
        paths = [Path(temporary) / name for name in names]
        with (input_path.open(encoding="utf-8") as source,
              paths[0].open("w", encoding="utf-8", newline="\n") as inputs,
              paths[1].open("w", encoding="utf-8", newline="\n") as outputs,
              paths[2].open("w", encoding="utf-8", newline="\n") as rejected_inputs,
              paths[3].open("w", encoding="utf-8", newline="\n") as rejected_outputs):
            for line in source:
                record = json.loads(line)
                plan_id, split = record["plan_id"], record["split"]
                if plan_id in seen:
                    raise ValueError(f"Duplicate extracted plan: {plan_id}")
                if expected_splits.get(plan_id) != split:
                    raise ValueError(f"Extracted split mismatch for plan {plan_id}")
                seen.add(plan_id)

                conversion = statuses.get(plan_id, {"status": "not_attempted", "reason": None})
                status = conversion["status"]
                metadata = {
                    "plan_id": plan_id,
                    "split": split,
                    "conversion_status": status,
                    "rejection_reason": conversion["reason"],
                    "source": record["source"],
                }
                input_line = json_line({**metadata, "input": record["input"]})
                output_line = json_line({**metadata, "output": record["output"]})
                inputs.write(input_line)
                outputs.write(output_line)
                if status == "rejected":
                    rejected_inputs.write(input_line)
                    rejected_outputs.write(output_line)

                counts[status] += 1
                split_counts[split] += 1
                status_counts_by_split.setdefault(split, Counter())[status] += 1
                if len(seen) % 2000 == 0:
                    print(f"Segregated {len(seen)} plans", flush=True)

        missing = set(expected_splits) - seen
        if missing:
            raise ValueError(f"Missing {len(missing)} expected source plans; no incomplete output published")
        manifest = {
            "description": "Original extracted source data with conversion status; aligned by plan_id and line order.",
            "total_plans": len(seen),
            "split_counts": dict(split_counts),
            "conversion_status_counts": dict(counts),
            "conversion_status_by_split": {split: dict(status) for split, status in status_counts_by_split.items()},
            "files": {
                name: {"records": len(seen) if index < 2 else counts["rejected"], "bytes": path.stat().st_size}
                for index, (name, path) in enumerate(zip(names, paths))
            },
        }
        manifest_path = Path(temporary) / "manifest.json"
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        for name, path in zip(names, paths):
            path.replace(output_dir / name)
        manifest_path.replace(output_dir / "manifest.json")

    print(f"Segregated {len(seen)} plans: {dict(counts)}")
    print(f"Output directory: {output_dir}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=RESEARCH_DATA_ROOT / "extracted" / "all.jsonl")
    parser.add_argument("--conversion-results", type=Path, default=RESEARCH_DATA_ROOT / "training" / "buildgen" / "improved" / "train.jsonl")
    parser.add_argument("--splits", type=Path, default=ROOT / "split.json")
    parser.add_argument("--output-dir", type=Path, default=RESEARCH_DATA_ROOT / "segregated")
    args = parser.parse_args()
    segregate(args.input, args.conversion_results, args.splits, args.output_dir)


if __name__ == "__main__":
    main()
