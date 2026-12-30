"""Calibrate graph-based room placement and test the selected floor plans."""

import argparse
import json
import shutil
import time
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import torch
import numpy as np
from shapely.affinity import affine_transform
from shapely.errors import GEOSException
from shapely.geometry import Point, box, mapping, shape

from calibrate_rplan_anchors import archive_results, recover_polygons
from evaluate_local_geometry import quality, read_split, score, write_plans
from layout_view_model import mix_learned_view
from placement_data import GRID_MAX, envelope_frame, to_grid
from retest_layout_views import WEIGHTS, learned_predictions, mix_geometries, prepare_geometries
from retest_placement_continuation import layout_overlap
from retest_polygons import fits_available_space
from retest_room_recovery import summarize, update
from retest_rplan_transfer import EntranceRanker, LayoutPrior, LayoutTemplatePrior, LayoutViewModel, OrientedTemplatePrior
from room_graph_model import RoomGraphModel, graph
from spatial_layout_prior import RESOLUTION, STEP, measurements
from verify_placement_retest import verify


METHODS = {"current_renderer": (0.0, 0.0, False), "graph_centers": (0.0, 0.55, False),
           "graph_masks_and_centers": (0.26, 0.55, False), "trim_oversized_rooms": (0.0, 0.0, True),
           "graph_and_area_fit": (0.26, 0.55, True)}
BALANCE_METHODS = ("current_renderer", "trim_oversized_rooms", "balance_shared_boundaries", "graph_guided_balance")


def fit_areas(rows, rendered):
    recovered = recover_polygons(rows, rendered, None, "recover_room_area")
    return update(rows, recovered, "fit_requested_area", None)


def trim_room(room, anchor, budget):
    if room.geom_type != "Polygon" or room.area - budget <= 0.18 * STEP**2 or room.area <= budget * 1.025:
        return room
    low, high = 0.0, min(0.8 * STEP, anchor.distance(room.boundary) * 0.75)
    best = room
    for _ in range(8):
        radius = (low + high) / 2
        geometry = room.buffer(-radius, join_style="mitre")
        if (geometry.geom_type == "Polygon" and geometry.is_valid and geometry.area >= budget
                and geometry.covers(anchor) and geometry.difference(room).area <= room.area * 1e-9):
            low = radius
            best = geometry
        else:
            high = radius
    return best


def trim_rooms(rows, baseline):
    results = []
    for row, (layout, report) in zip(rows, baseline, strict=True):
        if report.get("renderer_fallback"):
            results.append((layout, report))
            continue
        request = json.loads(row["prompt"][-1]["content"])
        reference = json.loads(row["completion"][0]["content"])
        _, frame = envelope_frame(request)
        min_x, min_y, width, height = frame
        frame_transform = (width / GRID_MAX, 0, 0, height / GRID_MAX, min_x, min_y)
        rooms = []
        for index, (room, requirement) in enumerate(zip(layout["rooms"], request["rooms"], strict=True)):
            original = shape(room["geometry"])
            point = Point(report["points"][index]["point"])
            try:
                grid = to_grid(original, frame)
                budget = measurements(request, requirement, frame)[2] * GRID_MAX**2
                trimmed = trim_room(grid, to_grid(point, frame), budget)
                if trimmed.area < grid.area - 1e-6:
                    geometry = affine_transform(trimmed, frame_transform)
                    if geometry.is_valid and geometry.covers(point) and geometry.difference(original).area <= original.area * 1e-9:
                        room = {**room, "geometry": mapping(geometry)}
            except (ValueError, GEOSException):
                pass
            rooms.append(room)
        refined = {**layout, "rooms": rooms}
        results.append((refined, {**report, "room_polygon_iou": layout_overlap(refined, reference)}))
    return results


