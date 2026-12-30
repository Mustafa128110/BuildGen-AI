"""Compare placement adapters on the same reference polygons before layout construction."""

import argparse
import hashlib
import json
import math
import shutil
from pathlib import Path
from statistics import mean

from shapely.geometry import Point

from evaluate_layouts import assess_layout
from placement_data import (
    GRID_MAX, envelope_frame, placement_messages, placement_pattern, reference_spaces, to_plan_local,
)
from retest_polygons import construct_layout, generate_centers, parse_centers


def score_placements(request, reference, centers):
    envelope, (_, _, width, height) = envelope_frame(request)
    diagonal = math.hypot(width, height)
    return [{"group": group, "id": space_id, "point": center,
             "in_reference": geometry.covers(Point(center)), "in_envelope": envelope.covers(Point(center)),
             "distance_to_reference_pct_diagonal": 100 * geometry.distance(Point(center)) / diagonal}
            for (group, space_id, geometry), center in zip(reference_spaces(request, reference), centers, strict=True)]


def aggregate(reports, section):
    all_points = [point for report in reports for point in report[section]["points"]]
    rooms = [point for point in all_points if point["group"] == "rooms"]
    entrances = [point for point in all_points if point["group"] == "entrances"]
    return {"rooms_in_reference": sum(point["in_reference"] for point in rooms), "rooms": len(rooms),
            "entrances_in_reference": sum(point["in_reference"] for point in entrances), "entrances": len(entrances),
            "points_in_envelope": sum(point["in_envelope"] for point in all_points), "points": len(all_points),
            "mean_room_distance_to_reference_pct_diagonal": mean(point["distance_to_reference_pct_diagonal"] for point in rooms),
            "hints_in_constructed_spaces": sum(report[section]["hints_in_assigned_space"] for report in reports),
            "spatial_checks_passed": sum(report[section]["passes_spatial_checks"] for report in reports)}


def score_and_build(row, request, reference, centers):
    points = score_placements(request, reference, centers)
    layout, spatial = construct_layout(request, centers)
    raw = json.dumps(layout, allow_nan=False)
    checks = assess_layout(raw, row)
    return layout, {**checks, **spatial, "points": points, "passes_spatial_checks": (
        checks["passes_layout_checks"] and not spatial["overlapping_space_pairs"] and not spatial["spaces_outside_envelope"]
    )}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--baseline-adapter-dir", type=Path, required=True)
    parser.add_argument("--baseline-proposals-dir", type=Path, required=True)
    parser.add_argument("--adapter-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    manifest = json.loads((args.data_dir / "manifest.json").read_text(encoding="utf-8"))
    test_bytes = (args.data_dir / "test.jsonl").read_bytes()
    rows = [json.loads(line) for line in test_bytes.splitlines()]
    if (hashlib.sha256(test_bytes).hexdigest() != manifest["test_sha256"] or len(rows) != manifest["test_count"]
            or not rows or any(row["split"] != "test" for row in rows)):
        raise ValueError("The original held-out plans are required for this comparison")
    args.output_dir.mkdir(parents=True, exist_ok=False)

    baseline, _ = generate_centers(rows, args.baseline_adapter_dir, make_messages=placement_messages, pattern=placement_pattern)
    trained, metrics = generate_centers(rows, args.adapter_dir, make_messages=placement_messages, pattern=placement_pattern)
    reports = []
    for row, old_grid, new_grid in zip(rows, baseline, trained, strict=True):
        plan_id = row["plan_id"]
        request = json.loads(row["prompt"][-1]["content"])
        reference = json.loads(row["completion"][0]["content"])
        _, frame = envelope_frame(request)
        count = len(request["rooms"]) + len(request["entrances"])
        old_raw = (args.baseline_proposals_dir / f"{plan_id}.proposal.txt").read_text(encoding="utf-8")
        _, original_report = score_and_build(row, request, reference, parse_centers(old_raw, count))
        old_points, new_points = parse_centers(old_grid, count), parse_centers(new_grid, count)
        if any(not 0 <= coordinate <= GRID_MAX for pairs in (old_points, new_points) for pair in pairs for coordinate in pair):
            raise ValueError(f"Plan {plan_id} has a proposal outside the grid")
        _, baseline_report = score_and_build(row, request, reference, to_plan_local(old_points, frame))
        layout, trained_report = score_and_build(row, request, reference, to_plan_local(new_points, frame))
        (args.output_dir / f"{plan_id}.proposal.txt").write_text(new_grid, encoding="utf-8")
        (args.output_dir / f"{plan_id}.layout.json").write_text(json.dumps(layout, indent=2) + "\n", encoding="utf-8")
        reports.append({"plan_id": plan_id, "valid_json": trained_report["valid_json"],
                        "previous_workflow": original_report, "same_prompt_before_training": baseline_report,
                        "after_placement_training": trained_report})

    summary = {"test_examples": len(rows), "training_examples": metrics["train_count"],
               "checkpoint_training_steps": metrics["global_step"]}
    for section in ("previous_workflow", "same_prompt_before_training", "after_placement_training"):
        summary[section] = aggregate(reports, section)
    (args.output_dir / "summary.json").write_text(json.dumps({"summary": summary, "plans": reports}, indent=2) + "\n", encoding="utf-8")
    shutil.copyfile(args.adapter_dir / "metrics.json", args.output_dir / "training-metrics.json")
    archive = shutil.make_archive(str(args.output_dir), "zip", args.output_dir)
    print(f"Placement evaluation summary {json.dumps(summary)}", flush=True)
    print(f"Result ZIP saved at {archive}", flush=True)


if __name__ == "__main__":
    main()
