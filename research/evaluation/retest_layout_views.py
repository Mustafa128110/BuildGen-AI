"""Calibrate the learned layout views and verify the selected model on both holdouts."""

import argparse
import hashlib
import json
import shutil
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import torch

from entrance_ranker import EntranceRanker
from evaluate_local_geometry import prepare, prepare_combination, quality, read_split, score, write_plans
from layout_template_prior import LayoutTemplatePrior, OrientedTemplatePrior
from layout_view_model import LayoutViewModel, mix_learned_view
from retest_spatial_placement import previous_layouts, summarize_workflow
from spatial_layout_prior import LayoutPrior
from verify_placement_retest import verify


# Room and entrance mixing weights are calibrated separately because the two tasks use different geometry.
WEIGHTS = {"previous_geometry": (0.0, 0.0), "learned_rooms_low": (0.25, 0.0), "learned_rooms_high": (0.50, 0.0),
           "learned_entrances": (0.0, 0.40), "learned_rooms_and_entrances": (0.35, 0.40)}


def prepare_geometries(rows, original, expanded):
    return prepare_combination(prepare(rows, original), prepare(rows, expanded), 0.3)


def learned_predictions(geometries, model):
    return [model.predict(request) for request, _, _ in geometries[0]]


def mix_geometries(geometries, predictions, weights):
    base, fallbacks = geometries
    prepared = [(request, reference, mix_learned_view(request, geometry, learned, *weights))
                for (request, reference, geometry), learned in zip(base, predictions, strict=True)]
    return prepared, fallbacks


def package(path, args, selection):
    directory = Path(__file__).resolve().parent
    scripts = ("retest_layout_views.py", "layout_view_model.py", "verify_placement_retest.py", "evaluate_local_geometry.py",
               "layout_template_prior.py", "spatial_layout_prior.py", "entrance_ranker.py", "placement_data.py",
               "retest_polygons.py", "evaluate_layouts.py", "evaluate_placements.py", "retest_placement_continuation.py",
               "retest_spatial_placement.py")
    with ZipFile(path, "x", ZIP_DEFLATED) as archive:
        for name in scripts:
            archive.write(directory / name, name)
        archive.write(args.prior, "spatial-prior.npz")
        archive.write(args.previous_prior, "previous-prior.npz")
        archive.write(args.entrance, "entrance.safetensors")
        archive.write(args.weights, "layout-view-model.safetensors")
        with ZipFile(args.bundle) as data:
            archive.writestr("ResPlan-LICENSE.txt", data.read("ResPlan-LICENSE.txt"))
        archive.writestr("selected-weights.json", json.dumps({"method": selection, "room_weight": WEIGHTS[selection][0],
                                                          "entrance_weight": WEIGHTS[selection][1]}, indent=2) + "\n")


