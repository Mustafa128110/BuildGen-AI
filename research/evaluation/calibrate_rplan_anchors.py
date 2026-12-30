"""Tune RPLAN room anchors inside previously verified floor-plan polygons."""

import argparse
import json
import shutil
import time
from collections import defaultdict
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np
import torch
from shapely import contains_xy, distance, points, intersects_xy
from shapely.affinity import affine_transform
from shapely.errors import GEOSException
from shapely.geometry import Point, box, mapping, shape
from shapely.ops import unary_union

from evaluate_local_geometry import quality, read_split, score, write_plans
from evaluate_placements import score_placements
from placement_data import GRID_MAX, envelope_frame, to_grid
from retest_placement_continuation import layout_overlap
from retest_polygons import fits_available_space, polygon_parts
from retest_layout_views import WEIGHTS, learned_predictions, mix_geometries, prepare_geometries
from retest_rplan_transfer import EntranceRanker, LayoutPrior, LayoutTemplatePrior, LayoutViewModel, OrientedTemplatePrior, summarize_workflow
from spatial_layout_prior import STEP, X, Y, measurements
from verify_placement_retest import verify


MODES = {"previous": None, "nearby_native": (False, 1.8), "native": (False, 0.75), "nearby_ensemble": (True, 1.8),
         "ensemble": (True, 0.75)}
POLYGON_MODES = {"fill_narrow_gaps": (True, False), "recover_room_area": (False, False),
                 "recover_area_with_rplan": (False, True)}


def proposals(request, layout, metrics, model):
    envelope, frame = envelope_frame(request)
    min_x, min_y, width, height = frame
    predictions = {view: model.predict(request, ensemble=view) for view in (False, True)}
    base_points = [item["point"] for item in metrics["points"]]
    moves = {name: list(base_points) for name in MODES}
    if metrics.get("renderer_fallback"):
        return moves

    for index, (room, rendered) in enumerate(zip(request["rooms"], layout["rooms"], strict=True)):
        region = to_grid(shape(rendered["geometry"]), frame)
        inside = contains_xy(region, X, Y)
        candidates = np.column_stack((X[inside], Y[inside]))
        old = (np.asarray(base_points[index]) - (min_x, min_y)) * GRID_MAX / (width, height)
        positions = np.vstack((old, candidates))
        if len(positions) == 1:
            continue
        world = positions * np.array([width, height]) / GRID_MAX + (min_x, min_y)
        permitted = intersects_xy(envelope, world[:, 0], world[:, 1])
        permitted[0] = True
        sizes = np.maximum(np.array(measurements(request, room, frame)[:2]) * GRID_MAX, 2 * STEP)
        departure = (((positions - old) / sizes) ** 2).sum(axis=1)
        margin = distance(region.boundary, points(positions)) / min(sizes)
        cells = np.clip((positions / STEP).astype(int), 0, X.shape[0] - 1)
        estimates = {}
        for view, (masks, centers) in predictions.items():
            guesses, weights = centers[index]
            offsets = (positions[:, None, :] - guesses[None, :, :]) / (0.5 * sizes)
            density = np.exp(-0.5 * (offsets**2).sum(axis=2)) @ weights
            occupancy = masks[index, cells[:, 1], cells[:, 0]]
            estimates[view] = np.log(0.03 + occupancy) + 0.75 * np.log(0.025 + density) + 0.65 * margin
        for mode, configuration in MODES.items():
            if configuration is None:
                continue
            view, tether = configuration
            values = np.where(permitted, estimates[view] - tether * departure, -np.inf)
            selected = int(values.argmax())
            if selected:
                moves[mode][index] = world[selected].tolist()
    return moves


def score_options(rows, baseline, model):
    options = defaultdict(list)
    for row, (layout, metrics) in zip(rows, baseline, strict=True):
        request = json.loads(row["prompt"][-1]["content"])
        reference = json.loads(row["completion"][0]["content"])
        for mode, placements in proposals(request, layout, metrics, model).items():
            scored = metrics["points"] if mode == "previous" else score_placements(request, reference, placements)
            options[mode].append(scored)
    return options


def combine(rows, baseline, options, modes):
    result = []
    for index, (row, (layout, metrics)) in enumerate(zip(rows, baseline, strict=True)):
        request = json.loads(row["prompt"][-1]["content"])
        selected = list(metrics["points"])
        for position, room in enumerate(request["rooms"]):
            mode = modes.get(room["type"], modes.get("*", "previous"))
            selected[position] = options[mode][index][position]
        result.append((layout, {**metrics, "points": selected}))
    return result


