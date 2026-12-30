"""Build a supervised room-placement bundle with audited tokens and fixed holdouts."""

import argparse
import hashlib
import json
import random
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from shapely.errors import GEOSException
from transformers import AutoTokenizer

from package_smoke_run import RESEARCH_DIR, TRAINING_DIR, load_holdout, sample_split
from train_smoke import MODEL_ID, MODEL_REVISION


EVALUATION_DIR = RESEARCH_DIR / "evaluation"
sys.path.insert(0, str(EVALUATION_DIR))
from placement_data import GRID_REFLECTIONS, compact_json, placement_messages, placement_targets, reflect_grid_point


def convert_row(row, tokenizer, max_tokens, reflection=GRID_REFLECTIONS[0]):
    request = json.loads(row["prompt"][-1]["content"])
    reference = json.loads(row["completion"][0]["content"])
    prompt = placement_messages(request, reflection=reflection)
    targets = [reflect_grid_point(point, reflection) for point in placement_targets(request, reference)]
    completion = [{"role": "assistant", "content": compact_json(targets)}]
    prompt_text = tokenizer.apply_chat_template(prompt, tokenize=False, add_generation_prompt=True)
    full_text = tokenizer.apply_chat_template(prompt + completion, tokenize=False)
    prompt_ids = tokenizer.encode(prompt_text, add_special_tokens=False, verbose=False)
    full_ids = tokenizer.encode(full_text, add_special_tokens=False, verbose=False)
    if not len(prompt_ids) < len(full_ids) <= max_tokens or full_ids[:len(prompt_ids)] != prompt_ids:
        raise ValueError(f"Plan {row['plan_id']} exceeds the placement token budget or has an invalid prompt boundary")
    return {**row, "prompt": prompt, "completion": completion,
            "token_count": {"prompt": len(prompt_ids), "completion": len(full_ids) - len(prompt_ids), "total": len(full_ids)}}


