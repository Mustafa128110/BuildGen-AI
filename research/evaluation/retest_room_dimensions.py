"""Compare room dimension refinements on calibration and held-out floor plans."""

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
from shapely import contains_xy
from shapely.affinity import scale
from shapely.errors import GEOSException
from shapely.geometry import Point, mapping, shape
from shapely.ops import unary_union

from calibrate_rplan_anchors import archive_results
from evaluate_local_geometry import quality, read_split, score, write_plans
from placement_data import envelope_frame, to_grid
from retest_layout_views import WEIGHTS, learned_predictions, mix_geometries, prepare_geometries
from retest_placement_continuation import layout_overlap
from retest_polygons import fits_available_space, polygon_parts
from retest_room_graph import area_policy, fit_areas
from retest_room_recovery import summarize
from retest_rplan_transfer import EntranceRanker, LayoutPrior, LayoutTemplatePrior, LayoutViewModel, OrientedTemplatePrior
from room_shape_model import RoomShapeModel
from spatial_layout_prior import STEP, X, Y, measurements
from verify_placement_retest import verify


METHODS = ("previous_renderer", "fit_requested_dimensions", "shape_guided_dimensions")


def errors(polygon, requested):
    x0, y0, x1, y1 = polygon.bounds
    width, depth, area = requested
    extent_error = (abs((x1 - x0) / width - 1) + abs((y1 - y0) / depth - 1)) / 2
    return extent_error, abs(polygon.area / area - 1)


def local_shape_score(model, original, anchor, size, kind, frame, inside):
    normalized = to_grid(original, frame)
    x0, y0, x1, y1 = normalized.bounds
    window = ((X >= x0 - 3 * STEP) & (X <= x1 + 3 * STEP) & (Y >= y0 - 3 * STEP) & (Y <= y1 + 3 * STEP))
    cells = np.argwhere(window & inside)
    if not len(cells):
        return None
    point = to_grid(anchor, frame)
    probabilities = model.predict(cells, (point.x, point.y), size, kind, inside)
    y, x = cells.T
    grid_x, grid_y = X[y, x], Y[y, x]

    def evaluate(polygon):
        active = contains_xy(to_grid(polygon, frame), grid_x, grid_y)
        intersection = probabilities[active].sum()
        return float(intersection / max(1e-6, probabilities.sum() + active.sum() - intersection))

    return evaluate


def refine_room(original, anchor, requested, free, envelope, occupied, shape_score):
    original_extent, original_area = errors(original, requested)
    if original_extent < 0.018 or original.geom_type != "Polygon":
        return original
    x0, y0, x1, y1 = original.bounds
    width, depth, area = requested
    requested_log = np.clip(np.log((width / (x1 - x0), depth / (y1 - y0))), -0.19, 0.19)
    aspect = (requested_log[0] - requested_log[1]) / 2
    area_log = np.clip(math.log(area / original.area) / 2, -0.08, 0.08)
    area_aware = np.array((aspect + area_log, -aspect + area_log))
    initial_shape = shape_score(original) if shape_score else 0.0
    chosen, best = original, original_extent + 0.40 * original_area
    for ratios in (area_aware, requested_log):
        for amount in (0.40, 0.75, 1.0):
            x_factor, y_factor = np.exp(ratios * amount)
            for pivot in (original.centroid, anchor):
                resized = scale(original, x_factor, y_factor, origin=pivot)
                available = resized.intersection(free)
                polygon = max((part for part in polygon_parts(available) if part.covers(anchor)), key=lambda part: part.area, default=None)
                if polygon is None or not polygon.is_valid:
                    continue
                extent_error, area_error = errors(polygon, requested)
                if extent_error > original_extent - 0.008 or area_error > original_area + 0.002:
                    continue
                retained = polygon.intersection(original).area / polygon.union(original).area
                if retained < 0.88:
                    continue
                preference = 0.12 * (initial_shape - shape_score(polygon)) if shape_score else 0.0
                cost = extent_error + 0.40 * area_error + 0.10 * (1 - retained) + preference
                if cost < best and fits_available_space(polygon, envelope, occupied):
                    best, chosen = cost, polygon
    return chosen