def shift_boundary(donor, receiver, donor_point, receiver_point, target, limit):
    if donor.boundary.intersection(receiver.boundary).length < 0.30 * STEP:
        return donor, receiver, None
    low, high = 0.0, 0.80 * STEP
    best = donor, receiver, None
    for _ in range(8):
        radius = (low + high) / 2
        patch = donor.intersection(receiver.buffer(radius, join_style="mitre")).intersection(limit)
        if patch.is_empty or patch.area <= 1e-8:
            low = radius
            continue
        if patch.area > target:
            high = radius
            continue
        shrunk, grown = donor.difference(patch), receiver.union(patch)
        if (shrunk.geom_type == grown.geom_type == "Polygon" and shrunk.is_valid and grown.is_valid
                and shrunk.covers(donor_point) and grown.covers(receiver_point)
                and shrunk.intersection(grown).area < 1e-8):
            best = shrunk, grown, patch
            low = radius
        else:
            high = radius
    return best


def balance_one(row, baseline, model):
    layout, report = baseline
    if report.get("renderer_fallback"):
        return baseline
    request = json.loads(row["prompt"][-1]["content"])
    reference = json.loads(row["completion"][0]["content"])
    envelope, frame = envelope_frame(request)
    min_x, min_y, width, depth = frame
    transform = (width / GRID_MAX, 0, 0, depth / GRID_MAX, min_x, min_y)
    original = [shape(room["geometry"]) for room in layout["rooms"]]
    polygons = [to_grid(room, frame) for room in original]
    anchors = [to_grid(Point(entry["point"]), frame) for entry in report["points"][:len(polygons)]]
    sizes = [measurements(request, room, frame) for room in request["rooms"]]
    desired = [size[2] * GRID_MAX**2 for size in sizes]
    excess = [polygon.area - area for polygon, area in zip(polygons, desired, strict=True)]
    adjacency = graph(request)[:len(polygons), :len(polygons)]
    masks = model.predict(request)[0] if model else None
    changed = set()
    pairs = sorted(((donor, receiver) for donor, receiver in zip(*np.nonzero(adjacency > 0), strict=True)
                    if excess[donor] > 0.0 and excess[receiver] < 0.0),
                   key=lambda pair: -(min(excess[pair[0]], -excess[pair[1]]) * adjacency[pair]))
    for donor, receiver in pairs:
        target = min(excess[donor], -excess[receiver], 0.10 * desired[donor], 0.10 * desired[receiver])
        if target < 0.10 * STEP**2:
            continue
        x0, y0, x1, y1 = polygons[receiver].bounds
        pad_x = max(0.25 * STEP, (1.08 * sizes[receiver][0] * GRID_MAX - (x1 - x0)) / 2)
        pad_y = max(0.25 * STEP, (1.08 * sizes[receiver][1] * GRID_MAX - (y1 - y0)) / 2)
        allowed = box(x0 - pad_x, y0 - pad_y, x1 + pad_x, y1 + pad_y)
        shrunken, grown, patch = shift_boundary(polygons[donor], polygons[receiver], anchors[donor], anchors[receiver], target, allowed)
        if patch is None or patch.area < 0.07 * STEP**2:
            continue
        if masks is not None:
            probe = patch.representative_point()
            x, y = np.clip((np.array([probe.x, probe.y]) / STEP).astype(int), 0, RESOLUTION - 1)
            if masks[receiver, y, x] + 0.09 < masks[donor, y, x]:
                continue
        polygons[donor], polygons[receiver] = shrunken, grown
        excess[donor] -= patch.area
        excess[receiver] += patch.area
        changed.update((donor, receiver))
    if not changed:
        return baseline
    rooms = list(layout["rooms"])
    world_rooms = list(original)
    for index in changed:
        geometry = affine_transform(polygons[index], transform)
        if not geometry.is_valid or not geometry.covers(Point(report["points"][index]["point"])):
            return baseline
        world_rooms[index] = geometry
        rooms[index] = {**rooms[index], "geometry": mapping(geometry)}
    entrances = [shape(entrance["geometry"]) for entrance in layout["entrances"]]
    if any(not fits_available_space(world_rooms[index], envelope, world_rooms[:index] + world_rooms[index + 1:] + entrances)
           for index in changed):
        return baseline
    updated = {**layout, "rooms": rooms}
    return updated, {**report, "room_polygon_iou": layout_overlap(updated, reference)}


