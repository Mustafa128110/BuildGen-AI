"""Calibrate same-type room assignment and verify full floor-plan outputs."""

import argparse
import json
import math
import shutil
import time
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np
import torch
from scipy.optimize import linear_sum_assignment
from shapely.affinity import scale
from shapely.errors import GEOSException
from shapely.geometry import Point, mapping as map_polygon, shape
from shapely.ops import unary_union

from calibrate_rplan_anchors import archive_results
from entrance_transfer_model import BlendedEntranceRanker, EntranceTransferModel
from evaluate_local_geometry import read_split, score, write_plans
from evaluate_placements import score_placements
from layout_template_prior import LayoutTemplatePrior, OrientedTemplatePrior
from layout_view_model import LayoutViewModel
from placement_data import envelope_frame
from retest_entrance_transfer import finish_room_geometry, fit_door_sizes, rank, summarize
from retest_layout_views import WEIGHTS, learned_predictions, mix_geometries, prepare_geometries
from retest_placement_continuation import layout_overlap
from retest_polygons import fits_available_space, polygon_parts
from retest_room_dimensions import errors as dimension_errors
from room_connections import room_edges
from room_gap_model import RoomGapModel
from room_match_model import RoomMatchModel, context_by_bounds, descriptor
from spatial_layout_prior import ROOM_TYPES, LayoutPrior, layout_context, measurements
from verify_placement_retest import verify


METHODS = {"current_renderer": None, "dimensions_match": (0.0, 0.052),
           "learned_same_type_match": (0.23, 0.052), "strict_learned_match": (0.23, 0.115)}
REFITS = {"current_renderer": None, "area_preserving_refit": 0.0, "learned_room_refit": 0.05}


def remap(request, polygons, fixed_entrances, model, settings):
    weight, change_penalty = settings
    _, frame = envelope_frame(request)
    min_x, min_y, width, depth = frame
    specifications = request["rooms"]
    spaces = specifications + request["entrances"]
    kinds = np.array([room["type"] for room in spaces])
    wanted = np.asarray([measurements(request, room, frame) for room in specifications])
    rooms = len(polygons)
    bounds = (np.asarray([region.bounds for region in polygons + fixed_entrances]) - (min_x, min_y, min_x, min_y)) / (width, depth, width, depth)
    observed = np.column_stack((bounds[:rooms, 2:] - bounds[:rooms, :2], [room.area / (width * depth) for room in polygons]))
    expected_links = layout_context(request, spaces, frame)[:rooms, 2 * len(ROOM_TYPES):]
    contacts = context_by_bounds(bounds, kinds)[:rooms]
    diagonal = math.hypot(width, depth)
    adjacency = room_edges(request)
    mapping = np.arange(rooms)
    for kind in np.unique(kinds[:rooms]):
        group = np.flatnonzero(kinds[:rooms] == kind)
        if len(group) < 2:
            continue
        owners = np.repeat(group, len(group))
        replacements = np.tile(group, len(group))
        relative = abs(observed[replacements] / np.maximum(wanted[owners], 1e-6) - 1)
        size_cost = relative @ np.array([0.26, 0.26, 0.48])
        context_cost = np.abs(expected_links[owners] - contacts[replacements]).mean(axis=1)
        estimates = size_cost + 0.12 * context_cost
        if weight:
            evidence = model.predict(descriptor(wanted, observed, expected_links, contacts, owners, replacements, False)).clip(-4, 4)
            estimates += -weight * evidence / 4
        cost = (estimates + change_penalty * (owners != replacements)).reshape(len(group), len(group))
        rows, columns = linear_sum_assignment(cost)
        if np.array_equal(rows, columns):
            continue
        proposed = mapping.copy()
        proposed[group[rows]] = group[columns]
        touched = group[rows[rows != columns]]
        shape_cost = size_cost.reshape(len(group), len(group))
        if np.trace(shape_cost) - shape_cost[rows, columns].sum() < 0.012 * len(touched):
            continue
        links = [(a, b) for a, b, _ in adjacency if a in touched or b in touched]
        extra_gap = sum(polygons[proposed[a]].distance(polygons[proposed[b]]) - polygons[mapping[a]].distance(polygons[mapping[b]])
                        for a, b in links)
        if links and extra_gap > 0.007 * diagonal * len(links):
            continue
        mapping = proposed
    return mapping


