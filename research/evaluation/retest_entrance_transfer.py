"""Calibrate the transferred entrance ranker and verify the resulting plans."""

import argparse
import json
import math
import shutil
import time
from pathlib import Path
from statistics import mean
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np
import torch
from shapely.affinity import scale
from shapely.errors import GEOSException
from shapely.geometry import Point, mapping, shape
from shapely.ops import nearest_points, unary_union

from calibrate_rplan_anchors import archive_results
from entrance_ranker import EntranceRanker
from entrance_transfer_model import BlendedEntranceRanker, EntranceTransferModel
from evaluate_local_geometry import read_split, score, write_plans
from placement_data import envelope_frame, to_plan_local
from retest_layout_views import WEIGHTS, learned_predictions, mix_geometries, prepare_geometries
from retest_polygons import fits_available_space, polygon_parts
from retest_room_connections import apply as fit_room_gaps, rank as prior_rank, summarize as prior_summary
from retest_room_dimensions import apply as fit_room_dimensions
from retest_room_graph import area_policy, fit_areas
from room_gap_model import RoomGapModel
from spatial_layout_prior import LayoutPrior, entrance_region, measurements
from layout_template_prior import LayoutTemplatePrior, OrientedTemplatePrior
from layout_view_model import LayoutViewModel
from verify_placement_retest import verify


METHODS = {"current_renderer": (False, False), "transfer_ranker": (True, False),
           "fit_door_sizes": (False, True), "transfer_ranker_and_sizes": (True, True)}


def entrance_metrics(request, layout, reference):
    _, frame = envelope_frame(request)
    source = {item["id"]: shape(item["geometry"]) for item in reference["entrances"]}
    generated = {item["id"]: shape(item["geometry"]) for item in layout["entrances"]}
    area_errors, overlaps = [], []
    for door in request["entrances"]:
        identity = door["id"]
        expected, observed = source[identity], generated[identity]
        area = measurements(request, door, frame)[2] * frame[2] * frame[3]
        area_errors.append(100 * abs(observed.area / area - 1))
        overlaps.append(observed.intersection(expected).area / observed.union(expected).area)
    return area_errors, overlaps


def quick_door_scores(prepared, ranker):
    hits, errors = 0, []
    for request, reference, prediction in prepared[0]:
        _, frame, grid, spaces, _, neighbors = prediction
        diagonal = math.hypot(*frame[2:])
        expected = {item["id"]: shape(item["geometry"]) for item in reference["entrances"]}
        occupied = unary_union([])
        for index in range(len(request["rooms"]), len(spaces)):
            size = measurements(request, spaces[index], frame)
            ranked = ranker(request, prediction, index, size, None, occupied)
            if ranked is None:
                guesses, weights = neighbors[index]
                ranked = entrance_region(grid, guesses, weights, None, size, occupied)
            region, point = ranked
            world = Point(to_plan_local([point], frame)[0])
            target = expected[spaces[index]["id"]]
            hits += int(target.covers(world))
            errors.append(100 * target.distance(world) / diagonal)
            occupied = occupied.union(region)
    return {"hits": hits, "count": len(errors), "mean_error_pct_diagonal": mean(errors) if errors else None}


def finish_room_geometry(rows, rendered, gap_model):
    sized = fit_areas(rows, rendered)
    balanced = area_policy(rows, sized, "balance_shared_boundaries", None)
    adjusted = fit_room_dimensions(rows, balanced, "fit_requested_dimensions", None)
    return fit_room_gaps(rows, adjusted, "learned_gap_fit_with_translation", gap_model)


def fit_door(geometry, anchor, size, envelope, occupied):
    width, depth, area = size
    original_error = abs(geometry.area / area - 1)
    if original_error < 0.035 or not geometry.covers(anchor):
        return geometry
    x0, y0, x1, y1 = geometry.bounds
    if x1 - x0 <= 0 or y1 - y0 <= 0:
        return geometry
    free = envelope.difference(unary_union(occupied))
    scale_by_extent = np.clip(np.log((width / (x1 - x0), depth / (y1 - y0))), -0.35, 0.45)
    scale_by_area = np.full(2, np.clip(math.log(area / geometry.area) / 2, -0.33, 0.40))
    wall_point = nearest_points(anchor, envelope.boundary)[1]
    best, error = geometry, original_error
    for factors in (scale_by_extent, scale_by_area):
        for fraction in (0.6, 1.0, 1.4):
            x_factor, y_factor = np.exp(factors * fraction)
            for origin in (anchor, wall_point):
                candidate = scale(geometry, x_factor, y_factor, origin=origin).intersection(free)
                component = max((polygon for polygon in polygon_parts(candidate) if polygon.covers(anchor)), key=lambda part: part.area, default=None)
                if component is None:
                    continue
                actual_error = abs(component.area / area - 1)
                if actual_error >= error - 0.005:
                    continue
                x0, y0, x1, y1 = component.bounds
                if x1 - x0 > 1.25 * width or y1 - y0 > 1.25 * depth:
                    continue
                if component.intersection(geometry).area < 0.60 * component.union(geometry).area:
                    continue
                if fits_available_space(component, envelope, occupied):
                    best, error = component, actual_error
    return best


