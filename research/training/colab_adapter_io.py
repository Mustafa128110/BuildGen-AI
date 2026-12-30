"""Download a Colab adapter and verify it before importing it into BuildGen."""

import argparse
import hashlib
import json
import shutil
from pathlib import Path
from zipfile import ZipFile


RESEARCH_DIR = Path(__file__).resolve().parents[1]
ADAPTER_NAME = "buildgen-placement-512-adapter"
ARCHIVE_NAME = f"{ADAPTER_NAME}.zip"
ADAPTER_RUNS = {
    ADAPTER_NAME: (512, 2, 256),
    "buildgen-placement-1024-adapter": (1024, 1, 256),
    "buildgen-placement-2048-adapter": (2048, 1, 512),
    "buildgen-placement-4096-adapter": (4096, 1, 1024),
    "buildgen-placement-6144-adapter": (6144, 1, 1536),
}
PARENT_TRAIN_COUNTS = {1024: 512, 2048: 1024, 4096: 2048, 6144: 4096}


def inspect_archive(source, adapter_name=ADAPTER_NAME):
    with ZipFile(source) as archive:
        for filename in ("adapter_config.json", "adapter_model.safetensors", "metrics.json"):
            entry = archive.getinfo(f"{adapter_name}/{filename}")
            if entry.file_size == 0:
                raise ValueError(f"Empty adapter file: {entry.filename}")
        bad_member = archive.testzip()
        if bad_member is not None:
            raise ValueError(f"ZIP integrity check failed for {bad_member}")

        config = json.loads(archive.read(f"{adapter_name}/adapter_config.json"))
        metrics = json.loads(archive.read(f"{adapter_name}/metrics.json"))
        if config["peft_type"] != "LORA" or config["base_model_name_or_path"] != metrics["base_model"]:
            raise ValueError("Adapter configuration does not match the training metrics")
        if config["revision"] != metrics["base_model_revision"]:
            raise ValueError("Adapter and metrics identify different base model revisions")
        train_count, epochs, steps = ADAPTER_RUNS[adapter_name]
        if (metrics["train_count"], metrics["epochs"], metrics["global_step"]) != (train_count, epochs, steps):
            raise ValueError(f"Expected the {train_count}-plan placement adapter trained for {steps} steps")
        if train_count in PARENT_TRAIN_COUNTS and (metrics["initial_adapter"]["train_count"] != PARENT_TRAIN_COUNTS[train_count]
                                                    or not metrics["training_reflections"]):
            raise ValueError("Expected the preceding placement adapter and reflected training data")

        weights = archive.getinfo(f"{adapter_name}/adapter_model.safetensors")
        with archive.open(weights) as stream:
            header_length = int.from_bytes(stream.read(8), "little")
            if not 0 < header_length <= min(100_000_000, weights.file_size - 9):
                raise ValueError("The adapter has an invalid safetensors header size")
            tensors = json.loads(stream.read(header_length))
        tensors.pop("__metadata__", None)
        pairs = [name for name in tensors if name.endswith(".lora_A.weight")]
        if not pairs or any(name.removesuffix(".lora_A.weight") + ".lora_B.weight" not in tensors for name in pairs):
            raise ValueError("The adapter is missing LoRA tensor pairs")
        offsets = sorted(tensor["data_offsets"] for tensor in tensors.values())
        next_offset = 0
        for start, end in offsets:
            if start != next_offset or end <= start:
                raise ValueError("The adapter has invalid safetensors data offsets")
            next_offset = end
        if next_offset != weights.file_size - 8 - header_length:
            raise ValueError("The adapter tensor data has an unexpected length")

    return metrics


def sha256(source):
    with source.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def copy_archive(source, output):
    output.parent.mkdir(parents=True, exist_ok=True)
    with source.open("rb") as original, output.open("xb") as target:
        try:
            shutil.copyfileobj(original, target)
            target.flush()
        except OSError:
            target.close()
            output.unlink(missing_ok=True)
            raise


def collect(source, output, retest_archive, expected_sha256, adapter_name=ADAPTER_NAME):
    metrics = inspect_archive(source, adapter_name)
    if retest_archive is not None:
        with ZipFile(retest_archive) as retest:
            recorded_metrics = json.loads(retest.read("training-metrics.json"))
        if metrics != recorded_metrics:
            raise ValueError("Adapter training metrics differ from the specified retest archive")
    digest = sha256(source)
    if expected_sha256 is not None and digest != expected_sha256.lower():
        raise ValueError("Archive SHA-256 differs from the digest reported by Colab")
    if source.resolve() != output.resolve():
        if not output.exists():
            copy_archive(source, output)
        if sha256(output) != digest:
            raise ValueError(f"Destination contains different bytes: {output}")
    print(f"Verified {output} ({source.stat().st_size:,} bytes)", flush=True)
    print(f"SHA-256: {digest}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    download = commands.add_parser("download", help="Run from a Colab notebook cell using %run")
    download.add_argument("--backup-dir", type=Path, help="Optional folder on an already mounted private Drive")
    local = commands.add_parser("collect", help="Verify and import the downloaded ZIP locally")
    for command in (download, local):
        command.add_argument("--adapter-name", choices=ADAPTER_RUNS, default=ADAPTER_NAME)
        command.add_argument("--source", type=Path)
    local.add_argument("--output", type=Path)
    local.add_argument("--retest-archive", type=Path, help="Require identical metrics to those saved with the eight-plan retest")
    local.add_argument("--sha256", help="Require the SHA-256 reported by the download command")
    args = parser.parse_args()
    archive_name = args.adapter_name + ".zip"
    if args.command == "collect":
        source = args.source or Path.home() / "Downloads" / archive_name
        output = args.output or RESEARCH_DIR / "checkpoints" / archive_name
        collect(source, output, args.retest_archive, args.sha256, args.adapter_name)
    else:
        from google.colab import files

        source = args.source or Path("/content") / archive_name
        destination = args.backup_dir / archive_name if args.backup_dir else source
        collect(source, destination, None, None, args.adapter_name)
        files.download(str(source))


if __name__ == "__main__":
    main()
