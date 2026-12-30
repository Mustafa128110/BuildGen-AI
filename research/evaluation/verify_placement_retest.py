"""Recompute archived placement and geometry metrics on held-out floor plans."""

import argparse
import hashlib
import json
import math
from itertools import combinations
from pathlib import Path
from statistics import mean
from zipfile import ZipFile

from shapely import make_valid
from shapely.geometry import Point, shape
from shapely.ops import unary_union

from evaluate_layouts import assess_layout
from evaluate_placements import score_placements
from retest_placement_continuation import layout_overlap
from retest_polygons import polygon_parts
from retest_spatial_placement import summarize_workflow
from room_connections import connection_stats


def verify_split(archive, raw_rows, plans, expected, count, checksum, prefix=""):
    rows = [json.loads(line) for line in raw_rows.splitlines()]
    plan_reports = {plan["plan_id"]: plan["selected_workflow"] for plan in plans}
    if (hashlib.sha256(raw_rows).hexdigest() != checksum or len(rows) != count
            or len(plan_reports) != len(plans) or set(plan_reports) != {row["plan_id"] for row in rows}):
        raise ValueError(f"The {prefix or 'fixed test'} report does not cover the supplied plans")

    results, area_errors, dimension_errors, gap_errors = [], [], [], []
    entrance_area_errors, entrance_overlaps = [], []
    verify_area = "mean_requested_room_area_error_pct" in expected
    verify_dimensions = "mean_requested_room_dimension_error_pct" in expected
    verify_gaps = "mean_connected_room_gap_error_pct" in expected
    verify_entrances = "mean_requested_entrance_area_error_pct" in expected
    for row in rows:
        plan_id = row["plan_id"]
        raw = archive.read(f"{prefix}{plan_id}.layout.json")
        checks = assess_layout(raw, row)
        if not checks["passes_layout_checks"]:
            raise ValueError(f"Plan {plan_id} has invalid layout structure or room polygons")
        request = json.loads(row["prompt"][-1]["content"])
        reference = json.loads(row["completion"][0]["content"])
        layout = json.loads(raw)
        source = shape(request["building_envelope"])
        envelope = unary_union(polygon_parts(make_valid(source)))
        tolerance = envelope.area * 1e-9
        spaces = {(group, item["id"]): shape(item["geometry"]) for group in ("rooms", "entrances") for item in layout[group]}
        if any(not polygon.is_valid or polygon.area <= 0 or polygon.difference(envelope).area > tolerance
               for polygon in spaces.values()):
            raise ValueError(f"Plan {plan_id} has invalid or out-of-envelope geometry")
        if any(first.intersection(second).area > tolerance for first, second in combinations(spaces.values(), 2)):
            raise ValueError(f"Plan {plan_id} contains overlapping spaces")
        if verify_area or verify_dimensions:
            metric = request["units"] == "mm"
            keys = (("bounding_width_mm", "bounding_depth_mm", "area_mm2") if metric else
                    ("bounding_width_source_units", "bounding_depth_source_units", "area_source_units_squared"))
            for room in request["rooms"]:
                polygon = spaces["rooms", room["id"]]
                width, depth, area = (room["measurements"][key] for key in keys)
                if verify_area:
                    area_errors.append(100 * abs(polygon.area / area - 1))
                if verify_dimensions:
                    x0, y0, x1, y1 = polygon.bounds
                    dimension_errors.append(50 * (abs((x1 - x0) / width - 1) + abs((y1 - y0) / depth - 1)))
        if verify_gaps:
            gap_errors.extend(connection_stats(request, layout, reference)[0])
        if verify_entrances:
            reference_entrances = {item["id"]: shape(item["geometry"]) for item in reference["entrances"]}
            area_key = "area_mm2" if request["units"] == "mm" else "area_source_units_squared"
            for entrance in request["entrances"]:
                generated = spaces["entrances", entrance["id"]]
                target = reference_entrances[entrance["id"]]
                entrance_area_errors.append(100 * abs(generated.area / entrance["measurements"][area_key] - 1))
                entrance_overlaps.append(generated.intersection(target).area / generated.union(target).area)
        recorded = plan_reports[plan_id]
        points = score_placements(request, reference, [entry["point"] for entry in recorded["points"]])
        assigned = sum(spaces[(point["group"], point["id"])].covers(Point(point["point"])) for point in points)
        disconnected = sum(polygon.geom_type == "MultiPolygon" for (group, _), polygon in spaces.items() if group == "rooms")
        results.append((layout, {**recorded, **checks, "points": points, "room_polygon_iou": layout_overlap(layout, reference),
                                 "hints_in_assigned_space": assigned, "disconnected_rooms": disconnected,
                                 "passes_spatial_checks": True}))
    measured_metrics = summarize_workflow(results)
    if verify_area:
        measured_metrics["mean_requested_room_area_error_pct"] = mean(area_errors)
    if verify_dimensions:
        measured_metrics["mean_requested_room_dimension_error_pct"] = mean(dimension_errors)
    if verify_gaps:
        measured_metrics["connected_room_pairs"] = len(gap_errors)
        measured_metrics["mean_connected_room_gap_error_pct"] = mean(gap_errors) if gap_errors else None
        measured_metrics["connected_room_gaps_within_one_pct"] = sum(error <= 1 for error in gap_errors)
    if verify_entrances:
        measured_metrics["mean_requested_entrance_area_error_pct"] = mean(entrance_area_errors) if entrance_area_errors else None
        measured_metrics["mean_entrance_polygon_iou"] = mean(entrance_overlaps) if entrance_overlaps else None
    for key, measured in measured_metrics.items():
        value = expected[key]
        if measured is None or value is None:
            same = measured == value
        else:
            same = math.isclose(value, measured, rel_tol=1e-9, abs_tol=1e-10)
        if not same:
            raise ValueError(f"Reported {key} does not match the generated floor plans")
    return len(results)


def verify(bundle_path, report_path, *, audit=False):
    with ZipFile(bundle_path) as bundle, ZipFile(report_path) as archive:
        bad_member = archive.testzip()
        if bad_member is not None:
            raise ValueError(f"Retest archive integrity failed for {bad_member}")
        report = json.loads(archive.read("summary.json"))
        summary = report["summary"]
        count = verify_split(archive, bundle.read("test.jsonl"), report["plans"], summary["selected_workflow"],
                             summary["test_examples"], summary["test_sha256"])
        if audit:
            fresh = summary["fresh_audit"]
            audit_count = verify_split(archive, bundle.read("audit-layouts.jsonl"), report["fresh_audit_plans"],
                                       fresh["selected_geometry_only"], fresh["examples"], summary["audit_sha256"],
                                       prefix="fresh-audit/")
            print(f"Verified all {audit_count} independent audit plans and their placement metrics")
    return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--audit", action="store_true", help="Also verify the independent audit supplied in the bundle")
    args = parser.parse_args()
    count = verify(args.bundle, args.report, audit=args.audit)
    print(f"Verified all {count} fixed-test floor plans and their placement metrics: {args.report}")


if __name__ == "__main__":
    main()