def match_one(row, result, model, settings):
    layout, metrics = result
    if metrics.get("renderer_fallback"):
        return result
    request = json.loads(row["prompt"][-1]["content"])
    reference = json.loads(row["completion"][0]["content"])
    by_id = {room["id"]: room for room in layout["rooms"]}
    originals = [by_id[room["id"]] for room in request["rooms"]]
    parsed_rooms = [shape(room["geometry"]) for room in originals]
    fixed = {door["id"]: shape(door["geometry"]) for door in layout["entrances"]}
    parsed_doors = [fixed[door["id"]] for door in request["entrances"]]
    assignment = remap(request, parsed_rooms, parsed_doors, model, settings)
    moved = int(np.count_nonzero(assignment != np.arange(len(originals))))
    if not moved:
        return result
    placements = {(entry["group"], entry["id"]): entry["point"] for entry in metrics["points"]}
    ordered = [{**room, "geometry": originals[replacement]["geometry"]}
               for room, replacement in zip(originals, assignment, strict=True)]
    points = [placements["rooms", originals[replacement]["id"]] for replacement in assignment]
    points.extend(placements["entrances", door["id"]] for door in request["entrances"])
    checked = sum(parsed_rooms[replacement].covers(Point(points[index])) for index, replacement in enumerate(assignment))
    checked += sum(door.covers(Point(point)) for door, point in zip(parsed_doors, points[len(originals):], strict=True))
    revised = {**layout, "rooms": ordered}
    return revised, {**metrics, "points": score_placements(request, reference, points), "hints_in_assigned_space": int(checked),
                     "room_polygon_iou": layout_overlap(revised, reference), "rooms_reassigned": moved}


def apply(rows, baseline, model, settings):
    if settings is None:
        return baseline
    updated = []
    for row, result in zip(rows, baseline, strict=True):
        try:
            updated.append(match_one(row, result, model, settings))
        except (ValueError, GEOSException):
            updated.append(result)
    return updated


def area_candidates(room, free, anchor, wanted):
    width, depth, target_area = wanted
    x0, y0, x1, y1 = room.bounds
    aspect = np.clip((math.log(width / (x1 - x0)) - math.log(depth / (y1 - y0))) / 2, -0.18, 0.18)
    centroid = room.centroid
    origins = (anchor, centroid) if room.covers(centroid) and centroid.distance(anchor) > min(width, depth) * 0.07 else (anchor,)
    for origin in origins:
        for correction in (0.0, 0.6 * aspect, aspect):
            low, high = -0.17, 0.21
            for iteration in range(7):
                isotropic = 0.0 if iteration == 0 else (low + high) / 2
                clipped = scale(room, math.exp(isotropic + correction), math.exp(isotropic - correction), origin=origin).intersection(free)
                candidate = max((polygon for polygon in polygon_parts(clipped) if polygon.covers(anchor)), key=lambda part: part.area, default=None)
                if candidate is None:
                    high = isotropic
                    continue
                yield candidate
                if candidate.area < target_area:
                    low = isotropic
                else:
                    high = isotropic
                if abs(candidate.area / target_area - 1) < 0.0005:
                    break


