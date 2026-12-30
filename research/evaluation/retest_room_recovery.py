"""Calibrate budgeted room-area recovery and evaluate the selected floor plans."""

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
from shapely.affinity import affine_transform
from shapely.errors import GEOSException
from shapely.geometry import Point, box, mapping, shape
from shapely.ops import unary_union

from calibrate_rplan_anchors import archive_results, recover_polygons
from evaluate_local_geometry import quality, read_split, score, write_plans
from placement_data import GRID_MAX, envelope_frame, to_grid
from retest_layout_views import WEIGHTS, learned_predictions, mix_geometries, prepare_geometries
from retest_placement_continuation import layout_overlap
from retest_polygons import fits_available_space, polygon_parts
from retest_rplan_transfer import EntranceRanker, LayoutPrior, LayoutTemplatePrior, LayoutViewModel, OrientedTemplatePrior
from retest_spatial_placement import summarize_workflow
from room_recovery_model import RoomRecoveryModel
from spatial_layout_prior import RESOLUTION, STEP, X, Y, measurements
from verify_placement_retest import verify


STYLES = {"current_renderer": None, "fit_requested_area": False, "neural_boundary_recovery": True}


def fit_piece(patch, room, remaining):
    if patch.area <= remaining:
        return patch
    low, high = 0.0, 3 * STEP
    candidate = None
    for _ in range(8):
        radius = (high + low) / 2
        smaller = patch.intersection(room.buffer(radius, join_style="mitre"))
        if smaller.area <= remaining:
            low = radius
            candidate = smaller
        else:
            high = radius
    return candidate


def expand_room(room, shape_budget, vacant, other_rooms, inside, size, kind, model):
    minimum_x, minimum_y, maximum_x, maximum_y = room.bounds
    width, depth, fraction = size
    desired = fraction * GRID_MAX**2
    remaining = min(desired - room.area, 0.22 * desired)
    if remaining <= 0.12 * STEP**2:
        return room
    pad_x = max(0.4 * STEP, (width * GRID_MAX * shape_budget - (maximum_x - minimum_x)) / 2)
    pad_y = max(0.4 * STEP, (depth * GRID_MAX * shape_budget - (maximum_y - minimum_y)) / 2)
    limit = box(minimum_x - pad_x, minimum_y - pad_y, maximum_x + pad_x, maximum_y + pad_y)
    available = vacant.intersection(limit).intersection(room.buffer(1.6 * STEP, join_style="mitre"))
    if available.area <= 0.12 * STEP**2:
        return room

    x0, y0, x1, y1 = available.bounds
    yy, xx = np.mgrid[max(0, math.floor(y0 / STEP)):min(RESOLUTION, math.ceil(y1 / STEP)),
                      max(0, math.floor(x0 / STEP)):min(RESOLUTION, math.ceil(x1 / STEP))]
    cells = np.column_stack((yy.ravel(), xx.ravel()))
    confidence = np.ones(len(cells), dtype=np.float32)
    room_mask = contains_xy(room, X, Y)
    if model and room_mask.any():
        confidence = model.predict(room_mask, other_rooms, inside, size, kind, cells)
    frontier = []
    for (y, x), likelihood in zip(cells, confidence, strict=True):
        if likelihood < 0.26:
            continue
        tile = box(x * STEP, y * STEP, (x + 1) * STEP, (y + 1) * STEP)
        for part in polygon_parts(tile.intersection(available)):
            if part.area > 0.05 * STEP**2:
                contact = room.boundary.intersection(part.boundary).length / STEP
                rank = 0.55 * contact + likelihood - part.centroid.distance(room) / STEP
                frontier.append((rank, part))
    frontier.sort(key=lambda pair: -pair[0])
    grown = room
    for _, piece in frontier:
        if remaining <= 0.06 * STEP**2:
            break
        if grown.boundary.intersection(piece.boundary).length <= 1e-7:
            continue
        fitted = fit_piece(piece, grown, remaining)
        if fitted is None or fitted.area <= 0.02 * STEP**2:
            continue
        merged = grown.union(fitted)
        if merged.geom_type == "Polygon" and merged.is_valid and merged.covers(grown):
            remaining -= merged.area - grown.area
            grown = merged
    return grown


