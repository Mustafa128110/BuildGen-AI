"""Select room updates from transfer training and score both ResPlan holdouts."""

import argparse
import hashlib
import json
import shutil
import time
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import torch

from entrance_ranker import EntranceRanker
from evaluate_local_geometry import quality, read_split, score, write_plans
from layout_template_prior import LayoutTemplatePrior, OrientedTemplatePrior
from layout_view_model import LayoutViewModel, mix_learned_view
from retest_layout_views import WEIGHTS, learned_predictions, mix_geometries, prepare_geometries
from retest_spatial_placement import previous_layouts, summarize_workflow
from spatial_layout_prior import LayoutPrior
from verify_placement_retest import verify


# Each transfer variant keeps the entrance predictions from the previous winner.
MIXES = {"previous_model": (0.0, 0.0, False), "transfer_centers": (0.0, 0.55, False),
         "transfer_masks_and_centers": (0.35, 0.55, False), "transfer_orientation_ensemble": (0.35, 0.55, True)}
MODEL_FILES = {"prior": "spatial-prior.npz", "previous_prior": "previous-prior.npz", "entrance": "entrance.safetensors",
               "previous_weights": "previous-layout-view-model.safetensors", "weights": "rplan-transfer-model.safetensors"}


def transfer_scores(rows, base, learned, ranker, mix, baseline):
    masks, centers, ensemble = mix
    if not (masks or centers):
        return baseline
    predictions, fallback_centers = base
    with_transfer = [(request, reference, mix_learned_view(request, prediction, extra, masks, 0.0, room_center_weight=centers))
                     for (request, reference, prediction), extra in zip(predictions, learned[ensemble], strict=True)]
    entrances = [prediction for _, _, prediction in predictions]
    results = score(rows, with_transfer, fallback_centers, ranker, 1.25, entrance_predictions=entrances)
    return [(old_layout, {**old_metrics, "renderer_fallback": True}) if metrics.get("renderer_fallback") else (layout, metrics)
            for (layout, metrics), (old_layout, old_metrics) in zip(results, baseline, strict=True)]


def package(args, method, license_text):
    scripts = ("retest_rplan_transfer.py", "retest_layout_views.py", "layout_view_model.py", "verify_placement_retest.py",
               "evaluate_local_geometry.py", "layout_template_prior.py", "spatial_layout_prior.py", "entrance_ranker.py",
               "placement_data.py", "retest_polygons.py", "evaluate_layouts.py", "evaluate_placements.py",
               "retest_placement_continuation.py", "retest_spatial_placement.py")
    directory = Path(__file__).resolve().parent
    with ZipFile(args.model_archive, "x", ZIP_DEFLATED) as archive:
        for script in scripts:
            archive.write(directory / script, script)
        for option, member in MODEL_FILES.items():
            archive.write(getattr(args, option), member)
        archive.writestr("ResPlan-LICENSE.txt", license_text)
        archive.writestr("inference.json", json.dumps({"method": method, "transfer_room_mask_weight": MIXES[method][0],
                                                      "transfer_room_center_weight": MIXES[method][1],
                                                      "orientation_ensemble": MIXES[method][2],
                                                      "prior_entrance_predictions": True}, indent=2) + "\n")
    with ZipFile(args.model_archive) as archive:
        if archive.testzip() is not None:
            raise ValueError("Packaged models failed the integrity check")


