"""Run a packaged BuildGen continuation and archive its final adapter."""

import argparse
import subprocess
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


def archive_adapter(output_dir):
    required = ("adapter_config.json", "adapter_model.safetensors", "metrics.json")
    if not all((output_dir / name).is_file() for name in required):
        raise ValueError("The training result does not contain a complete adapter and metrics")
    archive_path = output_dir.with_name(output_dir.name + ".zip")
    with ZipFile(archive_path, "x", ZIP_DEFLATED) as archive:
        for file in sorted(output_dir.iterdir()):
            if file.is_file():
                archive.write(file, f"{output_dir.name}/{file.name}")
    return archive_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--initial-adapter-dir", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--checkpoint-steps", type=int, default=16)
    parser.add_argument("--keep-checkpoints", type=int)
    parser.add_argument("--completion-logits", action="store_true")
    parser.add_argument("--train-batch-size", type=int, choices=(1, 2), default=1)
    parser.add_argument("--epochs", type=int, default=1)
    parser.add_argument("--learning-rate", type=float)
    parser.add_argument("--resume-from-checkpoint", type=Path)
    parser.add_argument("--polygon-retest-script", type=Path, help="Retest the final adapter on the unchanged test split")
    args = parser.parse_args()

    command = [sys.executable, "-u", str(args.data_dir / "train_smoke.py"), "--data-dir", str(args.data_dir),
               "--output-dir", str(args.output_dir), "--checkpoint-steps", str(args.checkpoint_steps), "--epochs", str(args.epochs)]
    if args.initial_adapter_dir:
        command.extend(["--initial-adapter-dir", str(args.initial_adapter_dir)])
    if args.learning_rate is not None:
        command.extend(["--learning-rate", str(args.learning_rate)])
    if args.keep_checkpoints is not None:
        command.extend(["--keep-checkpoints", str(args.keep_checkpoints)])
    if args.completion_logits:
        command.append("--completion-logits")
    if args.train_batch_size > 1:
        command.extend(["--train-batch-size", str(args.train_batch_size)])
    if args.resume_from_checkpoint:
        command.extend(["--resume-from-checkpoint", str(args.resume_from_checkpoint)])
    subprocess.run(command, check=True)
    print(f"Checkpoint archive: {archive_adapter(args.output_dir)}", flush=True)

    if args.polygon_retest_script:
        subprocess.run([sys.executable, "-u", str(args.polygon_retest_script), "--data-dir", str(args.data_dir),
                        "--adapter-dir", str(args.output_dir), "--output-dir", str(args.output_dir / "polygon-retest")], check=True)


if __name__ == "__main__":
    main()