def run(args):
    torch.set_num_threads(2)
    with ZipFile(args.bundle) as bundle:
        manifest = json.loads(bundle.read("manifest.json"))
        variants = bundle.read("training-views.jsonl")
        calibration = read_split(bundle, "calibration-layouts.jsonl", "val", manifest["calibration_count"], manifest["calibration_sha256"])
        fixed = read_split(bundle, "test.jsonl", "test", manifest["test_count"], manifest["test_sha256"])
        audit = read_split(bundle, "audit-layouts.jsonl", "test", manifest["audit_count"], manifest["audit_sha256"])
    families = [{row["family_id"] for row in split} for split in (calibration, fixed, audit, [json.loads(line) for line in variants.splitlines()])]
    if any(first & second for index, first in enumerate(families) for second in families[index + 1:]):
        raise ValueError("Training variants, calibration and test families must stay separated")
    if hashlib.sha256(variants).hexdigest() != manifest["variant_sha256"]:
        raise ValueError("The prepared view selection does not match the manifest")

    previous_prior, current_prior = LayoutPrior(args.previous_prior), LayoutPrior(args.prior)
    model = LayoutViewModel(args.weights, current_prior)
    ranker = EntranceRanker(args.entrance, previous_prior)
    original = LayoutTemplatePrior(previous_prior)
    expanded = OrientedTemplatePrior(current_prior, orientation_penalty=0.025)
    if (model.metadata["variant_sha256"] != manifest["variant_sha256"] or current_prior.test_sha256 != manifest["test_sha256"]
            or current_prior.train_count != manifest["geometry_training_families"]
            or int(model.metadata["additional_source_views"]) != manifest["additional_source_views"]):
        raise ValueError("Weights must be trained on the verified view bundle")
    with ZipFile(args.previous_report) as previous:
        previous_summary = json.loads(previous.read("summary.json"))["summary"]
        if previous_summary["selected_inference"] != "expanded_entrances_with_blended_rooms":
            raise ValueError("The comparison must use the previously selected room and entrance model")
        fixed_before = previous_layouts(previous, fixed, manifest["test_sha256"])

    print(f"Preparing geometry and learned predictions for {len(calibration)} calibration plans", flush=True)
    calibration_geometry = prepare_geometries(calibration, original, expanded)
    calibration_learned = learned_predictions(calibration_geometry, model)
    scores = {}
    for method, weights in WEIGHTS.items():
        geometry = mix_geometries(calibration_geometry, calibration_learned, weights) if any(weights) else calibration_geometry
        scores[method] = summarize_workflow(score(calibration, *geometry, ranker, 1.25))
        print(f"Calibration {method}: {json.dumps(scores[method])}", flush=True)
    method = max(scores, key=lambda name: quality(scores[name]))
    print(f"Selected {method} on calibration", flush=True)

    weights = WEIGHTS[method]

    def selected(rows, geometry):
        learned = mix_geometries(geometry, learned_predictions(geometry, model), weights) if any(weights) else geometry
        return score(rows, *learned, ranker, 1.25)

    fixed_after = selected(fixed, prepare_geometries(fixed, original, expanded))
    audit_geometry = prepare_geometries(audit, original, expanded)
    audit_before = score(audit, *audit_geometry, ranker, 1.25)
    audit_after = selected(audit, audit_geometry) if any(weights) else audit_before
    summary = {"selected_inference": method, "adapter_training_performed": False, "calibration": scores,
               "test_examples": len(fixed), "test_sha256": manifest["test_sha256"], "audit_sha256": manifest["audit_sha256"],
               "calibration_examples": len(calibration), "calibration_sha256": manifest["calibration_sha256"],
               "geometry_training_families": current_prior.train_count, "additional_source_views": manifest["additional_source_views"],
               "training_epochs": int(model.metadata["epochs"]), "training_spaces": int(model.metadata["training_spaces"]),
               "unique_orientation_views": int(model.metadata["unique_orientation_views"]),
               "previous_workflow": summarize_workflow(fixed_before), "selected_workflow": summarize_workflow(fixed_after),
               "fresh_audit": {"examples": len(audit), "previous_geometry_only": summarize_workflow(audit_before),
                               "selected_geometry_only": summarize_workflow(audit_after)}}
    args.output_dir.mkdir(parents=True, exist_ok=False)
    audit_dir = args.output_dir / "fresh-audit"
    audit_dir.mkdir()
    plans = write_plans(args.output_dir, fixed, fixed_after)
    audit_plans = write_plans(audit_dir, audit, audit_after)
    payload = {"summary": summary, "plans": plans, "fresh_audit_plans": audit_plans}
    (args.output_dir / "summary.json").write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    report = shutil.make_archive(str(args.output_dir), "zip", args.output_dir)
    verify(args.bundle, report, audit=True)
    if args.model_archive:
        package(args.model_archive, args, method)
        with ZipFile(args.model_archive) as models:
            if models.testzip() is not None:
                raise ValueError("Packaged model archive failed integrity checking")
    print(json.dumps({"selected": method, "fixed_previous": summary["previous_workflow"], "fixed_new": summary["selected_workflow"],
                      "fresh_audit": summary["fresh_audit"], "archive": report}), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("bundle", "prior", "previous-prior", "entrance", "weights", "previous-report", "output-dir"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--model-archive", type=Path)
    args = parser.parse_args()
    run(args)


if __name__ == "__main__":
    main()
