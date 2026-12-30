"""Package the Colab polygon retest scripts or collect a downloaded retest result."""

import argparse
import base64
import io
import json
import shutil
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


EVALUATION_DIR = Path(__file__).resolve().parent
RUNS_DIR = EVALUATION_DIR.parent / "runs"
RESULT_NAME = "buildgen-polygon-retest-result.zip"


def package_scripts(output):
    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(output, "x", ZIP_DEFLATED) as archive:
        for name in ("retest_polygons.py", "evaluate_layouts.py"):
            archive.write(EVALUATION_DIR / name, name)
        archive.writestr("requirements-polygon.txt", "lm-format-enforcer==0.11.3\n")


def collect_result(source, output, base64_text=False):
    original = io.BytesIO(base64.b64decode(source.read_text(encoding="utf-8-sig").strip(), validate=True)) if base64_text else source.open("rb")
    with original:
        with ZipFile(original) as archive:
            bad_member = archive.testzip()
            if bad_member:
                raise ValueError(f"ZIP integrity check failed for {bad_member}")
            report = json.loads(archive.read("summary.json"))
            for row in report["plans"]:
                archive.getinfo(f"{row['plan_id']}.proposal.txt")
                if "valid_json" in row:
                    archive.getinfo(f"{row['plan_id']}.layout.json")
        output.parent.mkdir(parents=True, exist_ok=True)
        original.seek(0)
        target = output.open("xb")
        try:
            with target:
                shutil.copyfileobj(original, target)
        except OSError:
            output.unlink(missing_ok=True)
            raise
    return report["summary"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    package = commands.add_parser("package")
    package.add_argument("--output", type=Path, default=RUNS_DIR / "buildgen-polygon-retest-scripts.zip")
    collect = commands.add_parser("collect")
    collect.add_argument("--source", type=Path, default=Path.home() / "Downloads" / RESULT_NAME)
    collect.add_argument("--output", type=Path, default=RUNS_DIR / RESULT_NAME)
    collect.add_argument("--base64-text", action="store_true", help="Decode a text export of the ZIP before verifying it")
    args = parser.parse_args()
    if args.command == "package":
        package_scripts(args.output)
    else:
        print(json.dumps(collect_result(args.source, args.output, args.base64_text), indent=2))
    print(f"Saved {args.output}")


if __name__ == "__main__":
    main()