def refit_one(row, result, model, learned_weight):
    layout, metrics = result
    if metrics.get("renderer_fallback"):
        return result
    request = json.loads(row["prompt"][-1]["content"])
    reference = json.loads(row["completion"][0]["content"])
    envelope, frame = envelope_frame(request)
    if not envelope.is_valid:
        return result
    x0, y0, width, depth = frame
    diagonal = math.hypot(width, depth)
    specifications = request["rooms"]
    spaces = specifications + request["entrances"]
    world_rooms = [shape(room["geometry"]) for room in layout["rooms"]]
    world_entrances = [shape(entrance["geometry"]) for entrance in layout["entrances"]]
    sizes = np.asarray([measurements(request, room, frame) for room in specifications])
    scale_by = (width, depth, width * depth)
    wanted = sizes * scale_by
    expected_links = layout_context(request, spaces, frame)[:len(world_rooms), 2 * len(ROOM_TYPES):] if learned_weight else None
    types = [room["type"] for room in spaces]
    connections = [[] for _ in specifications]
    for first, second, _ in room_edges(request):
        connections[first].append(second)
        connections[second].append(first)
    updated = list(layout["rooms"])
    priority = sorted(range(len(world_rooms)), key=lambda index: -sum(dimension_errors(world_rooms[index], wanted[index])))
    for index in priority:
        current = world_rooms[index]
        baseline_dim, baseline_area = dimension_errors(current, wanted[index])
        if current.geom_type != "Polygon" or baseline_dim + baseline_area < 0.022:
            continue
        anchor = Point(metrics["points"][index]["point"])
        if not current.covers(anchor):
            continue
        occupied = world_rooms[:index] + world_rooms[index + 1:] + world_entrances
        free = envelope.difference(unary_union(occupied))
        linked = [world_rooms[other] for other in connections[index]]
        prior_gap = sum(current.distance(other) for other in linked)
        proposals, costs = [current], [0.61 * baseline_area + 0.55 * baseline_dim]
        for polygon in area_candidates(current, free, anchor, wanted[index]):
            dim, area = dimension_errors(polygon, wanted[index])
            if area > baseline_area + 0.001 or dim > baseline_dim + 0.001:
                continue
            if (baseline_area - area) + (baseline_dim - dim) < 0.004:
                continue
            retention = polygon.intersection(current).area / polygon.union(current).area
            if retention < 0.89 or not fits_available_space(polygon, envelope, occupied):
                continue
            if linked and sum(polygon.distance(other) for other in linked) - prior_gap > 0.0025 * diagonal * len(linked):
                continue
            costs.append(0.61 * area + 0.55 * dim + 0.09 * (1 - retention))
            proposals.append(polygon)

        if learned_weight and len(proposals) > 1:
            canvas_bounds = (np.asarray([room.bounds for room in world_rooms + world_entrances]) - (x0, y0, x0, y0)) / (width, depth, width, depth)
            likelihood = []
            for polygon in proposals:
                canvas_bounds[index] = (np.asarray(polygon.bounds) - (x0, y0, x0, y0)) / (width, depth, width, depth)
                x_min, y_min, x_max, y_max = canvas_bounds[index]
                observed = np.array([[x_max - x_min, y_max - y_min, polygon.area / (width * depth)]])
                actual_links = context_by_bounds(canvas_bounds, types)[index:index + 1]
                likelihood.append(descriptor(sizes[index:index + 1], observed, expected_links[index:index + 1], actual_links,
                                             np.array([0]), np.array([0]), False)[0])
            logits = model.predict(np.stack(likelihood)).clip(-4, 4)
            costs = np.asarray(costs) - learned_weight * logits / 4
        choice = int(np.argmin(costs))
        if choice:
            world_rooms[index] = proposals[choice]
            updated[index] = {**updated[index], "geometry": map_polygon(proposals[choice])}

    layout = {**layout, "rooms": updated}
    return layout, {**metrics, "room_polygon_iou": layout_overlap(layout, reference)}


def apply_refit(rows, baseline, model, policy):
    if policy is None:
        return baseline
    updated = []
    for row, result in zip(rows, baseline, strict=True):
        try:
            updated.append(refit_one(row, result, model, policy))
        except (ValueError, GEOSException):
            updated.append(result)
    return updated


def report_metrics(rows, results):
    return {**summarize(rows, results), "rooms_reassigned": sum(metrics.get("rooms_reassigned", 0) for _, metrics in results)}


