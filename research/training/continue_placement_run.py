"""Continue a Colab adapter on the next audited placement bundle."""

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile

from colab_adapter_io import ADAPTER_RUNS, PARENT_TRAIN_COUNTS, collect, inspect_archive
from run_colab_training import archive_adapter


def run(data_dir, output_dir, parent_archive, train_only=False, single_example_batches=False):
    manifest = json.loads((data_dir / "manifest.json").read_text(encoding="utf-8"))
    count = manifest["train_count"]
    continued_name = f"buildgen-placement-{count}-adapter"
    if continued_name not in ADAPTER_RUNS or count not in PARENT_TRAIN_COUNTS:
        raise ValueError(f"No configured continuation for {count} training examples")
    parent_name = f"buildgen-placement-{PARENT_TRAIN_COUNTS[count]}-adapter"
    parent = inspect_archive(parent_archive, parent_name)
    if (len(manifest["training_reflections"]) != 4
            or manifest["test_sha256"] != parent["test_sha256"]):
        raise ValueError("Expected a reflection bundle with the parent's unchanged test plans")
    baseline_dir = data_dir / parent_name
    output_dir.mkdir(parents=True, exist_ok=True)
    with ZipFile(parent_archive) as archive:
        required = ("adapter_config.json", "adapter_model.safetensors", "metrics.json")
        files = [item for item in archive.namelist() if str(Path(item).parent) == parent_name]
        if not all(f"{parent_name}/{name}" in files for name in required):
            raise ValueError("Parent adapter archive is incomplete")
        baseline_dir.mkdir(exist_ok=True)
        for item in files:
            with archive.open(item) as source, (baseline_dir / Path(item).name).open("wb") as target:
                shutil.copyfileobj(source, target)

    weights = output_dir / "training" / continued_name
    weights.parent.mkdir(exist_ok=True)
    backup_archive = output_dir / (continued_name + ".zip")
    if not (weights / "metrics.json").is_file():
        learning_rates = {1024: "5e-5", 2048: "4e-5", 4096: "3e-5", 6144: "2e-5"}
        command = [sys.executable, "-u", str(data_dir / "run_colab_training.py"), "--data-dir", str(data_dir),
                   "--initial-adapter-dir", str(baseline_dir), "--output-dir", str(weights),
                   "--learning-rate", learning_rates[count], "--checkpoint-steps", "64" if count >= 4096 else "32",
                   "--keep-checkpoints", "2"]
        if count >= 4096:
            command.append("--completion-logits")
        if count == 6144 and not single_example_batches:
            command.extend(["--train-batch-size", "2"])
        required_checkpoint = ("trainer_state.json", "adapter_model.safetensors", "optimizer.pt", "scheduler.pt", "rng_state.pth")
        checkpoints = [path for path in weights.glob("checkpoint-*") if path.name.rsplit("-", 1)[-1].isdigit()
                       and all((path / name).is_file() for name in required_checkpoint)]
        if checkpoints:
            newest = max(checkpoints, key=lambda path: int(path.name.rsplit("-", 1)[-1]))
            command.extend(["--resume-from-checkpoint", str(newest)])
        elif weights.exists() and not any(weights.iterdir()):
            weights.rmdir()
        subprocess.run(command, check=True)
    archive = weights.with_suffix(".zip")
    if not archive.is_file():
        archive = archive_adapter(weights)
    collect(archive, backup_archive, None, None, continued_name)
    if train_only:
        return

    report_dir = data_dir / f"buildgen-placement-{count}-retest"
    report = report_dir.with_suffix(".zip")
    subprocess.run([sys.executable, "-u", str(data_dir / "retest_placement_continuation.py"), "--data-dir", str(data_dir),
                    "--adapter-dir", str(weights), "--baseline-dir", str(baseline_dir), "--output-dir", str(report_dir)], check=True)
    collect(backup_archive, backup_archive, report, None, continued_name)
    shutil.copy2(report, output_dir / report.name)
    print(f"Drive retest archive: {output_dir / report.name}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--parent-archive", type=Path, required=True, help="Persistent copy of the preceding adapter ZIP")
    parser.add_argument("--train-only", action="store_true", help="Save weights and leave evaluation to a separate script")
    parser.add_argument("--single-example-batches", action="store_true", help="Reduce GPU memory while retaining four examples per optimizer step")
    args = parser.parse_args()
    run(args.data_dir, args.output_dir, args.parent_archive, args.train_only, args.single_example_batches)


if __name__ == "__main__":
    main()