def update_plan(row, result, model):
    layout, metrics = result
    if metrics.get("renderer_fallback"):
        return result
    request = json.loads(row["prompt"][-1]["content"])
    reference = json.loads(row["completion"][0]["content"])
    envelope, frame = envelope_frame(request)
    if not envelope.is_valid:
        return result
    _, _, width, depth = frame
    sizes = [measurements(request, room, frame) for room in request["rooms"]]
    requested = [(size[0] * width, size[1] * depth, size[2] * width * depth) for size in sizes]
    rooms = [shape(room["geometry"]) for room in layout["rooms"]]
    entrances = [shape(room["geometry"]) for room in layout["entrances"]]
    inside = contains_xy(to_grid(envelope, frame), X, Y) if model else None
    ordered = sorted(range(len(rooms)), key=lambda index: -errors(rooms[index], requested[index])[0])
    updated = list(layout["rooms"])
    for index in ordered:
        if errors(rooms[index], requested[index])[0] < 0.018:
            continue
        anchor = Point(metrics["points"][index]["point"])
        if not rooms[index].covers(anchor):
            continue
        occupied = rooms[:index] + rooms[index + 1:] + entrances
        free = envelope.difference(unary_union(occupied))
        confidence = (local_shape_score(model, rooms[index], anchor, sizes[index], request["rooms"][index]["type"], frame, inside)
                      if model else None)
        adjusted = refine_room(rooms[index], anchor, requested[index], free, envelope, occupied, confidence)
        if adjusted is not rooms[index]:
            rooms[index] = adjusted
            updated[index] = {**updated[index], "geometry": mapping(adjusted)}
    layout = {**layout, "rooms": updated}
    return layout, {**metrics, "room_polygon_iou": layout_overlap(layout, reference)}


def apply(rows, baseline, method, model):
    if method == "previous_renderer":
        return baseline
    results = []
    for row, result in zip(rows, baseline, strict=True):
        try:
            results.append(update_plan(row, result, model if method == "shape_guided_dimensions" else None))
        except (ValueError, GEOSException):
            results.append(result)
    return results


def metrics(rows, results):
    extent_errors = []
    for row, (layout, _) in zip(rows, results, strict=True):
        request = json.loads(row["prompt"][-1]["content"])
        _, frame = envelope_frame(request)
        _, _, width, depth = frame
        for generated, wanted in zip(layout["rooms"], request["rooms"], strict=True):
            size = measurements(request, wanted, frame)
            requested = size[0] * width, size[1] * depth, size[2] * width * depth
            extent_errors.append(errors(shape(generated["geometry"]), requested)[0])
    return {**summarize(rows, results), "mean_requested_room_dimension_error_pct": 100 * mean(extent_errors)}


def calibration_rank(report):
    spatial, placement = quality(report)
    return spatial, placement - 0.0011 * report["mean_requested_room_area_error_pct"] - 0.0025 * report["mean_requested_room_dimension_error_pct"]


