"""Calibrate local room spacing and verify it on the untouched floor plans."""

import argparse
import json
import math
import shutil
import time
from pathlib import Path
from statistics import mean
from zipfile import ZIP_DEFLATED, ZipFile

import torch
from shapely.affinity import translate
from shapely.errors import GEOSException
from shapely.geometry import Point, box, mapping, shape
from shapely.ops import nearest_points, unary_union

from calibrate_rplan_anchors import archive_results
from evaluate_local_geometry import read_split, score, write_plans
from placement_data import envelope_frame
from retest_layout_views import WEIGHTS, learned_predictions, mix_geometries, prepare_geometries
from retest_placement_continuation import layout_overlap
from retest_polygons import fits_available_space, polygon_parts
from retest_room_dimensions import apply as refine_dimensions, calibration_rank, metrics as dimension_metrics
from retest_room_graph import area_policy, fit_areas
from retest_rplan_transfer import EntranceRanker, LayoutPrior, LayoutTemplatePrior, LayoutViewModel, OrientedTemplatePrior
from room_connections import connection_stats, room_edges
from room_gap_model import RoomGapModel
from spatial_layout_prior import measurements
from verify_placement_retest import verify


STATIC_GAP_PCT = {"direct": 0.15, "adjacency": 0.35, "via_door": 0.9}
METHODS = ("previous_renderer", "local_gap_fit", "learned_gap_fit", "learned_gap_fit_with_translation")


def local_extension(room, neighbor, anchor, desired_gap, area_budget, envelope, occupied, step):
    distance = room.distance(neighbor)
    reach = min(0.88 * step, distance - desired_gap)
    if area_budget < 0.025 * step**2 or reach < 0.08 * step:
        return room
    start, end = nearest_points(room, neighbor)
    width = 0.9 * step
    window = box(min(start.x, end.x) - width, min(start.y, end.y) - width,
                 max(start.x, end.x) + width, max(start.y, end.y) + width)
    vacant = envelope.difference(unary_union(occupied)).intersection(window)
    if desired_gap > step * 0.025:
        vacant = vacant.difference(neighbor.buffer(desired_gap))
    for fraction in (1.0, 0.65, 0.35, 0.18):
        patch = room.buffer(reach * fraction, join_style="mitre").intersection(vacant).difference(room)
        candidates = sorted(polygon_parts(patch), key=lambda part: (part.distance(neighbor), -part.area))
        for candidate in candidates:
            if not 0.025 * step**2 <= candidate.area <= area_budget:
                continue
            expanded = room.union(candidate)
            if (expanded.geom_type == "Polygon" and expanded.covers(anchor)
                    and expanded.distance(neighbor) < distance - 0.055 * step
                    and fits_available_space(expanded, envelope, occupied)):
                return expanded
    return room


def local_translation(room, neighbor, anchor, desired_gap, envelope, occupied, step):
    before = room.distance(neighbor)
    start, end = nearest_points(room, neighbor)
    available = min(before - desired_gap, 0.68 * step, 0.55 * anchor.distance(room.boundary))
    if available < 0.08 * step or before == 0:
        return room
    dx, dy = (end.x - start.x) / before, (end.y - start.y) / before
    for fraction in (1.0, 0.6, 0.32):
        moved = translate(room, dx * available * fraction, dy * available * fraction)
        if (moved.covers(anchor) and moved.distance(neighbor) < before - 0.05 * step
                and moved.intersection(room).area >= 0.93 * moved.union(room).area
                and fits_available_space(moved, envelope, occupied)):
            return moved
    return room