def fit_door_sizes(rows, results):
    outputs = []
    for row, result in zip(rows, results, strict=True):
        layout, metrics = result
        if metrics.get("renderer_fallback"):
            outputs.append(result)
            continue
        request = json.loads(row["prompt"][-1]["content"])
        envelope, frame = envelope_frame(request)
        if not envelope.is_valid:
            outputs.append(result)
            continue
        fixed_rooms = [shape(room["geometry"]) for room in layout["rooms"]]
        doors = [shape(door["geometry"]) for door in layout["entrances"]]
        rendered = list(layout["entrances"])
        for index, doorway in enumerate(request["entrances"]):
            width, depth, area = measurements(request, doorway, frame)
            size = width * frame[2], depth * frame[3], area * frame[2] * frame[3]
            anchor = Point(metrics["points"][len(fixed_rooms) + index]["point"])
            occupied = fixed_rooms + doors[:index] + doors[index + 1:]
            try:
                fitted = fit_door(doors[index], anchor, size, envelope, occupied)
            except (ValueError, GEOSException):
                continue
            if fitted is not doors[index]:
                doors[index] = fitted
                rendered[index] = {**rendered[index], "geometry": mapping(fitted)}
        outputs.append(({**layout, "entrances": rendered}, metrics))
    return outputs


def summarize(rows, results):
    errors, overlaps = [], []
    for row, (layout, _) in zip(rows, results, strict=True):
        request = json.loads(row["prompt"][-1]["content"])
        reference = json.loads(row["completion"][0]["content"])
        area_error, overlap = entrance_metrics(request, layout, reference)
        errors.extend(area_error)
        overlaps.extend(overlap)
    return {**prior_summary(rows, results), "mean_requested_entrance_area_error_pct": mean(errors) if errors else None,
            "mean_entrance_polygon_iou": mean(overlaps) if overlaps else None}


def rank(metrics):
    spatial, value = prior_rank(metrics)
    return spatial, (value + 0.35 * metrics["entrances_in_reference"] / max(metrics["entrances"], 1)
                     - 0.003 * (metrics["mean_entrance_distance_to_reference_pct_diagonal"] or 0)
                     + 0.17 * (metrics["mean_entrance_polygon_iou"] or 0)
                     - 0.0007 * (metrics["mean_requested_entrance_area_error_pct"] or 0))


