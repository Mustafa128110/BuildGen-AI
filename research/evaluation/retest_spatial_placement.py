"""Select a placement workflow on validation and retest the same eight plans."""

import argparse
import json
import shutil
from pathlib import Path
from statistics import mean
from zipfile import ZIP_DEFLATED, ZipFile

from shapely.errors import GEOSException

from evaluate_layouts import assess_layout
from evaluate_placements import score_placements
from placement_data import GRID_REFLECTIONS
from retest_placement_continuation import ensemble, evaluate, generate_view, layout_overlap, read_split, summarize
from spatial_layout_prior import LayoutPrior, render


def summarize_workflow(results):
    report = summarize(results)
    entrances = [point for _, row in results for point in row["points"] if point["group"] == "entrances"]
    report["mean_entrance_distance_to_reference_pct_diagonal"] = (
        mean(point["distance_to_reference_pct_diagonal"] for point in entrances) if entrances else None
    )
    report["disconnected_rooms"] = sum(row["disconnected_rooms"] for _, row in results)
    report["renderer_fallbacks"] = sum(row.get("renderer_fallback", False) for _, row in results)
    return report


def prepare_requests(rows, prior, mask_model=None):
    requests = [json.loads(row["prompt"][-1]["content"]) for row in rows]
    references = [json.loads(row["completion"][0]["content"]) for row in rows]
    prepared = [(request, reference, prior.predict(request)) for request, reference in zip(requests, references, strict=True)]
    if mask_model is not None:
        return [(request, reference, mask_model.predict(request, prediction, 0.65))
                for request, reference, prediction in prepared]
    return prepared


def evaluate_prior(rows, prepared, proposals, fallback, hint_weight, entrance_ranker=None):
    results = []
    for row, (request, reference, prediction), hints, (old_layout, old_report) in zip(
        rows, prepared, proposals, fallback, strict=True
    ):
        try:
            layout, spatial, points = render(request, prediction, hints, hint_weight, entrance_ranker)
            checks = assess_layout(json.dumps(layout, allow_nan=False), row)
            if not checks["passes_layout_checks"] or spatial["overlapping_space_pairs"] or spatial["spaces_outside_envelope"]:
                raise ValueError("Layout did not pass geometry checks")
            report = {**checks, **spatial, "points": score_placements(request, reference, points),
                      "room_polygon_iou": layout_overlap(layout, reference), "passes_spatial_checks": True}
        except (ValueError, GEOSException):
            layout = old_layout
            report = {**old_report, "renderer_fallback": True}
        results.append((layout, report))
    return results


def selection_score(report):
    room_error = report["mean_room_distance_to_reference_pct_diagonal"] / 100
    entrance_error = (report["mean_entrance_distance_to_reference_pct_diagonal"] or 0) / 100
    room_hits = report["rooms_in_reference"] / report["rooms"]
    entrance_hits = report["entrances_in_reference"] / max(1, report["entrances"])
    quality = report["mean_room_polygon_iou"] - room_error - 0.5 * entrance_error + 0.25 * room_hits + 0.15 * entrance_hits
    return report["spatial_checks_passed"], quality


def previous_layouts(archive, rows, test_checksum):
    previous = json.loads(archive.read("summary.json"))
    if previous["summary"]["test_sha256"] != test_checksum:
        raise ValueError("The previous retest used a different holdout")
    if "selected_workflow" not in previous["summary"]:
        return evaluate(rows, [json.loads(archive.read(f"{row['plan_id']}.proposal.txt")) for row in rows])
    reports = {plan["plan_id"]: plan["selected_workflow"] for plan in previous["plans"]}
    return [(json.loads(archive.read(f"{row['plan_id']}.layout.json")), reports[row["plan_id"]]) for row in rows]


def load_candidates(prior, previous_prior, mask_weights, entrance_weights):
    if previous_prior is None and mask_weights is None and entrance_weights is None:
        return {"spatial_prior": (prior, None, 0.0, None), "spatial_prior_with_adapter": (prior, None, 4.0, None)}
    from entrance_ranker import EntranceRanker
    from layout_mask_model import RoomMaskModel

    room_masks = RoomMaskModel(mask_weights, prior)
    entrances = EntranceRanker(entrance_weights, prior)
    return {"previous_geometry": (LayoutPrior(previous_prior), None, 4.0, None),
            "expanded_geometry": (prior, None, 4.0, None),
            "ranked_entrances": (prior, None, 4.0, entrances),
            "learned_room_masks": (prior, room_masks, 4.0, None),
            "learned_masks_and_entrances": (prior, room_masks, 4.0, entrances)}