def audited_rows(candidates, count, tokenizer, max_tokens, reflect):
    rows, rejected = [], 0
    for line in candidates.values():
        reflection = GRID_REFLECTIONS[len(rows) % len(GRID_REFLECTIONS)] if reflect else GRID_REFLECTIONS[0]
        try:
            rows.append(convert_row(json.loads(line), tokenizer, max_tokens, reflection))
        except (ValueError, GEOSException):
            rejected += 1
        if len(rows) == count:
            break
    if len(rows) != count:
        raise ValueError(f"Only {len(rows)} of {count} requested rows could produce audited placement labels")
    return rows, rejected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sft-dir", type=Path, default=RESEARCH_DIR / "data/resplan/training/sft")
    parser.add_argument("--previous-bundle", type=Path, action="append", required=True)
    parser.add_argument("--holdout-bundle", type=Path, required=True)
    parser.add_argument("--tokenizer-dir", type=Path, required=True, help="Local audited Qwen tokenizer snapshot")
    parser.add_argument("--train-count", type=int, default=512)
    parser.add_argument("--replay-count", type=int, default=0, help="Include this many earlier training families in the requested total")
    parser.add_argument("--max-tokens", type=int, default=1408)
    parser.add_argument("--seed", type=int, default=45)
    parser.add_argument("--reflect-training", action="store_true", help="Balance training plans across the four grid reflections")
    parser.add_argument("--calibration-count", type=int, default=0, help="Sample additional validation families for choosing the layout workflow")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if (min(args.train_count, args.max_tokens) <= 0 or args.calibration_count < 0 or args.output.exists()
            or not 0 <= args.replay_count < args.train_count):
        parser.error("Use positive training and token counts, a nonnegative calibration count, and a new output ZIP")

    source = json.loads((args.sft_dir / "manifest.json").read_text(encoding="utf-8"))
    tokenizer = AutoTokenizer.from_pretrained(args.tokenizer_dir, local_files_only=True)
    checksum = hashlib.sha256(tokenizer.chat_template.encode()).hexdigest()
    if source["tokenizer"] != MODEL_ID or source["chat_template_sha256"] != checksum:
        raise ValueError("The local tokenizer differs from the audited Qwen template")

    previous, earlier_calibration = set(), set()
    for path in args.previous_bundle:
        with ZipFile(path) as archive, archive.open("train.jsonl") as lines:
            previous.update(json.loads(line)["family_id"] for line in lines)
            if "calibration-layouts.jsonl" in archive.namelist():
                earlier_calibration.update(load_holdout(archive, "calibration-layouts.jsonl", "val"))
    with ZipFile(args.holdout_bundle) as archive:
        validation = load_holdout(archive, "validation.jsonl", "val")
        test = load_holdout(archive, "test.jsonl", "test")
        test_bytes = archive.read("test.jsonl")
    if previous & (validation.keys() | test.keys()) or validation.keys() & test.keys():
        raise ValueError("A holdout family overlaps with training or another holdout")

    old_limit = source["length_statistics"]["train"]["total_tokens"]["max"]
    new_count = args.train_count - args.replay_count
    source_train = args.sft_dir / "train.jsonl"
    held_out = validation.keys() | test.keys() | earlier_calibration
    candidates = sample_split(source_train, "train", new_count * 2, old_limit, random.Random(args.seed),
                              previous | held_out, allow_shortfall=bool(args.replay_count))
    train, rejected = audited_rows(candidates, new_count, tokenizer, args.max_tokens, args.reflect_training)
    if args.replay_count:
        replay_candidates = sample_split(source_train, "train", args.replay_count * 2, old_limit,
                                         random.Random(args.seed + 2), held_out, included_families=previous, allow_shortfall=True)
        replay, rejected_replay = audited_rows(replay_candidates, args.replay_count, tokenizer, args.max_tokens, args.reflect_training)
        train.extend({**row, "replayed_family": True} for row in replay)
        rejected += rejected_replay
        random.Random(args.seed + 3).shuffle(train)
    validation_rows = [convert_row(json.loads(line), tokenizer, args.max_tokens) for line in validation.values()]
    calibration = []
    if args.calibration_count:
        candidates = sample_split(args.sft_dir / "validation.jsonl", "val", args.calibration_count * 2, old_limit,
                                  random.Random(args.seed + 1), previous | held_out)
        for line in candidates.values():
            try:
                convert_row(json.loads(line), tokenizer, args.max_tokens)
            except (ValueError, GEOSException):
                continue
            calibration.append(line)
            if len(calibration) == args.calibration_count:
                break
        if len(calibration) != args.calibration_count:
            raise ValueError(f"Only {len(calibration)} calibration plans passed the placement audit")
    for line in test.values():
        row = json.loads(line)
        placement_targets(json.loads(row["prompt"][-1]["content"]), json.loads(row["completion"][0]["content"]))

    manifest = {"source": "ResPlan by the ResPlan authors, https://github.com/m-agour/ResPlan",
                "schema_version": source["schema_version"], "training_target": "interior placement points on a 0–255 grid",
                "tokenizer": MODEL_ID, "base_model_revision": MODEL_REVISION, "chat_template_sha256": checksum,
                "seed": args.seed, "max_tokens": args.max_tokens, "train_count": len(train),
                "validation_count": len(validation_rows), "test_count": len(test),
                "excluded_previous_train_families": len(previous), "rejected_sampled_training_rows": rejected,
                "previous_bundles": [path.name for path in args.previous_bundle], "reused_holdout": args.holdout_bundle.name,
                "training_tokens": sum(row["token_count"]["total"] for row in train),
                "supervised_tokens": sum(row["token_count"]["completion"] for row in train),
                "test_sha256": hashlib.sha256(test_bytes).hexdigest()}
    if args.reflect_training:
        manifest["training_reflections"] = ["original", "horizontal", "vertical", "both axes"]
        manifest["validation_layout_sha256"] = hashlib.sha256("".join(validation.values()).encode()).hexdigest()
    if args.replay_count:
        manifest["new_train_families"] = new_count
        manifest["replayed_train_families"] = args.replay_count
    if calibration:
        calibration_bytes = "".join(calibration).encode("utf-8")
        manifest["calibration_count"] = len(calibration)
        manifest["calibration_sha256"] = hashlib.sha256(calibration_bytes).hexdigest()

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(args.output, "x", ZIP_DEFLATED) as archive:
        for filename in ("train_smoke.py", "run_colab_training.py", "requirements-cloud.txt"):
            archive.write(TRAINING_DIR / filename, filename)
        for filename in ("evaluate_layouts.py", "retest_polygons.py", "placement_data.py", "evaluate_placements.py"):
            archive.write(EVALUATION_DIR / filename, filename)
        archive.write(RESEARCH_DIR.parent / "dataset/ResPlan/LICENSE", "ResPlan-LICENSE.txt")
        archive.writestr("train.jsonl", "".join(compact_json(row) + "\n" for row in train))
        archive.writestr("validation.jsonl", "".join(compact_json(row) + "\n" for row in validation_rows))
        if args.reflect_training:
            for filename in ("continue_placement_run.py", "colab_adapter_io.py"):
                archive.write(TRAINING_DIR / filename, filename)
            archive.write(EVALUATION_DIR / "retest_placement_continuation.py", "retest_placement_continuation.py")
            archive.writestr("validation-layouts.jsonl", "".join(validation.values()))
        archive.writestr("test.jsonl", test_bytes)
        if calibration:
            archive.writestr("calibration-layouts.jsonl", calibration_bytes)
        archive.writestr("manifest.json", json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2))
    print(f"Saved {args.output}")


if __name__ == "__main__":
    main()