def refine_plan(row, result, method, model):
    layout, metrics = result
    if metrics.get("renderer_fallback"):
        return result
    request = json.loads(row["prompt"][-1]["content"])
    reference = json.loads(row["completion"][0]["content"])
    envelope, frame = envelope_frame(request)
    edges = room_edges(request)
    if not envelope.is_valid or not edges:
        return result
    diagonal = math.hypot(*frame[2:])
    step = diagonal / 45
    target_area = [measurements(request, room, frame)[2] * frame[2] * frame[3] for room in request["rooms"]]
    rooms = [shape(room["geometry"]) for room in layout["rooms"]]
    entrances = [shape(entrance["geometry"]) for entrance in layout["entrances"]]
    anchors = [Point(entry["point"]) for entry in metrics["points"][:len(rooms)]]
    learned = model.predict(request, edges) if method != "local_gap_fit" else None
    adjacency = {index: [] for index in range(len(rooms))}
    work = []
    for index, (first, second, kind) in enumerate(edges):
        target_pct = STATIC_GAP_PCT[kind] if learned is None else float(learned[index, 0])
        target = min(target_pct * diagonal / 100, 1.5 * step)
        distance = rooms[first].distance(rooms[second])
        adjacency[first].append((second, target))
        adjacency[second].append((first, target))
        if target + 0.13 * step <= distance <= target + 2.4 * step:
            work.append((distance - target, first, second, target))
    changed = set()
    for _, first, second, target in sorted(work, reverse=True):
        improvements = []
        for index, other in ((first, second), (second, first)):
            room, neighbor, anchor = rooms[index], rooms[other], anchors[index]
            if room.geom_type != "Polygon" or not room.covers(anchor):
                continue
            remaining = min(target_area[index] * 0.08, target_area[index] - room.area)
            occupied = rooms[:index] + rooms[index + 1:] + entrances
            candidate = local_extension(room, neighbor, anchor, target, remaining, envelope, occupied, step)
            candidates = [candidate]
            if method == "learned_gap_fit_with_translation" and index not in changed:
                candidates.append(local_translation(room, neighbor, anchor, target, envelope, occupied, step))
            for candidate in candidates:
                if candidate is room:
                    continue
                old_gaps = [room.distance(rooms[connected]) for connected, _ in adjacency[index]]
                new_gaps = [candidate.distance(rooms[connected]) for connected, _ in adjacency[index]]
                targets = [wanted for _, wanted in adjacency[index]]
                gained = sum(abs(old - want) - abs(new - want) for old, new, want in zip(old_gaps, new_gaps, targets, strict=True))
                if gained > 0.045 * step and candidate.distance(neighbor) < room.distance(neighbor) - 0.04 * step:
                    improvements.append((gained, index, candidate))
        if improvements:
            _, index, candidate = max(improvements, key=lambda choice: choice[0])
            rooms[index] = candidate
            changed.add(index)
    if not changed:
        return result
    updated_rooms = list(layout["rooms"])
    for index in changed:
        updated_rooms[index] = {**updated_rooms[index], "geometry": mapping(rooms[index])}
    updated = {**layout, "rooms": updated_rooms}
    return updated, {**metrics, "room_polygon_iou": layout_overlap(updated, reference)}


def apply(rows, baseline, method, model):
    if method == "previous_renderer":
        return baseline
    results = []
    for row, current in zip(rows, baseline, strict=True):
        try:
            results.append(refine_plan(row, current, method, model))
        except (ValueError, GEOSException):
            results.append(current)
    return results


def summarize(rows, results):
    errors = []
    for row, (layout, _) in zip(rows, results, strict=True):
        request = json.loads(row["prompt"][-1]["content"])
        reference = json.loads(row["completion"][0]["content"])
        errors.extend(connection_stats(request, layout, reference)[0])
    return {**dimension_metrics(rows, results), "connected_room_pairs": len(errors),
            "mean_connected_room_gap_error_pct": mean(errors) if errors else None,
            "connected_room_gaps_within_one_pct": sum(error <= 1 for error in errors)}


def rank(report):
    spatial, fit = calibration_rank(report)
    return spatial, fit - 0.012 * (report["mean_connected_room_gap_error_pct"] or 0)


