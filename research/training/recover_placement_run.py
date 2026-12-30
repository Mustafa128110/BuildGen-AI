"""Bundle and replay the three saved training stages after a Colab session expires."""

import argparse
import base64
import shutil
import subprocess
import sys
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile

from colab_adapter_io import ARCHIVE_NAME, collect


STAGES = ("buildgen-expanded", "buildgen-256", "buildgen-placement-512")


def package(runs_dir, output):
    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(output, "x", ZIP_STORED) as archive:
        for script in ("recover_placement_run.py", "colab_adapter_io.py"):
            archive.write(Path(__file__).with_name(script), script)
        for stage in STAGES:
            name = f"{stage}.zip"
            archive.write(runs_dir / name, name)


def run(recovery_dir, output_root, adapter_backup_dir=None):
    inputs = {}
    for stage in STAGES:
        directory = recovery_dir / stage
        directory.mkdir(exist_ok=True)
        with ZipFile(recovery_dir / f"{stage}.zip") as archive:
            archive.extractall(directory)
        inputs[stage] = directory

    expanded, full_plans, placement = (inputs[stage] for stage in STAGES)
    for earlier_stage in (expanded, full_plans):
        shutil.copyfile(placement / "train_smoke.py", earlier_stage / "train_smoke.py")
    expanded_result = output_root / "buildgen-expanded-result"
    full_result = output_root / "buildgen-256-result"
    placement_result = output_root / "buildgen-placement-512-adapter"
    retest_result = output_root / "buildgen-placement-512-retest"

    def execute(*arguments):
        subprocess.run([sys.executable, "-u", *map(str, arguments)], check=True)

    def train(data_dir, output, *arguments):
        command = [placement / "run_colab_training.py", "--data-dir", data_dir, "--output-dir", output, *arguments]
        if (output / "metrics.json").is_file():
            print(f"Using completed checkpoint {output}", flush=True)
            return
        checkpoints = [path for path in output.glob("checkpoint-*") if (path / "optimizer.pt").is_file()
                       and (path / "trainer_state.json").is_file() and (path / "adapter_model.safetensors").is_file()]
        if checkpoints:
            checkpoint = max(checkpoints, key=lambda path: int(path.name.rsplit("-", 1)[-1]))
            command.extend(["--resume-from-checkpoint", checkpoint])
        execute(*command)

    execute("-m", "pip", "install", "-q", "-r", placement / "requirements-cloud.txt", "lm-format-enforcer==0.11.3")
    train(expanded, expanded_result)
    baseline_proposals = full_result / "polygon-retest"
    train(full_plans, full_result, "--initial-adapter-dir", expanded_result)
    if not (baseline_proposals / "summary.json").is_file():
        execute(placement / "retest_polygons.py", "--data-dir", full_plans, "--adapter-dir", full_result,
                "--output-dir", baseline_proposals)
    train(placement, placement_result, "--initial-adapter-dir", full_result, "--epochs", "2", "--checkpoint-steps", "32")
    if adapter_backup_dir is not None:
        collect(output_root / ARCHIVE_NAME, adapter_backup_dir / ARCHIVE_NAME, None, None)
    if not (retest_result / "summary.json").is_file():
        execute(placement / "evaluate_placements.py", "--data-dir", placement, "--baseline-adapter-dir", full_result,
                "--baseline-proposals-dir", baseline_proposals, "--adapter-dir", placement_result, "--output-dir", retest_result)

    result_archive = retest_result.with_suffix(".zip")
    print(f"Recovered result archive: {result_archive}", flush=True)
    print("BUILDGEN_RETEST_ZIP_BASE64=" + base64.b64encode(result_archive.read_bytes()).decode("ascii"), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    bundle = commands.add_parser("package")
    bundle.add_argument("--runs-dir", type=Path, required=True)
    bundle.add_argument("--output", type=Path, required=True)
    replay = commands.add_parser("run")
    replay.add_argument("--recovery-dir", type=Path, default=Path(__file__).resolve().parent)
    replay.add_argument("--output-root", type=Path, required=True)
    replay.add_argument("--adapter-backup-dir", type=Path, help="Save the final adapter to persistent storage before the retest")
    args = parser.parse_args()
    if args.command == "package":
        package(args.runs_dir, args.output)
        print(f"Packaged {args.output}")
    else:
        run(args.recovery_dir, args.output_root, args.adapter_backup_dir)


if __name__ == "__main__":
    main()