def retest(data_dir, adapter, prior_path, previous_report, output_dir, *, previous_prior=None, mask_weights=None, entrance_weights=None):
    manifest = json.loads((data_dir / "manifest.json").read_text(encoding="utf-8"))
    validation = read_split(data_dir, "validation-layouts.jsonl", "val", manifest["validation_count"], manifest["validation_layout_sha256"])
    test = read_split(data_dir, "test.jsonl", "test", manifest["test_count"], manifest["test_sha256"])
    if manifest.get("calibration_count"):
        calibration = read_split(data_dir, "calibration-layouts.jsonl", "val", manifest["calibration_count"], manifest["calibration_sha256"])
        if {row["family_id"] for row in calibration} & {row["family_id"] for row in validation + test}:
            raise ValueError("Calibration must use different families from validation and test")
    else:
        calibration = validation
    prior = LayoutPrior(prior_path)
    if prior.train_count < manifest["train_count"] or prior.test_sha256 != manifest["test_sha256"]:
        raise ValueError("The spatial prior must cover the continuation and share its holdout")
    candidates = load_candidates(prior, previous_prior, mask_weights, entrance_weights)

    views = [generate_view(calibration, adapter, reflection) for reflection in GRID_REFLECTIONS]
    averaged = ensemble(views)
    single, reflected = evaluate(calibration, views[0]), evaluate(calibration, averaged)
    validation_candidates = {"adapter_single_view": summarize_workflow(single),
                             "adapter_reflected": summarize_workflow(reflected)}
    prepared = {}
    for method, (geometry, masks, hint_weight, entrance_ranker) in candidates.items():
        key = (geometry, masks)
        if key not in prepared:
            prepared[key] = prepare_requests(calibration, geometry, masks)
        reports = evaluate_prior(calibration, prepared[key], averaged, reflected, hint_weight, entrance_ranker)
        validation_candidates[method] = summarize_workflow(reports)
        print(f"Calibration {method}: {json.dumps(validation_candidates[method])}", flush=True)
    selection = max(validation_candidates, key=lambda key: selection_score(validation_candidates[key]))
    print(f"Validation selected {selection}: {json.dumps(validation_candidates)}", flush=True)

    with ZipFile(previous_report) as earlier:
        baseline = previous_layouts(earlier, test, manifest["test_sha256"])
    test_views = [generate_view(test, adapter, reflection) for reflection in GRID_REFLECTIONS]
    raw_proposals = ensemble(test_views)
    adapter_only = evaluate(test, raw_proposals)
    if selection == "adapter_single_view":
        selected = evaluate(test, test_views[0])
    elif selection in candidates:
        geometry, masks, hint_weight, entrance_ranker = candidates[selection]
        selected = evaluate_prior(test, prepare_requests(test, geometry, masks), raw_proposals, adapter_only, hint_weight, entrance_ranker)
    else:
        selected = adapter_only

    output_dir.mkdir(parents=True, exist_ok=True)
    reports = []
    for row, raw, (_, old_report), (_, adapter_report), (layout, report) in zip(
        test, raw_proposals, baseline, adapter_only, selected, strict=True
    ):
        plan = row["plan_id"]
        (output_dir / f"{plan}.proposal.txt").write_text(json.dumps(raw), encoding="utf-8")
        (output_dir / f"{plan}.layout.json").write_text(json.dumps(layout, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        reports.append({"plan_id": plan, "valid_json": report["valid_json"], "parent_adapter": old_report,
                        "continued_adapter_only": adapter_report, "selected_workflow": report})
    summary = {"test_examples": len(test), "validation_examples": len(calibration), "test_sha256": manifest["test_sha256"],
               "calibration_sha256": manifest.get("calibration_sha256", manifest["validation_layout_sha256"]),
               "selected_inference": selection, "validation": validation_candidates, "parent_adapter": summarize_workflow(baseline),
               "continued_adapter_only": summarize_workflow(adapter_only), "selected_workflow": summarize_workflow(selected)}
    (output_dir / "summary.json").write_text(json.dumps({"summary": summary, "plans": reports}, indent=2, allow_nan=False) + "\n",
                                             encoding="utf-8")
    shutil.copyfile(adapter / "metrics.json", output_dir / "training-metrics.json")
    archive = shutil.make_archive(str(output_dir), "zip", output_dir)
    print(f"Spatial evaluation summary {json.dumps(summary)}", flush=True)
    print(f"Retest archive: {archive}", flush=True)


def package(prior, previous_report, output, *, previous_prior=None, mask_weights=None, entrance_weights=None):
    scripts = Path(__file__).resolve().parent
    with ZipFile(output, "x", ZIP_DEFLATED) as archive:
        for name in ("spatial_layout_prior.py", "retest_spatial_placement.py", "retest_polygons.py",
                     "retest_placement_continuation.py", "placement_data.py", "evaluate_layouts.py", "evaluate_placements.py"):
            archive.write(scripts / name, name)
        archive.write(scripts.parents[1] / "dataset/ResPlan/LICENSE", "ResPlan-LICENSE.txt")
        archive.write(prior, "spatial-prior.npz")
        archive.write(previous_report, "previous-retest.zip")
        if previous_prior is not None:
            archive.write(previous_prior, "previous-prior.npz")
            archive.write(mask_weights, "room-mask.safetensors")
            archive.write(entrance_weights, "entrance.safetensors")
            for name in ("layout_mask_model.py", "entrance_ranker.py"):
                archive.write(scripts / name, name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    pack = commands.add_parser("package")
    run = commands.add_parser("run")
    for command in (pack, run):
        command.add_argument("--prior", type=Path, required=True)
        command.add_argument("--previous-report", type=Path, required=True)
        command.add_argument("--previous-prior", type=Path)
        command.add_argument("--mask-weights", type=Path)
        command.add_argument("--entrance-weights", type=Path)
    pack.add_argument("--output", type=Path, required=True)
    run.add_argument("--data-dir", type=Path, required=True)
    run.add_argument("--adapter", type=Path, required=True)
    run.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    models = {"previous_prior": args.previous_prior, "mask_weights": args.mask_weights, "entrance_weights": args.entrance_weights}
    if any(models.values()) and not all(models.values()):
        parser.error("Provide the previous prior and both learned models together")
    if args.command == "package":
        package(args.prior, args.previous_report, args.output, **models)
    else:
        retest(args.data_dir, args.adapter, args.prior, args.previous_report, args.output_dir, **models)


if __name__ == "__main__":
    main()
