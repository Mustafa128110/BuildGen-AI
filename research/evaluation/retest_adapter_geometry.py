"""Measure a continued Colab adapter and select how it guides trained geometry."""

import argparse
import json
import shutil
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np
import torch

from entrance_ranker import EntranceRanker
from evaluate_local_geometry import prepare, quality, score, write_plans
from layout_template_prior import LayoutTemplatePrior
from placement_data import GRID_MAX, GRID_REFLECTIONS
from retest_placement_continuation import ensemble, evaluate, generate_view, read_split
from retest_spatial_placement import previous_layouts, summarize_workflow
from spatial_layout_prior import LayoutPrior


METHODS = {
    "geometry_only": (False, False),
    "adapter_guided_centers": (False, True),
    "adapter_guided_templates": (True, False),
    "adapter_guided_templates_and_centers": (True, True),
}


def guidance(rows, adapter):
    views = [generate_view(rows, adapter, reflection) for reflection in GRID_REFLECTIONS]
    proposals = ensemble(views)
    hints = [np.asarray(plan, dtype=float) for plan in proposals]
    confidence = []
    for index, hint in enumerate(hints):
        samples = np.asarray([view[index] for view in views], dtype=float)
        spread = (((samples - hint) / GRID_MAX) ** 2).sum(axis=2).mean(axis=0)
        confidence.append(np.exp(-spread / (0.22**2)))
    return proposals, hints, confidence


def prepare_geometry(rows, predictor, hints, confidence, guided):
    return prepare(rows, predictor, hints, confidence) if guided else prepare(rows, predictor)


def render_workflow(rows, prepared, ranker, hints, confidence, adjust_centers):
    return score(rows, *prepared, ranker, 1.25, hints, confidence) if adjust_centers else score(rows, *prepared, ranker, 1.25)


def run(args):
    torch.set_num_threads(2)
    manifest = json.loads((args.data_dir / "manifest.json").read_text(encoding="utf-8"))
    weights = json.loads((args.adapter / "metrics.json").read_text(encoding="utf-8"))
    for key in ("train_count", "test_sha256", "calibration_sha256"):
        if weights[key] != manifest[key]:
            raise ValueError(f"The adapter's {key} does not match the packaged continuation")
    calibration = read_split(args.data_dir, "calibration-layouts.jsonl", "val", manifest["calibration_count"], manifest["calibration_sha256"])
    test = read_split(args.data_dir, "test.jsonl", "test", manifest["test_count"], manifest["test_sha256"])
    if {row["family_id"] for row in calibration} & {row["family_id"] for row in test}:
        raise ValueError("Calibration and retest families must be distinct")

    prior = LayoutPrior(args.geometry_prior)
    if prior.test_sha256 != manifest["test_sha256"]:
        raise ValueError("The geometry model used a different holdout")
    predictor = LayoutTemplatePrior(prior)
    ranker = EntranceRanker(args.entrance, prior)
    proposals, hints, confidence = guidance(calibration, args.adapter)
    prepared = {guided: prepare_geometry(calibration, predictor, hints, confidence, guided) for guided in (False, True)}
    diagnostic = summarize_workflow(evaluate(calibration, proposals))
    reports = {}
    for name, (guide_templates, guide_centers) in METHODS.items():
        reports[name] = summarize_workflow(render_workflow(calibration, prepared[guide_templates], ranker, hints, confidence, guide_centers))
        print(f"Calibration {name}: {json.dumps(reports[name])}", flush=True)
    selected = max(reports, key=lambda name: quality(reports[name]))
    print(f"Validation selected {selected}", flush=True)

    guide_templates, guide_centers = METHODS[selected]
    test_proposals, test_hints, test_confidence = guidance(test, args.adapter)
    next_adapter = evaluate(test, test_proposals)
    final = render_workflow(test, prepare_geometry(test, predictor, test_hints, test_confidence, guide_templates),
                            ranker, test_hints, test_confidence, guide_centers)
    with ZipFile(args.previous_geometry_report) as archive:
        previous_geometry = previous_layouts(archive, test, manifest["test_sha256"])
    with ZipFile(args.previous_adapter_report) as archive:
        previous = json.loads(archive.read("summary.json"))
        if previous["summary"]["test_sha256"] != manifest["test_sha256"]:
            raise ValueError("The previous adapter report used a different test split")
        old_raw = [json.loads(archive.read(f"{row['plan_id']}.proposal.txt")) for row in test]
    previous_adapter = evaluate(test, old_raw)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    plans = write_plans(args.output_dir, test, final)
    for saved, row, proposed, (_, adapter_report) in zip(plans, test, test_proposals, next_adapter, strict=True):
        saved["adapter_only"] = adapter_report
        (args.output_dir / f"{row['plan_id']}.adapter-grid.json").write_text(json.dumps(proposed) + "\n", encoding="utf-8")
    summary = {"test_examples": len(test), "calibration_examples": len(calibration),
               "train_count": weights["train_count"], "test_sha256": manifest["test_sha256"],
               "calibration_sha256": manifest["calibration_sha256"], "selected_inference": selected,
               "calibration": reports, "calibration_adapter_only": diagnostic,
               "previous_geometry": summarize_workflow(previous_geometry), "selected_workflow": summarize_workflow(final),
               "previous_adapter_only": summarize_workflow(previous_adapter), "new_adapter_only": summarize_workflow(next_adapter)}
    (args.output_dir / "summary.json").write_text(json.dumps({"summary": summary, "plans": plans}, indent=2, allow_nan=False) + "\n",
                                                  encoding="utf-8")
    shutil.copyfile(args.adapter / "metrics.json", args.output_dir / "training-metrics.json")
    archive = shutil.make_archive(str(args.output_dir), "zip", args.output_dir)
    print(f"Held-out summary {json.dumps(summary)}", flush=True)
    print(f"Retest archive: {archive}", flush=True)


def package(args):
    scripts = Path(__file__).resolve().parent
    with ZipFile(args.output, "x", ZIP_DEFLATED) as archive:
        for name in ("retest_adapter_geometry.py", "evaluate_local_geometry.py", "layout_template_prior.py", "spatial_layout_prior.py",
                     "entrance_ranker.py", "placement_data.py", "retest_polygons.py", "evaluate_layouts.py", "evaluate_placements.py",
                     "retest_placement_continuation.py", "retest_spatial_placement.py"):
            archive.write(scripts / name, name)
        archive.write(scripts.parents[1] / "dataset/ResPlan/LICENSE", "ResPlan-LICENSE.txt")
        archive.write(args.geometry_prior, "spatial-prior.npz")
        archive.write(args.entrance, "entrance.safetensors")
        archive.write(args.previous_geometry_report, "previous-geometry-retest.zip")
        archive.write(args.previous_adapter_report, "previous-adapter-retest.zip")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    pack = commands.add_parser("package")
    evaluation = commands.add_parser("run")
    for command in (pack, evaluation):
        command.add_argument("--geometry-prior", type=Path, required=True)
        command.add_argument("--entrance", type=Path, required=True)
        command.add_argument("--previous-geometry-report", type=Path, required=True)
        command.add_argument("--previous-adapter-report", type=Path, required=True)
    pack.add_argument("--output", type=Path, required=True)
    evaluation.add_argument("--data-dir", type=Path, required=True)
    evaluation.add_argument("--adapter", type=Path, required=True)
    evaluation.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "package":
        package(args)
    else:
        run(args)


if __name__ == "__main__":
    main()