def run(args):
    if args.output_dir.exists() or (args.model_archive and args.model_archive.exists()):
        raise FileExistsError("Choose new paths for the report and model archive")
    torch.set_num_threads(2)
    with ZipFile(args.bundle) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        license_text = archive.read("ResPlan-LICENSE.txt")
        calibration = read_split(archive, "calibration-layouts.jsonl", "val", manifest["calibration_count"], manifest["calibration_sha256"])
        fixed = read_split(archive, "test.jsonl", "test", manifest["test_count"], manifest["test_sha256"])
        audit = read_split(archive, "audit-layouts.jsonl", "test", manifest["audit_count"], manifest["audit_sha256"])
        sources = archive.read("rplan-training-ids.jsonl")
        if (len({json.loads(line)["plan_id"] for line in sources.splitlines()}) != manifest["additional_rplan_layouts"]
                or hashlib.sha256(sources).hexdigest() != manifest["rplan_training_ids_sha256"]):
            raise ValueError("RPLAN training identities do not match the data manifest")
    families = [{row["family_id"] for row in split} for split in (calibration, fixed, audit)]
    if any(first & second for index, first in enumerate(families) for second in families[index + 1:]):
        raise ValueError("Calibration and held-out test families must stay distinct")

    prior = LayoutPrior(args.prior)
    previous_prior = LayoutPrior(args.previous_prior)
    previous_model = LayoutViewModel(args.previous_weights, prior)
    with ZipFile(args.previous_report) as archive:
        previous_summary = json.loads(archive.read("summary.json"))["summary"]
        baseline_method = previous_summary["selected_inference"]
        fixed_before = previous_layouts(archive, fixed, manifest["test_sha256"])
    baseline_mix = WEIGHTS[baseline_method]
    original = LayoutTemplatePrior(previous_prior)
    expanded = OrientedTemplatePrior(prior, orientation_penalty=0.025)
    ranker = EntranceRanker(args.entrance, previous_prior)

    def predict_baseline(rows):
        geometry = prepare_geometries(rows, original, expanded)
        return mix_geometries(geometry, learned_predictions(geometry, previous_model), baseline_mix)

    print(f"Scoring the previous model on {len(calibration)} calibration plans", flush=True)
    base = predict_baseline(calibration)
    baseline = score(calibration, *base, ranker, 1.25)
    scores = {"previous_model": summarize_workflow(baseline)}
    print(f"Calibration previous_model: {json.dumps(scores['previous_model'])}", flush=True)

    if not args.weights.exists() and args.wait_for_weights:
        print("Waiting for the transfer checkpoint", flush=True)
        deadline = time.monotonic() + args.wait_for_weights
        while not args.weights.exists() and time.monotonic() < deadline:
            time.sleep(2)
        if args.weights.exists():
            time.sleep(2)
    transfer = LayoutViewModel(args.weights, prior)
    if (transfer.metadata["rplan_training_ids_sha256"] != manifest["rplan_training_ids_sha256"]
            or int(transfer.metadata["rplan_layouts"]) != manifest["additional_rplan_layouts"]
            or transfer.metadata["variant_sha256"] != previous_model.metadata["variant_sha256"]):
        raise ValueError("Checkpoint must cover the audited transfer data and the same ResPlan training layouts")

    def predict_transfer(geometry, orientations):
        return {ensemble: [transfer.predict(request, ensemble=ensemble) for request, _, _ in geometry[0]]
                for ensemble in orientations}

    additional = predict_transfer(base, (False, True))
    for candidate, mix in MIXES.items():
        if candidate in scores:
            continue
        results = transfer_scores(calibration, base, additional, ranker, mix, baseline)
        scores[candidate] = summarize_workflow(results)
        print(f"Calibration {candidate}: {json.dumps(scores[candidate])}", flush=True)
    method = max(scores, key=lambda name: quality(scores[name]))
    print(f"Selected {method} on calibration only", flush=True)

    orientations = (MIXES[method][2],) if any(MIXES[method][:2]) else ()
    fixed_base = predict_baseline(fixed)
    fixed_additional = predict_transfer(fixed_base, orientations)
    fixed_before_score = summarize_workflow(fixed_before)
    if summarize_workflow(score(fixed, *fixed_base, ranker, 1.25)) != fixed_before_score:
        raise ValueError("The inference baseline did not reproduce the archived eight-plan results")
    fixed_after = transfer_scores(fixed, fixed_base, fixed_additional, ranker, MIXES[method], fixed_before)
    audit_base = predict_baseline(audit)
    audit_additional = predict_transfer(audit_base, orientations)
    audit_before = score(audit, *audit_base, ranker, 1.25)
    audit_after = transfer_scores(audit, audit_base, audit_additional, ranker, MIXES[method], audit_before)
    variant_count = int(transfer.metadata["additional_source_views"])
    summary = {"selected_inference": method, "calibration": scores, "adapter_training_performed": False,
               "calibration_examples": len(calibration), "calibration_sha256": manifest["calibration_sha256"],
               "test_examples": len(fixed), "test_sha256": manifest["test_sha256"], "audit_sha256": manifest["audit_sha256"],
               "rplan_training_layouts": manifest["additional_rplan_layouts"], "rplan_training_rooms": manifest["additional_rplan_rooms"],
               "resplan_training_layouts": prior.train_count + variant_count, "previous_workflow": fixed_before_score,
               "selected_workflow": summarize_workflow(fixed_after),
               "fresh_audit": {"examples": len(audit), "previous_geometry_only": summarize_workflow(audit_before),
                               "selected_geometry_only": summarize_workflow(audit_after)}}
    args.output_dir.mkdir(parents=True, exist_ok=False)
    audit_dir = args.output_dir / "fresh-audit"
    audit_dir.mkdir()
    payload = {"summary": summary, "plans": write_plans(args.output_dir, fixed, fixed_after),
               "fresh_audit_plans": write_plans(audit_dir, audit, audit_after)}
    (args.output_dir / "summary.json").write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    report = shutil.make_archive(str(args.output_dir), "zip", args.output_dir)
    verify(args.bundle, report, audit=True)
    if args.model_archive:
        package(args, method, license_text)
    print(json.dumps({"selected": method, "fixed_previous": summary["previous_workflow"], "fixed_new": summary["selected_workflow"],
                      "fresh_audit": summary["fresh_audit"], "archive": report}), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("bundle", "prior", "previous-prior", "entrance", "previous-weights", "weights", "previous-report", "output-dir"):
        parser.add_argument(f"--{name}", required=True, type=Path)
    parser.add_argument("--model-archive", type=Path)
    parser.add_argument("--wait-for-weights", type=int, default=0, help="Seconds to wait for an in-progress checkpoint after scoring the baseline")
    run(parser.parse_args())


if __name__ == "__main__":
    main()
