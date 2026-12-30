"""Select a geometry workflow locally, then compare it on held-out floor plans."""

import argparse
import hashlib
import json
import random
import shutil
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np
import torch
from shapely.errors import GEOSException

from entrance_ranker import EntranceRanker
from evaluate_layouts import assess_layout
from evaluate_placements import score_placements
from layout_template_prior import ORIENTATIONS, LayoutTemplatePrior, OrientedTemplatePrior, combine_predictions
from placement_data import GRID_MAX, placement_targets
from retest_placement_continuation import evaluate, layout_overlap
from retest_spatial_placement import previous_layouts, summarize_workflow
from spatial_layout_prior import LayoutPrior, render


def read_split(archive, filename, expected_split, count, checksum):
    raw = archive.read(filename)
    rows = [json.loads(line) for line in raw.splitlines()]
    families = {row["family_id"] for row in rows}
    if (hashlib.sha256(raw).hexdigest() != checksum or len(families) != len(rows) or len(rows) != count
            or any(row["split"] != expected_split or row["family_split"] != expected_split for row in rows)):
        raise ValueError(f"Unexpected {expected_split} split in {filename}")
    return rows


def fresh_test_rows(source, exclude, count):
    with source.open(encoding="utf-8") as stream:
        candidates = {}
        for line in stream:
            row = json.loads(line)
            if row["split"] != "test" or row["family_split"] != "test":
                raise ValueError("Audit plans must come from the original test split")
            if row["family_id"] not in exclude:
                candidates.setdefault(row["family_id"], row)
    keys = sorted(candidates)
    random.Random(302).shuffle(keys)
    rows = []
    for key in keys:
        row = candidates[key]
        request = json.loads(row["prompt"][-1]["content"])
        reference = json.loads(row["completion"][0]["content"])
        try:
            placement_targets(request, reference)
        except (ValueError, GEOSException):
            continue
        rows.append(row)
        if len(rows) == count:
            return rows
    raise ValueError(f"Only {len(rows)} audited test families were available")


def prepare(rows, predictor, template_hints=None, confidence=None):
    prepared = []
    proposals = []
    for index, row in enumerate(rows):
        request = json.loads(row["prompt"][-1]["content"])
        reference = json.loads(row["completion"][0]["content"])
        guides = {"hints": template_hints[index], "confidence": confidence[index]} if template_hints is not None else {}
        prediction = predictor.predict(request, **guides)
        prepared.append((request, reference, prediction))
        centers = [np.rint(weights @ points).astype(int).clip(0, GRID_MAX).tolist() for points, weights in prediction[-1]]
        proposals.append(centers)
    return prepared, proposals


def score(rows, prepared, proposals, entrance_ranker, center_weight, center_hints=None, confidence=None, entrance_predictions=None):
    results = []
    for index, (row, (request, reference, prediction), fallback) in enumerate(zip(rows, prepared, proposals, strict=True)):
        try:
            guides = {"hints": center_hints[index], "center_hint_weights": confidence[index]} if center_hints is not None else {}
            if entrance_predictions is not None:
                guides["entrance_prediction"] = entrance_predictions[index]
            layout, spatial, points = render(request, prediction, entrance_ranker=entrance_ranker, center_weight=center_weight, **guides)
            checks = assess_layout(json.dumps(layout, allow_nan=False), row)
            if not checks["passes_layout_checks"] or spatial["overlapping_space_pairs"] or spatial["spaces_outside_envelope"]:
                raise ValueError("The generated layout failed geometry checks")
            report = {**checks, **spatial, "points": score_placements(request, reference, points),
                      "room_polygon_iou": layout_overlap(layout, reference), "passes_spatial_checks": True}
        except (GEOSException, ValueError):
            layout, report = evaluate([row], [fallback])[0]
            report["renderer_fallback"] = True
        results.append((layout, report))
    return results


def prepare_combination(baseline, expanded, room_blend):
    original_rows, fallback = baseline
    expanded_rows, _ = expanded
    predictions = [(request, reference, combine_predictions(request, old, new, room_blend))
                   for (request, reference, old), (_, _, new) in zip(original_rows, expanded_rows, strict=True)]
    return predictions, fallback


def quality(report):
    return report["spatial_checks_passed"], (
        0.8 * report["mean_room_polygon_iou"] + 0.65 * report["rooms_in_reference"] / report["rooms"]
        + 0.30 * report["entrances_in_reference"] / max(report["entrances"], 1)
        - report["mean_room_distance_to_reference_pct_diagonal"] / 100
        - 0.40 * (report["mean_entrance_distance_to_reference_pct_diagonal"] or 0) / 100
    )