def run(args):
    if args.output_dir.exists() or args.model_archive.exists():
        raise FileExistsError("Use unused report and model archive paths")
    torch.set_num_threads(2)
    with ZipFile(args.bundle) as bundle:
        manifest = json.loads(bundle.read("manifest.json"))
        calibration = read_split(bundle, "calibration-layouts.jsonl", "val", manifest["calibration_count"], manifest["calibration_sha256"])
        fixed = read_split(bundle, "test.jsonl", "test", manifest["test_count"], manifest["test_sha256"])
        audit = read_split(bundle, "audit-layouts.jsonl", "test", manifest["audit_count"], manifest["audit_sha256"])
    prior, previous_prior = LayoutPrior(args.prior), LayoutPrior(args.previous_prior)
    placement = LayoutViewModel(args.placement_weights, prior)
    original = LayoutTemplatePrior(previous_prior)
    oriented = OrientedTemplatePrior(prior, orientation_penalty=0.025)
    ranker = EntranceRanker(args.entrance, previous_prior)

    def baseline(rows):
        geometry = prepare_geometries(rows, original, oriented)
        prepared = mix_geometries(geometry, learned_predictions(geometry, placement), WEIGHTS["learned_rooms_and_entrances"])
        rendered = fit_areas(rows, score(rows, *prepared, ranker, 1.25))
        balanced = area_policy(rows, rendered, "balance_shared_boundaries", None)
        return refine_dimensions(rows, balanced, "fit_requested_dimensions", None)

    print(f"Preparing the prior renderer on {len(calibration)} new calibration plans", flush=True)
    calibration_before = baseline(calibration)
    if args.wait_for_weights and not args.weights.exists():
        print("Waiting for the room gap checkpoint", flush=True)
        deadline = time.monotonic() + args.wait_for_weights
        while not args.weights.exists() and time.monotonic() < deadline:
            time.sleep(2)
        time.sleep(2)
    model = RoomGapModel(args.weights)
    if (model.metadata["rplan_training_ids_sha256"] != manifest["rplan_training_ids_sha256"]
            or model.metadata["test_sha256"] != manifest["test_sha256"]):
        raise ValueError("The room gap checkpoint used different data or a different test split")
    calibration_scores = {}
    for method in METHODS:
        calibration_scores[method] = summarize(calibration, apply(calibration, calibration_before, method, model))
        print(f"Calibration {method}: {json.dumps(calibration_scores[method])}", flush=True)
    selected = max(calibration_scores, key=lambda method: rank(calibration_scores[method]))
    print(f"Selected {selected} on calibration only", flush=True)

    with ZipFile(args.previous_report) as archive:
        report = json.loads(archive.read("summary.json"))
        if (report["summary"]["selected_inference"] != "fit_requested_dimensions"
                or report["summary"]["test_sha256"] != manifest["test_sha256"]):
            raise ValueError("The preceding report must cover the unchanged test and current dimension renderer")
        fixed_before = archive_results(fixed, archive, report["plans"])
    fixed_after = apply(fixed, fixed_before, selected, model)
    audit_before = baseline(audit)
    audit_after = apply(audit, audit_before, selected, model)
    summary = {"selected_inference": selected, "calibration": calibration_scores, "calibration_examples": len(calibration),
               "calibration_sha256": manifest["calibration_sha256"], "test_examples": len(fixed), "test_sha256": manifest["test_sha256"],
               "audit_sha256": manifest["audit_sha256"], "resplan_training_layouts": int(model.metadata["resplan_layouts"]),
               "rplan_training_layouts": int(model.metadata["rplan_layouts"]), "connection_training_examples": int(model.metadata["connection_examples"]),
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
    with ZipFile(args.previous_models) as source, ZipFile(args.model_archive, "x", ZIP_DEFLATED) as output:
        for member in source.namelist():
            if member != "verify_placement_retest.py":
                output.writestr(member, source.read(member))
        for filename in ("room_connections.py", "room_gap_model.py", "retest_room_connections.py", "verify_placement_retest.py"):
            output.write(Path(__file__).with_name(filename), filename)
        output.write(args.weights, "room-gaps.safetensors")
        output.writestr("room-connections-configuration.json", json.dumps({"method": selected}, indent=2) + "\n")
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