def run(args):
    if args.output_dir.exists() or args.model_archive.exists():
        raise FileExistsError("Choose new paths for the room dimension report and models")
    torch.set_num_threads(2)
    with ZipFile(args.bundle) as bundle:
        manifest = json.loads(bundle.read("manifest.json"))
        calibration = read_split(bundle, "calibration-layouts.jsonl", "val", manifest["calibration_count"], manifest["calibration_sha256"])
        fixed = read_split(bundle, "test.jsonl", "test", manifest["test_count"], manifest["test_sha256"])
        audit = read_split(bundle, "audit-layouts.jsonl", "test", manifest["audit_count"], manifest["audit_sha256"])
    prior, previous = LayoutPrior(args.prior), LayoutPrior(args.previous_prior)
    placement = LayoutViewModel(args.placement_weights, prior)
    original = LayoutTemplatePrior(previous)
    expanded = OrientedTemplatePrior(prior, orientation_penalty=0.025)
    ranker = EntranceRanker(args.entrance, previous)

    def baseline(rows):
        geometry = prepare_geometries(rows, original, expanded)
        prepared = mix_geometries(geometry, learned_predictions(geometry, placement), WEIGHTS["learned_rooms_and_entrances"])
        rendered = fit_areas(rows, score(rows, *prepared, ranker, 1.25))
        return area_policy(rows, rendered, "balance_shared_boundaries", None)

    print(f"Preparing the existing renderer on {len(calibration)} calibration plans", flush=True)
    before = baseline(calibration)
    if not args.weights.exists() and args.wait_for_weights:
        print("Waiting for the trained shape model", flush=True)
        deadline = time.monotonic() + args.wait_for_weights
        while not args.weights.exists() and time.monotonic() < deadline:
            time.sleep(2)
        time.sleep(2)
    model = RoomShapeModel(args.weights)
    if (model.metadata["rplan_training_ids_sha256"] != manifest["rplan_training_ids_sha256"]
            or model.metadata["test_sha256"] != manifest["test_sha256"]):
        raise ValueError("The shape model must match the audited data and fixed holdout")
    scores = {}
    for method in METHODS:
        scores[method] = metrics(calibration, apply(calibration, before, method, model))
        print(f"Calibration {method}: {json.dumps(scores[method])}", flush=True)
    selection = max(scores, key=lambda key: calibration_rank(scores[key]))
    print(f"Selected {selection} on calibration only", flush=True)

    with ZipFile(args.previous_report) as archive:
        report = json.loads(archive.read("summary.json"))
        if (report["summary"]["selected_inference"] != "balance_shared_boundaries"
                or report["summary"]["test_sha256"] != manifest["test_sha256"]):
            raise ValueError("The previous renderer must be verified on the unchanged fixed test")
        fixed_before = archive_results(fixed, archive, report["plans"])
    fixed_after = apply(fixed, fixed_before, selection, model)
    audit_before = baseline(audit)
    audit_after = apply(audit, audit_before, selection, model)
    summary = {"selected_inference": selection, "calibration": scores, "calibration_examples": len(calibration),
               "calibration_sha256": manifest["calibration_sha256"], "test_examples": len(fixed), "test_sha256": manifest["test_sha256"],
               "audit_sha256": manifest["audit_sha256"], "resplan_training_layouts": int(model.metadata["resplan_layouts"]),
               "rplan_training_layouts": int(model.metadata["rplan_layouts"]), "shape_training_examples": int(model.metadata["training_examples"]),
               "previous_workflow": metrics(fixed, fixed_before), "selected_workflow": metrics(fixed, fixed_after),
               "fresh_audit": {"examples": len(audit), "previous_geometry_only": metrics(audit, audit_before),
                               "selected_geometry_only": metrics(audit, audit_after)}}
    args.output_dir.mkdir(parents=True, exist_ok=False)
    audit_dir = args.output_dir / "fresh-audit"
    audit_dir.mkdir()
    payload = {"summary": summary, "plans": write_plans(args.output_dir, fixed, fixed_after),
               "fresh_audit_plans": write_plans(audit_dir, audit, audit_after)}
    (args.output_dir / "summary.json").write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    report_path = shutil.make_archive(str(args.output_dir), "zip", args.output_dir)
    verify(args.bundle, report_path, audit=True)
    with ZipFile(args.previous_models) as existing, ZipFile(args.model_archive, "x", ZIP_DEFLATED) as output:
        for member in existing.namelist():
            if member != "verify_placement_retest.py":
                output.writestr(member, existing.read(member))
        for filename in ("room_shape_model.py", "retest_room_dimensions.py", "verify_placement_retest.py"):
            output.write(Path(__file__).with_name(filename), filename)
        output.write(args.weights, "room-shape.safetensors")
        output.writestr("room-dimensions-configuration.json", json.dumps({"method": selection}, indent=2) + "\n")
    print(json.dumps({"fixed_previous": summary["previous_workflow"], "fixed_new": summary["selected_workflow"],
                      "fresh_audit": summary["fresh_audit"], "archive": report_path}), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("bundle", "prior", "previous-prior", "placement-weights", "entrance", "weights", "previous-report",
                 "previous-models", "output-dir", "model-archive"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--wait-for-weights", type=int, default=0)
    run(parser.parse_args())


if __name__ == "__main__":
    main()