def recover_layout(request, reference, layout, metrics, learned, configuration):
    if metrics.get("renderer_fallback"):
        return layout, metrics
    envelope, frame = envelope_frame(request)
    min_x, min_y, width, height = frame
    grid = to_grid(envelope, frame)
    if not grid.is_valid:
        return layout, metrics
    closing, use_model = configuration
    transform = (width / GRID_MAX, 0, 0, height / GRID_MAX, min_x, min_y)
    world_rooms = [shape(room["geometry"]) for room in layout["rooms"]]
    world_entrances = [shape(room["geometry"]) for room in layout["entrances"]]
    rooms = [to_grid(room, frame) for room in world_rooms]
    entrances = [to_grid(room, frame) for room in world_entrances]
    vacant = grid.difference(unary_union(rooms + entrances))
    sizes = [measurements(request, room, frame) for room in request["rooms"]]
    desired = [area * GRID_MAX**2 for _, _, area in sizes]
    deficit = [max(0.0, area - room.area) for area, room in zip(desired, rooms, strict=True)]
    new_rooms = list(layout["rooms"])
    for index in sorted(range(len(rooms)), key=lambda index: (-(deficit[index] / desired[index]), index)):
        if deficit[index] < 0.2 * STEP**2:
            continue
        original = rooms[index]
        minimum = min(sizes[index][:2]) * GRID_MAX
        radius = min(1.25 * STEP, 0.13 * minimum)
        if radius < 0.4:
            continue
        if use_model:
            scores = learned[index]
            mask = intersects_xy(original.buffer(radius + STEP / 2, join_style="mitre"), X, Y) & (scores >= 0.24)
            if not mask.any():
                continue
            eligible = unary_union([box(x - STEP / 2, y - STEP / 2, x + STEP / 2, y + STEP / 2)
                                    for x, y in zip(X[mask], Y[mask], strict=True)])
        else:
            eligible = grid

        # Search for the largest connected expansion within the requested area.
        expanded = original
        for ratio in (1.0, 0.5, 0.25):
            outline = original.buffer(radius * ratio, join_style="mitre")
            if closing:
                outline = outline.buffer(-radius * ratio, join_style="mitre")
            patch = outline.intersection(vacant).intersection(eligible)
            for piece in sorted(polygon_parts(patch), key=lambda geometry: -geometry.area):
                if expanded.area + piece.area > desired[index] * 1.01:
                    continue
                merged = expanded.union(piece)
                if merged.geom_type == "Polygon" and merged.is_valid and merged.covers(expanded):
                    expanded = merged
            if expanded.area > original.area + 1e-6:
                break
        if expanded.area == original.area:
            continue
        geometry = affine_transform(expanded, transform)
        anchor = Point(metrics["points"][index]["point"])
        if not geometry.is_valid or not geometry.covers(anchor):
            continue
        if not fits_available_space(geometry, envelope, world_rooms[:index] + world_rooms[index + 1:] + world_entrances):
            continue
        world_rooms[index] = geometry
        vacant = vacant.difference(expanded)
        new_rooms[index] = {**new_rooms[index], "geometry": mapping(geometry)}
    updated = {**layout, "rooms": new_rooms}
    return updated, {**metrics, "room_polygon_iou": layout_overlap(updated, reference)}


def recover_polygons(rows, baseline, transfer, method):
    configuration = POLYGON_MODES[method]
    results = []
    for row, (layout, metrics) in zip(rows, baseline, strict=True):
        request = json.loads(row["prompt"][-1]["content"])
        reference = json.loads(row["completion"][0]["content"])
        learned = transfer.predict(request)[0] if configuration[1] else None
        try:
            result = recover_layout(request, reference, layout, metrics, learned, configuration)
        except (ValueError, GEOSException):
            result = (layout, metrics)
        results.append(result)
    return results


def type_modes(rows, options):
    counts = defaultdict(int)
    gains = defaultdict(lambda: defaultdict(float))

    def value(entry):
        return 0.65 * entry["in_reference"] - entry["distance_to_reference_pct_diagonal"] / 100

    for index, row in enumerate(rows):
        request = json.loads(row["prompt"][-1]["content"])
        for position, room in enumerate(request["rooms"]):
            kind = room["type"]
            counts[kind] += 1
            baseline = value(options["previous"][index][position])
            for method, entries in options.items():
                gains[kind][method] += value(entries[index][position]) - baseline
    selected = {}
    for kind, by_mode in gains.items():
        mode = max(by_mode, key=by_mode.get)
        if counts[kind] >= 25 and by_mode[mode] > 0.012 * counts[kind]:
            selected[kind] = mode
    return selected


