"""Package a small sample of the existing ResPlan SFT splits for cloud training."""

import argparse
import json
import random
from pathlib import Path, PurePosixPath
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile


TRAINING_DIR = Path(__file__).resolve().parent
RESEARCH_DIR = TRAINING_DIR.parent


def sample_split(path, split, count, max_tokens, rng, excluded_families=(), *, included_families=None, allow_shortfall=False):
    eligible = {}
    with path.open(encoding="utf-8") as source:
        for line_number, line in enumerate(source, start=1):
            row = json.loads(line)
            if row["split"] != split or row["family_split"] != split:
                raise ValueError(f"{path}:{line_number} has an unexpected split assignment")
            lengths = row.get("token_count") or {}
            total = lengths.get("total")
            if type(total) is not int or total <= 0:
                raise ValueError(f"{path}:{line_number} needs a token audit to select complete examples")
            family = row["family_id"]
            if total <= max_tokens and family not in excluded_families and (included_families is None or family in included_families):
                eligible.setdefault(family, line)

    if len(eligible) < count and not allow_shortfall:
        raise ValueError(
            f"{path} has {len(eligible)} eligible families for {count} examples at {max_tokens} tokens. "
            "Reduce the example count or raise the token limit."
        )
    families = rng.sample(sorted(eligible), min(count, len(eligible)))
    return {family: eligible[family] for family in families}


def load_initial_adapter(path):
    with ZipFile(path) as archive:
        configs = [name for name in archive.namelist() if PurePosixPath(name).name == "adapter_config.json"]
        if len(configs) != 1:
            raise ValueError("The initial adapter ZIP must contain exactly one adapter_config.json")
        prefix = PurePosixPath(configs[0]).parent
        files = {
            f"initial-adapter/{name}": archive.read(str(prefix / name))
            for name in ("adapter_config.json", "adapter_model.safetensors", "metrics.json")
        }
    return files, json.loads(files["initial-adapter/metrics.json"])