def update_one(request, reference, layout, metrics, model):
    if metrics.get("renderer_fallback"):
        return layout, metrics
    envelope, frame = envelope_frame(request)
    min_x, min_y, width, depth = frame
    grid = to_grid(envelope, frame)
    if not grid.is_valid:
        return layout, metrics
    world_rooms = [shape(room["geometry"]) for room in layout["rooms"]]
    world_entrances = [shape(room["geometry"]) for room in layout["entrances"]]
    original = [to_grid(room, frame) for room in world_rooms]
    entrances = [to_grid(room, frame) for room in world_entrances]
    vacant = grid.difference(unary_union(original + entrances))
    inside = contains_xy(grid, X, Y)
    used = ~contains_xy(vacant, X, Y) & inside
    sizes = [measurements(request, room, frame) for room in request["rooms"]]
    ordered = sorted(range(len(original)), key=lambda index: (original[index].area / (sizes[index][2] * GRID_MAX**2), index))
    transform = (width / GRID_MAX, 0, 0, depth / GRID_MAX, min_x, min_y)
    result = list(layout["rooms"])
    for index in ordered:
        room = original[index]
        other = used & ~contains_xy(room, X, Y)
        expanded = expand_room(room, 1.04, vacant, other, inside, sizes[index], request["rooms"][index]["type"], model)
        if expanded.area <= room.area + 1e-7:
            continue
        geometry = affine_transform(expanded, transform)
        if not geometry.is_valid or not geometry.covers(Point(metrics["points"][index]["point"])):
            continue
        if not fits_available_space(geometry, envelope, world_rooms[:index] + world_rooms[index + 1:] + world_entrances):
            continue
        world_rooms[index] = geometry
        vacant = vacant.difference(expanded)
        used |= contains_xy(expanded, X, Y)
        result[index] = {**result[index], "geometry": mapping(geometry)}
    updated = {**layout, "rooms": result}
    return updated, {**metrics, "room_polygon_iou": layout_overlap(updated, reference)}


def update(rows, baseline, method, model):
    if STYLES[method] is None:
        return baseline
    results = []
    for row, (layout, metrics) in zip(rows, baseline, strict=True):
        request = json.loads(row["prompt"][-1]["content"])
        reference = json.loads(row["completion"][0]["content"])
        try:
            result = update_one(request, reference, layout, metrics, model if STYLES[method] else None)
        except (ValueError, GEOSException):
            result = layout, metrics
        results.append(result)
    return results


def summarize(rows, results):
    errors = []
    for row, (layout, _) in zip(rows, results, strict=True):
        request = json.loads(row["prompt"][-1]["content"])
        _, frame = envelope_frame(request)
        for room, generated in zip(request["rooms"], layout["rooms"], strict=True):
            area = measurements(request, room, frame)[2] * frame[2] * frame[3]
            errors.append(abs(shape(generated["geometry"]).area / area - 1) * 100)
    return {**summarize_workflow(results), "mean_requested_room_area_error_pct": mean(errors)}