def write_plans(output_dir, rows, results):
    reports = []
    for row, (layout, metrics) in zip(rows, results, strict=True):
        plan_id = row["plan_id"]
        (output_dir / f"{plan_id}.layout.json").write_text(json.dumps(layout, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        request = json.loads(row["prompt"][-1]["content"])
        coords = [point["point"] for point in metrics["points"]]
        proposal = {"coordinate_system": "plan_local", "units": request["units"], "placement_points": coords}
        (output_dir / f"{plan_id}.proposal.txt").write_text(json.dumps(proposal) + "\n", encoding="utf-8")
        reports.append({"plan_id": plan_id, "valid_json": metrics["valid_json"], "selected_workflow": metrics})
    return reports


def run(args):
    torch.set_num_threads(2)
    with ZipFile(args.bundle) as bundle:
        manifest = json.loads(bundle.read("manifest.json"))
        calibration = read_split(bundle, "calibration-layouts.jsonl", "val", manifest["calibration_count"], manifest["calibration_sha256"])
        original_test = read_split(bundle, "test.jsonl", "test", manifest["test_count"], manifest["test_sha256"])
        audit = (read_split(bundle, "audit-layouts.jsonl", "test", manifest["audit_count"], manifest["audit_sha256"])
                 if args.geometry_expansion else None)
    previous = LayoutPrior(args.previous_prior)
    current = LayoutPrior(args.prior)
    added = manifest["train_count"] if args.geometry_expansion else manifest["new_train_families"]
    if current.train_count != previous.train_count + added:
        raise ValueError("The expanded geometry corpus must include the old and new training families")
    if previous.test_sha256 != manifest["test_sha256"] or current.test_sha256 != manifest["test_sha256"]:
        raise ValueError("The geometry corpora must share the same fixed test split")
    previous_ranker = EntranceRanker(args.previous_entrance, previous)
    current_ranker = EntranceRanker(args.entrance, current) if args.entrance else previous_ranker
    templates = LayoutTemplatePrior(current)
    if args.geometry_expansion:
        baseline_model = LayoutTemplatePrior(previous)
        oriented = OrientedTemplatePrior(current, orientation_penalty=0.025)
        baseline_center_weight = 1.25
        methods = {"previous_geometry": (baseline_model, previous_ranker, baseline_center_weight),
                   "expanded_original_orientation": (templates, current_ranker, 1.25),
                   "expanded_with_orientation_matching": (oriented, current_ranker, 1.25),
                   "expanded_with_conservative_orientation_matching": (
                       OrientedTemplatePrior(current, orientation_penalty=0.065, exemplar_count=8), current_ranker, 1.25)}
        combinations = {"expanded_entrances_with_previous_rooms": 0.0, "expanded_entrances_with_blended_rooms": 0.3}
    else:
        baseline_model, baseline_center_weight = previous, 0.0
        methods = {"previous_geometry": (previous, previous_ranker, 0.0),
                   "expanded_geometry": (current, current_ranker, 0.0),
                   "expanded_geometry_and_centers": (current, current_ranker, 1.25),
                   "whole_plan_templates": (templates, current_ranker, 0.0),
                   "whole_plan_templates_and_centers": (templates, current_ranker, 1.25)}
        if args.entrance:
            methods["expanded_geometry_with_previous_entrances"] = (current, previous_ranker, 0.0)
        combinations = {}
    scored, cache = {}, {}
    if args.earlier_calibration:
        with ZipFile(args.earlier_calibration) as earlier:
            metadata = json.loads(earlier.read("summary.json"))["summary"]
        if (metadata["calibration_sha256"] != manifest["calibration_sha256"]
                or metadata["geometry_training_families"] != current.train_count):
            raise ValueError("Cached calibration scores were produced for a different run")
        scored.update({name: metadata["calibration"][name] for name in methods if name in metadata["calibration"]})
    for name, (predictor, ranker, center_weight) in methods.items():
        if name in scored:
            continue
        if predictor not in cache:
            cache[predictor] = prepare(calibration, predictor)
        results = score(calibration, *cache[predictor], ranker, center_weight)
        scored[name] = summarize_workflow(results)
        print(f"Calibration {name}: {json.dumps(scored[name])}", flush=True)
    if combinations:
        for predictor in (baseline_model, oriented):
            if predictor not in cache:
                cache[predictor] = prepare(calibration, predictor)
        for name, weight in combinations.items():
            prepared = prepare_combination(cache[baseline_model], cache[oriented], weight)
            scored[name] = summarize_workflow(score(calibration, *prepared, current_ranker, 1.25))
            print(f"Calibration {name}: {json.dumps(scored[name])}", flush=True)
    selected = max(scored, key=lambda name: quality(scored[name]))
    print(f"Selected {selected} using calibration only", flush=True)

    def selected_results(rows):
        if selected in combinations:
            prepared = prepare_combination(prepare(rows, baseline_model), prepare(rows, oriented), combinations[selected])
            return score(rows, *prepared, current_ranker, 1.25)
        predictor, ranker, center_weight = methods[selected]
        return score(rows, *prepare(rows, predictor), ranker, center_weight)

    latest = selected_results(original_test)
    with ZipFile(args.previous_report) as archived:
        former = previous_layouts(archived, original_test, manifest["test_sha256"])
    if audit is None:
        audit = fresh_test_rows(args.sft_test, {row["family_id"] for row in original_test}, args.audit_count)
    if {row["family_id"] for row in audit} & {row["family_id"] for row in original_test + calibration}:
        raise ValueError("The independent audit overlaps calibration or the fixed retest")
    audit_before = score(audit, *prepare(audit, baseline_model), previous_ranker, baseline_center_weight)
    audit_after = selected_results(audit)
    print("Completed fixed and fresh held-out tests", flush=True)

    args.output_dir.mkdir(parents=True, exist_ok=False)
    plans = write_plans(args.output_dir, original_test, latest)
    audit_dir = args.output_dir / "fresh-audit"
    audit_dir.mkdir()
    audit_plans = write_plans(audit_dir, audit, audit_after)
    summary = {"adapter_training_performed": False, "new_train_families": added, "geometry_training_families": current.train_count,
               "test_examples": len(original_test), "test_sha256": manifest["test_sha256"],
               "calibration_examples": len(calibration), "calibration_sha256": manifest["calibration_sha256"],
               "selected_inference": selected, "calibration": scored,
               "previous_workflow": summarize_workflow(former), "selected_workflow": summarize_workflow(latest),
               "fresh_audit": {"examples": len(audit), "previous_geometry_only": summarize_workflow(audit_before),
                               "selected_geometry_only": summarize_workflow(audit_after)}}
    if args.geometry_expansion:
        summary["audit_sha256"] = manifest["audit_sha256"]
        summary["new_to_adapter_families"] = manifest["new_to_adapter_families"]
        summary["orientation_views_available"] = current.train_count * len(ORIENTATIONS)
    else:
        summary["training_examples_staged"] = manifest["train_count"]
    (args.output_dir / "summary.json").write_text(json.dumps({"summary": summary, "plans": plans, "fresh_audit_plans": audit_plans},
                                                              indent=2, allow_nan=False) + "\n", encoding="utf-8")
    output = shutil.make_archive(str(args.output_dir), "zip", args.output_dir)
    print(json.dumps({"selected": selected, "fixed_previous": summary["previous_workflow"], "fixed_new": summary["selected_workflow"],
                      "fresh_audit": summary["fresh_audit"], "archive": output}), flush=True)


def package(args):
    directory = Path(__file__).resolve().parent
    scripts = ("evaluate_local_geometry.py", "layout_template_prior.py", "spatial_layout_prior.py", "entrance_ranker.py",
               "placement_data.py", "retest_polygons.py", "evaluate_layouts.py", "evaluate_placements.py",
               "retest_placement_continuation.py", "retest_spatial_placement.py")
    with ZipFile(args.output, "x", ZIP_DEFLATED) as archive:
        for name in scripts:
            archive.write(directory / name, name)
        archive.write(directory.parents[1] / "dataset/ResPlan/LICENSE", "ResPlan-LICENSE.txt")
        archive.write(args.prior, "spatial-prior.npz")
        archive.write(args.previous_prior, "previous-prior.npz")
        archive.write(args.previous_entrance, "previous-entrance.safetensors")
        if args.entrance:
            archive.write(args.entrance, "entrance.safetensors")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    select = commands.add_parser("run")
    pack = commands.add_parser("package")
    for command in (select, pack):
        command.add_argument("--prior", type=Path, required=True)
        command.add_argument("--previous-prior", type=Path, required=True)
        command.add_argument("--entrance", type=Path)
        command.add_argument("--previous-entrance", type=Path, required=True)
    select.add_argument("--bundle", type=Path, required=True)
    select.add_argument("--previous-report", type=Path, required=True)
    select.add_argument("--sft-test", type=Path)
    select.add_argument("--audit-count", type=int, default=32)
    select.add_argument("--geometry-expansion", action="store_true", help="Use packaged independent audit plans and compare orientations")
    select.add_argument("--earlier-calibration", type=Path, help="Reuse calibration scores from an unchanged evaluation bundle")
    select.add_argument("--output-dir", type=Path, required=True)
    pack.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "package":
        package(args)
    else:
        if args.audit_count < 1 or (not args.geometry_expansion and args.sft_test is None):
            parser.error("Provide the SFT test source and a positive audit count, or use a packaged geometry expansion")
        run(args)


if __name__ == "__main__":
    main()