def load_holdout(archive, filename, split):
    holdout = {}
    with archive.open(filename) as source:
        for line in source:
            row = json.loads(line)
            family = row["family_id"]
            if row["split"] != split or row["family_split"] != split or family in holdout:
                raise ValueError(f"Invalid or duplicate family in reused {filename}")
            holdout[family] = line.decode("utf-8")
    if not holdout:
        raise ValueError(f"The reused {filename} is empty")
    return holdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sft-dir", type=Path, default=RESEARCH_DIR / "data/resplan/training/sft")
    parser.add_argument("--output", type=Path, default=RESEARCH_DIR / "runs/buildgen-smoke.zip")
    parser.add_argument("--train-count", type=int, default=32)
    parser.add_argument("--validation-count", type=int, default=8)
    parser.add_argument("--test-count", type=int, default=0)
    parser.add_argument("--previous-bundle", type=Path, action="append", default=[],
                        help="Exclude training families from this earlier bundle. Repeat for each completed round.")
    parser.add_argument("--reuse-holdout", type=Path, help="Reuse the exact validation and test splits from this bundle")
    parser.add_argument("--initial-adapter-zip", type=Path, help="Continue training from the adapter in this result ZIP")
    parser.add_argument("--max-tokens", type=int, default=4096)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    if min(args.train_count, args.validation_count, args.max_tokens) < 1 or min(args.seed, args.test_count) < 0:
        parser.error("Train and validation counts and the token limit must be positive. Test count and seed are nonnegative.")
    if args.output.exists():
        parser.error(f"Output already exists. Choose a new path with --output: {args.output}")

    try:
        source_manifest = json.loads((args.sft_dir / "manifest.json").read_text(encoding="utf-8"))
        if (
            not source_manifest["tokenizer"]
            or not source_manifest["chat_template_sha256"]
            or source_manifest["tokenization_truncated"]
        ):
            raise ValueError("The source manifest needs a complete, untruncated token audit")
        previous_families = set()
        for previous_bundle in args.previous_bundle:
            with ZipFile(previous_bundle) as archive, archive.open("train.jsonl") as lines:
                previous_families.update(json.loads(line)["family_id"] for line in lines)
        rng = random.Random(args.seed)
        train = sample_split(args.sft_dir / "train.jsonl", "train", args.train_count, args.max_tokens, rng, previous_families)
        if args.reuse_holdout:
            with ZipFile(args.reuse_holdout) as archive:
                holdout_manifest = json.loads(archive.read("manifest.json"))
                for key in ("schema_version", "tokenizer", "chat_template_sha256"):
                    if holdout_manifest[key] != source_manifest[key]:
                        raise ValueError(f"Reused holdout has a different {key}")
                validation = load_holdout(archive, "validation.jsonl", "val")
                test = load_holdout(archive, "test.jsonl", "test") if holdout_manifest.get("test_count") else {}
            if any(json.loads(line)["token_count"]["total"] > args.max_tokens
                   for line in (*validation.values(), *test.values())):
                raise ValueError("The token limit is too low for the reused holdout")
        else:
            validation = sample_split(args.sft_dir / "validation.jsonl", "val", args.validation_count, args.max_tokens, rng)
            test = sample_split(args.sft_dir / "test.jsonl", "test", args.test_count, args.max_tokens, rng) if args.test_count else {}
        if len(train.keys() | validation.keys() | test.keys()) != len(train) + len(validation) + len(test):
            raise ValueError("A sampled family occurs in more than one split")
        if previous_families & (validation.keys() | test.keys()):
            raise ValueError("An evaluation family occurs in the previous training bundle")

        manifest = {
            "source": "ResPlan by the ResPlan authors, https://github.com/m-agour/ResPlan",
            "selection": "BuildGen SFT export, sampled from existing splits with one plan per family",
            "schema_version": source_manifest["schema_version"],
            "tokenizer": source_manifest["tokenizer"],
            "chat_template_sha256": source_manifest["chat_template_sha256"],
            "seed": args.seed,
            "max_tokens": args.max_tokens,
            "train_count": len(train),
            "validation_count": len(validation),
        }
        bundled_files = {
            "train_smoke.py": (TRAINING_DIR / "train_smoke.py").read_bytes(),
            "run_colab_training.py": (TRAINING_DIR / "run_colab_training.py").read_bytes(),
            "requirements-cloud.txt": (TRAINING_DIR / "requirements-cloud.txt").read_bytes(),
            "ResPlan-LICENSE.txt": (RESEARCH_DIR.parent / "dataset/ResPlan/LICENSE").read_bytes(),
            "train.jsonl": "".join(train.values()),
            "validation.jsonl": "".join(validation.values()),
        }
        if args.previous_bundle:
            manifest["excluded_previous_train_families"] = len(previous_families)
            manifest["previous_bundles"] = [path.name for path in args.previous_bundle]
        if args.reuse_holdout:
            manifest["reused_holdout"] = args.reuse_holdout.name
        if test:
            manifest["test_count"] = len(test)
            bundled_files["test.jsonl"] = "".join(test.values())
            bundled_files["evaluate_layouts.py"] = (RESEARCH_DIR / "evaluation/evaluate_layouts.py").read_bytes()
        if args.initial_adapter_zip:
            adapter_files, parent_metrics = load_initial_adapter(args.initial_adapter_zip)
            bundled_files.update(adapter_files)
            manifest["initial_adapter"] = {
                "path": "initial-adapter",
                "archive": args.initial_adapter_zip.name,
                "train_count": parent_metrics["train_count"],
                "global_step": parent_metrics["global_step"],
            }
        bundled_files["manifest.json"] = json.dumps(manifest, indent=2) + "\n"
        args.output.parent.mkdir(parents=True, exist_ok=True)
        output = args.output.open("xb")
        try:
            with output, ZipFile(output, "w", ZIP_DEFLATED) as archive:
                for name, content in bundled_files.items():
                    archive.writestr(name, content)
        except OSError:
            args.output.unlink(missing_ok=True)
            raise
    except (OSError, KeyError, ValueError, BadZipFile) as error:
        parser.exit(1, f"Could not package the training run: {error}\n")

    print(f"Packaged {len(train)} training, {len(validation)} validation, and {len(test)} test examples in {args.output}")


if __name__ == "__main__":
    main()