def run(args):
    if args.output_dir.exists() or args.model_archive.exists():
        raise FileExistsError("Choose unused paths for the report and model package")
    torch.set_num_threads(2)
    with ZipFile(args.bundle) as bundle:
        manifest = json.loads(bundle.read("manifest.json"))
        calibration = read_split(bundle, "calibration-layouts.jsonl", "val", manifest["calibration_count"], manifest["calibration_sha256"])
        fixed = read_split(bundle, "test.jsonl", "test", manifest["test_count"], manifest["test_sha256"])
        audit = read_split(bundle, "audit-layouts.jsonl", "test", manifest["audit_count"], manifest["audit_sha256"])
    prior, previous = LayoutPrior(args.prior), LayoutPrior(args.previous_prior)
    seed = LayoutViewModel(args.placement_weights, prior)
    original = LayoutTemplatePrior(previous)
    expanded = OrientedTemplatePrior(prior, orientation_penalty=0.025)
    ranker = EntranceRanker(args.entrance, previous)

    def current(rows):
        prepared = prepare_geometries(rows, original, expanded)
        base = mix_geometries(prepared, learned_predictions(prepared, seed), WEIGHTS["learned_rooms_and_entrances"])
        return recover_polygons(rows, score(rows, *base, ranker, 1.25), None, "recover_room_area")

    print(f"Scoring the current renderer on {len(calibration)} calibration plans", flush=True)
    calibration_before = current(calibration)
    if not args.weights.exists() and args.wait_for_weights:
        print("Waiting for the boundary recovery checkpoint", flush=True)
        deadline = time.monotonic() + args.wait_for_weights
        while time.monotonic() < deadline and not args.weights.exists():
            time.sleep(2)
        time.sleep(2)
    model = RoomRecoveryModel(args.weights)
    if (model.metadata["rplan_training_ids_sha256"] != manifest["rplan_training_ids_sha256"]
            or model.metadata["test_sha256"] != manifest["test_sha256"]):
        raise ValueError("Boundary checkpoint does not match the verified training bundle")
    scores = {}
    for method in STYLES:
        scores[method] = summarize(calibration, update(calibration, calibration_before, method, model))
        print(f"Calibration {method}: {json.dumps(scores[method])}", flush=True)
    selection = max(scores, key=lambda name: quality(scores[name]))
    print(f"Selected {selection} on calibration only", flush=True)

    with ZipFile(args.previous_report) as archive:
        report = json.loads(archive.read("summary.json"))
        if (report["summary"]["test_sha256"] != manifest["test_sha256"]
                or report["summary"]["selected_inference"] != "recover_room_area"):
            raise ValueError("The previous report must cover the same fixed test and renderer")
        fixed_before = archive_results(fixed, archive, report["plans"])
    fixed_after = update(fixed, fixed_before, selection, model)
    audit_before = current(audit)
    audit_after = update(audit, audit_before, selection, model)
    summary = {"selected_inference": selection, "calibration": scores, "calibration_examples": len(calibration),
               "calibration_sha256": manifest["calibration_sha256"], "test_examples": len(fixed), "test_sha256": manifest["test_sha256"],
               "audit_sha256": manifest["audit_sha256"], "rplan_training_layouts": int(model.metadata["rplan_layouts"]),
               "resplan_training_layouts": int(model.metadata["resplan_layouts"]), "boundary_training_examples": int(model.metadata["training_examples"]),
               "previous_workflow": summarize(fixed, fixed_before), "selected_workflow": summarize(fixed, fixed_after),
               "fresh_audit": {"examples": len(audit), "previous_geometry_only": summarize(audit, audit_before),
                               "selected_geometry_only": summarize(audit, audit_after)}}
    args.output_dir.mkdir(parents=True, exist_ok=False)
    audit_dir = args.output_dir / "fresh-audit"
    audit_dir.mkdir()
    payload = {"summary": summary, "plans": write_plans(args.output_dir, fixed, fixed_after),
               "fresh_audit_plans": write_plans(audit_dir, audit, audit_after)}
    (args.output_dir / "summary.json").write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    report_path = shutil.make_archive(str(args.output_dir), "zip", args.output_dir)
    verify(args.bundle, report_path, audit=True)
    with ZipFile(args.previous_models) as previous_models, ZipFile(args.model_archive, "x", ZIP_DEFLATED) as archive:
        for name in previous_models.namelist():
            archive.writestr(name, previous_models.read(name))
        archive.write(args.weights, "room-recovery.safetensors")
        for name in ("room_recovery_model.py", "retest_room_recovery.py"):
            archive.write(Path(__file__).with_name(name), name)
        archive.writestr("room-recovery-configuration.json", json.dumps({"selected_inference": selection}, indent=2) + "\n")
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