def area_policy(rows, baseline, method, model):
    if method == "current_renderer":
        return baseline
    if method == "trim_oversized_rooms":
        return trim_rooms(rows, baseline)
    results = []
    for row, old in zip(rows, baseline, strict=True):
        try:
            results.append(balance_one(row, old, model if method == "graph_guided_balance" else None))
        except (ValueError, GEOSException):
            results.append(old)
    return trim_rooms(rows, results)


def graph_layouts(rows, prepared, additional, ranker, baseline, mask_weight, center_weight):
    previous, fallbacks = prepared
    predictions = [(request, reference, mix_learned_view(request, prediction, learned, mask_weight, 0.0, room_center_weight=center_weight))
                   for (request, reference, prediction), learned in zip(previous, additional, strict=True)]
    entrances = [prediction for _, _, prediction in previous]
    rendered = score(rows, predictions, fallbacks, ranker, 1.25, entrance_predictions=entrances)
    refined = fit_areas(rows, rendered)
    return [old if report.get("renderer_fallback") else (layout, report)
            for old, (layout, report) in zip(baseline, refined, strict=True)]


def rank(metrics):
    spatial, value = quality(metrics)
    return spatial, value - 0.0011 * metrics["mean_requested_room_area_error_pct"]


def run(args):
    if args.output_dir.exists() or args.model_archive.exists():
        raise FileExistsError("Choose unused paths for the report and model archive")
    torch.set_num_threads(2)
    with ZipFile(args.bundle) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        calibration = read_split(archive, "calibration-layouts.jsonl", "val", manifest["calibration_count"], manifest["calibration_sha256"])
        fixed = read_split(archive, "test.jsonl", "test", manifest["test_count"], manifest["test_sha256"])
        audit = read_split(archive, "audit-layouts.jsonl", "test", manifest["audit_count"], manifest["audit_sha256"])
    prior, previous_prior = LayoutPrior(args.prior), LayoutPrior(args.previous_prior)
    existing = LayoutViewModel(args.placement_weights, prior)
    original = LayoutTemplatePrior(previous_prior)
    expanded = OrientedTemplatePrior(prior, orientation_penalty=0.025)
    ranker = EntranceRanker(args.entrance, previous_prior)

    def prepare_current(rows):
        prepared = prepare_geometries(rows, original, expanded)
        return mix_geometries(prepared, learned_predictions(prepared, existing), WEIGHTS["learned_rooms_and_entrances"])

    print(f"Preparing the current renderer on {len(calibration)} calibration plans", flush=True)
    prepared = prepare_current(calibration)
    baseline = fit_areas(calibration, score(calibration, *prepared, ranker, 1.25))
    print(f"Calibration current_renderer: {json.dumps(summarize(calibration, baseline))}", flush=True)
    if not args.weights.exists() and args.wait_for_weights:
        print("Waiting for the graph placement checkpoint", flush=True)
        deadline = time.monotonic() + args.wait_for_weights
        while not args.weights.exists() and time.monotonic() < deadline:
            time.sleep(2)
        time.sleep(2)
    model = RoomGraphModel(args.weights)
    if (model.metadata["rplan_training_ids_sha256"] != manifest["rplan_training_ids_sha256"]
            or model.metadata["test_sha256"] != manifest["test_sha256"]):
        raise ValueError("The graph checkpoint does not match the audited data bundle")

    def predict(geometry):
        return [model.predict(request) for request, _, _ in geometry[0]]

    scores = {}
    if args.balance:
        for name in BALANCE_METHODS:
            scores[name] = summarize(calibration, area_policy(calibration, baseline, name, model))
            print(f"Calibration {name}: {json.dumps(scores[name])}", flush=True)
    else:
        additional = predict(prepared)
        cache = {(0.0, 0.0): baseline}
        for name, (mask, center, trim) in METHODS.items():
            if (mask, center) not in cache:
                cache[mask, center] = graph_layouts(calibration, prepared, additional, ranker, baseline, mask, center)
            results = trim_rooms(calibration, cache[mask, center]) if trim else cache[mask, center]
            scores[name] = summarize(calibration, results)
            if name != "current_renderer":
                print(f"Calibration {name}: {json.dumps(scores[name])}", flush=True)
    choice = max(scores, key=lambda name: rank(scores[name]))
    print(f"Selected {choice} on calibration only", flush=True)

    def selected(rows, before, geometry=None):
        if args.balance:
            return area_policy(rows, before, choice, model)
        mask, center, trim = METHODS[choice]
        after = before
        if mask or center:
            if geometry is None:
                geometry = prepare_current(rows)
            after = graph_layouts(rows, geometry, predict(geometry), ranker, before, mask, center)
        return trim_rooms(rows, after) if trim else after

    with ZipFile(args.previous_report) as archive:
        report = json.loads(archive.read("summary.json"))
        if (report["summary"]["selected_inference"] != "fit_requested_area"
                or report["summary"]["test_sha256"] != manifest["test_sha256"]):
            raise ValueError("The fixed baseline report must cover the same eight plans and area renderer")
        fixed_before = archive_results(fixed, archive, report["plans"])
    fixed_after = selected(fixed, fixed_before)
    audit_geometry = prepare_current(audit)
    audit_before = fit_areas(audit, score(audit, *audit_geometry, ranker, 1.25))
    audit_after = selected(audit, audit_before, audit_geometry)
    summary = {"selected_inference": choice, "calibration": scores, "calibration_examples": len(calibration),
               "calibration_sha256": manifest["calibration_sha256"], "test_examples": len(fixed), "test_sha256": manifest["test_sha256"],
               "audit_sha256": manifest["audit_sha256"], "rplan_training_layouts": int(model.metadata["rplan_layouts"]),
               "resplan_training_layouts": int(model.metadata["resplan_layouts"]), "training_spaces": int(model.metadata["training_spaces"]),
               "previous_workflow": summarize(fixed, fixed_before), "selected_workflow": summarize(fixed, fixed_after),
               "fresh_audit": {"examples": len(audit), "previous_geometry_only": summarize(audit, audit_before),
                               "selected_geometry_only": summarize(audit, audit_after)}}
    args.output_dir.mkdir(parents=True, exist_ok=False)
    audit_dir = args.output_dir / "fresh-audit"
    audit_dir.mkdir()
    payload = {"summary": summary, "plans": write_plans(args.output_dir, fixed, fixed_after),
               "fresh_audit_plans": write_plans(audit_dir, audit, audit_after)}
    (args.output_dir / "summary.json").write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    archive_path = shutil.make_archive(str(args.output_dir), "zip", args.output_dir)
    verify(args.bundle, archive_path, audit=True)
    with ZipFile(args.previous_models) as source, ZipFile(args.model_archive, "x", ZIP_DEFLATED) as output:
        for member in source.namelist():
            if member not in ("layout_view_model.py", "retest_polygons.py", "retest_room_recovery.py", "calibrate_rplan_anchors.py"):
                output.writestr(member, source.read(member))
        for filename in ("layout_view_model.py", "retest_polygons.py", "retest_room_recovery.py", "calibrate_rplan_anchors.py",
                         "room_graph_model.py", "retest_room_graph.py"):
            output.write(Path(__file__).with_name(filename), filename)
        output.write(args.weights, "room-graph.safetensors")
        configuration = {"method": choice, "placement": "previous_renderer"} if args.balance else {"method": choice, "configuration": METHODS[choice]}
        output.writestr("room-graph-configuration.json", json.dumps(configuration, indent=2) + "\n")
    print(json.dumps({"fixed_previous": summary["previous_workflow"], "fixed_new": summary["selected_workflow"],
                      "fresh_audit": summary["fresh_audit"], "archive": archive_path}), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("bundle", "prior", "previous-prior", "placement-weights", "entrance", "weights", "previous-report", "previous-models",
                 "output-dir", "model-archive"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--wait-for-weights", type=int, default=0)
    parser.add_argument("--balance", action="store_true", help="Keep the previous placement anchors and calibrate shared room boundaries")
    run(parser.parse_args())


if __name__ == "__main__":
    main()