def run(args):
    if args.output_dir.exists() or args.model_archive.exists():
        raise FileExistsError("Use new output paths for the report and models")
    torch.set_num_threads(2)
    holdouts = args.bundle if args.bundle.exists() else args.early_holdouts
    if holdouts is None:
        raise FileNotFoundError(args.bundle)
    with ZipFile(holdouts) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        calibration = read_split(archive, "calibration-layouts.jsonl", "val", manifest["calibration_count"], manifest["calibration_sha256"])
        fixed = read_split(archive, "test.jsonl", "test", manifest["test_count"], manifest["test_sha256"])
        audit = read_split(archive, "audit-layouts.jsonl", "test", manifest["audit_count"], manifest["audit_sha256"])
    prior, previous = LayoutPrior(args.prior), LayoutPrior(args.previous_prior)
    placement = LayoutViewModel(args.placement_weights, prior)
    original = LayoutTemplatePrior(previous)
    expanded = OrientedTemplatePrior(prior, orientation_penalty=0.025)
    old_ranker = EntranceRanker(args.entrance, previous)
    gap_model = RoomGapModel(args.gaps)

    def prepare(rows):
        geometry = prepare_geometries(rows, original, expanded)
        return mix_geometries(geometry, learned_predictions(geometry, placement), WEIGHTS["learned_rooms_and_entrances"])

    def render(rows, prepared, ranker):
        return finish_room_geometry(rows, score(rows, *prepared, ranker, 1.25), gap_model)

    print(f"Preparing current geometry for {len(calibration)} calibration plans", flush=True)
    prepared = prepare(calibration)
    before = render(calibration, prepared, old_ranker)
    if args.wait_for_weights and not args.weights.exists():
        print("Waiting for the transferred entrance checkpoint", flush=True)
        deadline = time.monotonic() + args.wait_for_weights
        while not args.weights.exists() and time.monotonic() < deadline:
            time.sleep(2)
        time.sleep(2)
    transfer = EntranceTransferModel(args.weights)
    with ZipFile(args.bundle) as archive:
        trained_manifest = json.loads(archive.read("manifest.json"))
    if any(manifest[key] != trained_manifest[key] for key in ("calibration_sha256", "audit_sha256", "test_sha256")):
        raise ValueError("Staged holdouts differ from the final data bundle")
    if (transfer.metadata["rplan_training_ids_sha256"] != trained_manifest["rplan_training_ids_sha256"]
            or transfer.metadata["test_sha256"] != manifest["test_sha256"]):
        raise ValueError("Entrances were trained on a different dataset or fixed test")
    blends = {weight: BlendedEntranceRanker(args.entrance, previous, transfer, weight) for weight in (0.45, 0.85, 1.0)}
    quick_scores = {weight: quick_door_scores(prepared, ranker) for weight, ranker in {0.0: old_ranker, **blends}.items()}
    weight = max(blends, key=lambda k: (quick_scores[k]["hits"] / max(quick_scores[k]["count"], 1)
                                       - 0.018 * (quick_scores[k]["mean_error_pct_diagonal"] or 0)))
    new_ranker = blends[weight]
    print(f"Entrance-only calibration, selected transfer weight {weight}: {json.dumps(quick_scores)}", flush=True)
    candidate = render(calibration, prepared, new_ranker)
    scores = {}
    for method, (replace_ranker, resize) in METHODS.items():
        result = candidate if replace_ranker else before
        scores[method] = summarize(calibration, fit_door_sizes(calibration, result) if resize else result)
        print(f"Calibration {method}: {json.dumps(scores[method])}", flush=True)
    selected = max(scores, key=lambda key: rank(scores[key]))
    replace_ranker, resize = METHODS[selected]
    print(f"Selected {selected} on calibration only", flush=True)

    with ZipFile(args.previous_report) as archive:
        prior_report = json.loads(archive.read("summary.json"))
        if (prior_report["summary"]["selected_inference"] != "learned_gap_fit_with_translation"
                or prior_report["summary"]["test_sha256"] != manifest["test_sha256"]):
            raise ValueError("The preceding report must cover the fixed test and current renderer")
        fixed_before = archive_results(fixed, archive, prior_report["plans"])

    def selected_results(rows, before, inputs=None):
        if replace_ranker:
            before = render(rows, inputs if inputs is not None else prepare(rows), new_ranker)
        return fit_door_sizes(rows, before) if resize else before

    fixed_after = selected_results(fixed, fixed_before)
    audit_inputs = prepare(audit)
    audit_before = render(audit, audit_inputs, old_ranker)
    audit_after = selected_results(audit, audit_before, audit_inputs)
    summary = {"selected_inference": selected, "transfer_weight": weight if replace_ranker else 0.0,
               "calibration": scores, "entrance_only_calibration": quick_scores, "calibration_examples": len(calibration),
               "calibration_sha256": manifest["calibration_sha256"], "test_examples": len(fixed), "test_sha256": manifest["test_sha256"],
               "audit_sha256": manifest["audit_sha256"], "resplan_training_layouts": int(transfer.metadata["resplan_layouts"]),
               "rplan_training_layouts": int(transfer.metadata["rplan_layouts"]), "resplan_entrances": int(transfer.metadata["resplan_entrances"]),
               "rplan_entrances": int(transfer.metadata["rplan_entrances"]), "previous_workflow": summarize(fixed, fixed_before),
               "selected_workflow": summarize(fixed, fixed_after), "fresh_audit": {"examples": len(audit),
               "previous_geometry_only": summarize(audit, audit_before), "selected_geometry_only": summarize(audit, audit_after)}}
    args.output_dir.mkdir(parents=True, exist_ok=False)
    audit_dir = args.output_dir / "fresh-audit"
    audit_dir.mkdir()
    payload = {"summary": summary, "plans": write_plans(args.output_dir, fixed, fixed_after),
               "fresh_audit_plans": write_plans(audit_dir, audit, audit_after)}
    (args.output_dir / "summary.json").write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    path = shutil.make_archive(str(args.output_dir), "zip", args.output_dir)
    verify(args.bundle, path, audit=True)
    added = ("entrance_ranker.py", "entrance_transfer_data.py", "entrance_transfer_model.py", "retest_entrance_transfer.py", "verify_placement_retest.py")
    with ZipFile(args.previous_models) as packed, ZipFile(args.model_archive, "x", ZIP_DEFLATED) as destination:
        for name in packed.namelist():
            if name not in added:
                destination.writestr(name, packed.read(name))
        for name in added:
            destination.write(Path(__file__).with_name(name), name)
        destination.write(args.weights, "entrance-transfer.safetensors")
        destination.writestr("entrance-transfer-configuration.json", json.dumps({"method": selected, "transfer_weight": summary["transfer_weight"]}, indent=2) + "\n")
    print(json.dumps({"fixed_previous": summary["previous_workflow"], "fixed_new": summary["selected_workflow"],
                      "fresh_audit": summary["fresh_audit"], "archive": path}), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("bundle", "prior", "previous-prior", "placement-weights", "entrance", "gaps", "weights", "previous-report",
                 "previous-models", "output-dir", "model-archive"):
        parser.add_argument(f"--{name}", required=True, type=Path)
    parser.add_argument("--wait-for-weights", type=int, default=0)
    parser.add_argument("--early-holdouts", type=Path, help="Allow baseline rendering while the final training import runs")
    run(parser.parse_args())


if __name__ == "__main__":
    main()