def archive_results(rows, archive, reports, prefix=""):
    by_id = {report["plan_id"]: report["selected_workflow"] for report in reports}
    return [(json.loads(archive.read(f"{prefix}{row['plan_id']}.layout.json")), by_id[row["plan_id"]]) for row in rows]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("bundle", "prior", "previous-prior", "entrance", "previous-weights", "weights", "output-dir",
                 "baseline-report", "baseline-model-archive", "model-archive"):
        parser.add_argument(f"--{name}", required=True, type=Path)
    parser.add_argument("--wait-for-baseline", type=int, default=0, help="Seconds to wait after calibrating anchors for a running baseline evaluation")
    parser.add_argument("--polygons", action="store_true", help="Also compare recovery of uncovered room area")
    args = parser.parse_args()
    torch.set_num_threads(2)
    with ZipFile(args.bundle) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        calibration = read_split(archive, "calibration-layouts.jsonl", "val", manifest["calibration_count"], manifest["calibration_sha256"])
        fixed = read_split(archive, "test.jsonl", "test", manifest["test_count"], manifest["test_sha256"])
        audit = read_split(archive, "audit-layouts.jsonl", "test", manifest["audit_count"], manifest["audit_sha256"])
    prior, previous_prior = LayoutPrior(args.prior), LayoutPrior(args.previous_prior)
    transfer = LayoutViewModel(args.weights, prior)
    seed = LayoutViewModel(args.previous_weights, prior)
    if transfer.metadata["rplan_training_ids_sha256"] != manifest["rplan_training_ids_sha256"]:
        raise ValueError("Transfer metadata and the evaluation bundle differ")
    ranker = EntranceRanker(args.entrance, previous_prior)
    baseline_geometry = prepare_geometries(calibration, LayoutTemplatePrior(previous_prior),
                                          OrientedTemplatePrior(prior, orientation_penalty=0.025))
    base = mix_geometries(baseline_geometry, learned_predictions(baseline_geometry, seed), WEIGHTS["learned_rooms_and_entrances"])
    baseline = score(calibration, *base, ranker, 1.25)
    if args.polygons:
        candidates = {mode: {} for mode in ("previous", *POLYGON_MODES)}
        results = {"previous": summarize_workflow(baseline)}
        for method in POLYGON_MODES:
            results[method] = summarize_workflow(recover_polygons(calibration, baseline, transfer, method))
    else:
        options = score_options(calibration, baseline, transfer)
        candidates = {mode: {"*": mode} for mode in MODES}
        candidates["by_room_type"] = type_modes(calibration, options)
        results = {name: summarize_workflow(combine(calibration, baseline, options, modes)) for name, modes in candidates.items()}
    selected = max(results, key=lambda name: quality(results[name]))
    configuration = candidates[selected]
    print(json.dumps({"selected_on_calibration": selected, "room_anchor_configuration": configuration,
                      "calibration": results}, allow_nan=False), flush=True)

    if args.wait_for_baseline:
        deadline = time.monotonic() + args.wait_for_baseline
        while time.monotonic() < deadline and not args.baseline_model_archive.exists():
            time.sleep(2)
        if args.baseline_model_archive.exists():
            time.sleep(2)
    with ZipFile(args.baseline_report) as archive:
        baseline_report = json.loads(archive.read("summary.json"))
        report_summary = baseline_report["summary"]
        if (report_summary["selected_inference"] != "previous_model" or report_summary["test_sha256"] != manifest["test_sha256"]
                or report_summary["audit_sha256"] != manifest["audit_sha256"]):
            raise ValueError("Anchor refinement requires the verified preceding baseline for both holdouts")
        fixed_before = archive_results(fixed, archive, baseline_report["plans"])
        audit_before = archive_results(audit, archive, baseline_report["fresh_audit_plans"], prefix="fresh-audit/")
    def selected_results(rows, layouts):
        if selected == "previous":
            return layouts
        if args.polygons:
            return recover_polygons(rows, layouts, transfer, selected)
        return combine(rows, layouts, score_options(rows, layouts, transfer), configuration)

    fixed_after = selected_results(fixed, fixed_before)
    audit_after = selected_results(audit, audit_before)
    summary = {**report_summary, "selected_inference": selected, "room_anchor_configuration": configuration,
               "polygon_or_anchor_calibration": results, "previous_workflow": summarize_workflow(fixed_before),
               "selected_workflow": summarize_workflow(fixed_after),
               "fresh_audit": {"examples": len(audit), "previous_geometry_only": summarize_workflow(audit_before),
                               "selected_geometry_only": summarize_workflow(audit_after)}}
    args.output_dir.mkdir(parents=True, exist_ok=False)
    audit_dir = args.output_dir / "fresh-audit"
    audit_dir.mkdir()
    report = {"summary": summary, "plans": write_plans(args.output_dir, fixed, fixed_after),
              "fresh_audit_plans": write_plans(audit_dir, audit, audit_after)}
    (args.output_dir / "summary.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    report_path = shutil.make_archive(str(args.output_dir), "zip", args.output_dir)
    verify(args.bundle, report_path, audit=True)
    with ZipFile(args.baseline_model_archive) as source, ZipFile(args.model_archive, "x", ZIP_DEFLATED) as archive:
        for member in source.namelist():
            archive.writestr(member, source.read(member))
        archive.write(Path(__file__), Path(__file__).name)
        archive.writestr("refinement-configuration.json", json.dumps({"method": selected, "room_anchors": configuration}, indent=2) + "\n")
    print(json.dumps({"fixed_previous": summary["previous_workflow"], "fixed_new": summary["selected_workflow"],
                      "fresh_audit": summary["fresh_audit"], "archive": report_path}), flush=True)


if __name__ == "__main__":
    main()