def run(args):
    if args.output_dir.exists() or args.model_archive.exists():
        raise FileExistsError("Choose new paths for the model archive and report")
    torch.set_num_threads(2)
    holdouts = args.bundle if args.bundle.exists() else args.early_holdouts
    if holdouts is None:
        raise FileNotFoundError(args.bundle)
    with ZipFile(holdouts) as source:
        manifest = json.loads(source.read("manifest.json"))
        calibration = read_split(source, "calibration-layouts.jsonl", "val", manifest["calibration_count"], manifest["calibration_sha256"])
        fixed = read_split(source, "test.jsonl", "test", manifest["test_count"], manifest["test_sha256"])
        audit = read_split(source, "audit-layouts.jsonl", "test", manifest["audit_count"], manifest["audit_sha256"])
    with ZipFile(args.previous_report) as archived:
        prior_report = json.loads(archived.read("summary.json"))
        previous_config = prior_report["summary"]
        if (previous_config["selected_inference"] != "transfer_ranker_and_sizes" or previous_config["test_sha256"] != manifest["test_sha256"]):
            raise ValueError("The baseline report must cover the current renderer and fixed test")
        fixed_before = archive_results(fixed, archived, prior_report["plans"])
    prior, previous = LayoutPrior(args.prior), LayoutPrior(args.previous_prior)
    placement = LayoutViewModel(args.placement_weights, prior)
    original = LayoutTemplatePrior(previous)
    expanded = OrientedTemplatePrior(prior, orientation_penalty=0.025)
    gap_model = RoomGapModel(args.gaps)
    transferred = EntranceTransferModel(args.entrance_transfer)
    ranker = BlendedEntranceRanker(args.entrance, previous, transferred, previous_config["transfer_weight"])

    def baseline(rows):
        geometry = prepare_geometries(rows, original, expanded)
        prepared = mix_geometries(geometry, learned_predictions(geometry, placement), WEIGHTS["learned_rooms_and_entrances"])
        return fit_door_sizes(rows, finish_room_geometry(rows, score(rows, *prepared, ranker, 1.25), gap_model))

    print(f"Rendering {len(calibration)} new calibration plans with the current model", flush=True)
    before = baseline(calibration)
    if args.wait_for_weights and not args.weights.exists():
        print("Waiting for the same-type room checkpoint", flush=True)
        deadline = time.monotonic() + args.wait_for_weights
        while not args.weights.exists() and time.monotonic() < deadline:
            time.sleep(2)
        time.sleep(2)
    model = RoomMatchModel(args.weights)
    with ZipFile(args.bundle) as archive:
        actual_manifest = json.loads(archive.read("manifest.json"))
    if any(manifest[key] != actual_manifest[key] for key in ("test_sha256", "calibration_sha256", "audit_sha256")):
        raise ValueError("The staged and final holdouts differ")
    if (model.metadata["rplan_training_ids_sha256"] != actual_manifest["rplan_training_ids_sha256"]
            or model.metadata["test_sha256"] != manifest["test_sha256"]):
        raise ValueError("The matching checkpoint must use the audited training data and fixed test")
    policies, apply_policy = (REFITS, apply_refit) if args.refit else (METHODS, apply)
    scores = {}
    for method, policy in policies.items():
        scores[method] = report_metrics(calibration, apply_policy(calibration, before, model, policy))
        print(f"Calibration {method}: {json.dumps(scores[method])}", flush=True)
    selected = max(scores, key=lambda name: rank(scores[name]))
    print(f"Selected {selected} on calibration only", flush=True)
    fixed_after = apply_policy(fixed, fixed_before, model, policies[selected])
    audit_before = baseline(audit)
    audit_after = apply_policy(audit, audit_before, model, policies[selected])

    summary = {"selected_inference": selected, "calibration": scores, "calibration_examples": len(calibration),
               "calibration_sha256": manifest["calibration_sha256"], "test_examples": len(fixed), "test_sha256": manifest["test_sha256"],
               "audit_sha256": manifest["audit_sha256"], "resplan_training_layouts": int(model.metadata["resplan_layouts"]),
               "rplan_training_layouts": int(model.metadata["rplan_layouts"]), "room_matching_examples": int(model.metadata["matching_examples"]),
               "previous_workflow": report_metrics(fixed, fixed_before), "selected_workflow": report_metrics(fixed, fixed_after),
               "fresh_audit": {"examples": len(audit), "previous_geometry_only": report_metrics(audit, audit_before),
                               "selected_geometry_only": report_metrics(audit, audit_after)}}
    args.output_dir.mkdir(parents=True, exist_ok=False)
    audit_dir = args.output_dir / "fresh-audit"
    audit_dir.mkdir()
    payload = {"summary": summary, "plans": write_plans(args.output_dir, fixed, fixed_after),
               "fresh_audit_plans": write_plans(audit_dir, audit, audit_after)}
    (args.output_dir / "summary.json").write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    report = shutil.make_archive(str(args.output_dir), "zip", args.output_dir)
    verify(args.bundle, report, audit=True)
    with ZipFile(args.previous_models) as existing, ZipFile(args.model_archive, "x", ZIP_DEFLATED) as output:
        for member in existing.namelist():
            output.writestr(member, existing.read(member))
        for name in ("retest_room_matching.py", "room_match_model.py"):
            output.write(Path(__file__).with_name(name), name)
        output.write(args.weights, "room-matching.safetensors")
        output.writestr("room-matching-configuration.json", json.dumps({"method": selected, "parameters": policies[selected]}, indent=2) + "\n")
    print(json.dumps({"fixed_previous": summary["previous_workflow"], "fixed_new": summary["selected_workflow"],
                      "fresh_audit": summary["fresh_audit"], "archive": report}), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("bundle", "prior", "previous-prior", "placement-weights", "entrance", "entrance-transfer", "gaps", "weights",
                 "previous-report", "previous-models", "output-dir", "model-archive"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--early-holdouts", type=Path)
    parser.add_argument("--wait-for-weights", type=int, default=0)
    parser.add_argument("--refit", action="store_true", help="Preserve room identities and calibrate polygon adjustments instead")
    run(parser.parse_args())


if __name__ == "__main__":
    main()
