"""Compare the parent and continued adapters on the unchanged eight layout plans."""

import argparse
import hashlib
import json
import shutil
from functools import partial
from pathlib import Path
from statistics import mean, median

from shapely.geometry import shape

from evaluate_placements import aggregate, score_and_build
from placement_data import GRID_MAX, GRID_REFLECTIONS, envelope_frame, placement_messages, placement_pattern, reflect_grid_point, to_plan_local
from retest_polygons import generate_centers, parse_centers


def read_split(data_dir, filename, split, count, checksum):
    data = (data_dir / filename).read_bytes()
    rows = [json.loads(line) for line in data.splitlines()]
    families = {row["family_id"] for row in rows}
    if (hashlib.sha256(data).hexdigest() != checksum or len(rows) != count or len(families) != count
            or any(row["split"] != split or row["family_split"] != split for row in rows)):
        raise ValueError(f"Split contents changed: {filename}")
    return rows


def generate_view(rows, adapter_dir, reflection):
    texts, _ = generate_centers(rows, adapter_dir, make_messages=partial(placement_messages, reflection=reflection),
                                pattern=placement_pattern, batch_size=8)
    proposals = []
    for row, text in zip(rows, texts, strict=True):
        request = json.loads(row["prompt"][-1]["content"])
        count = len(request["rooms"]) + len(request["entrances"])
        pairs = parse_centers(text, count)
        if any(not 0 <= coordinate <= GRID_MAX for pair in pairs for coordinate in pair):
            raise ValueError(f"Plan {row['plan_id']} has a point outside the placement grid")
        proposals.append([reflect_grid_point(pair, reflection) for pair in pairs])
    return proposals


def ensemble(views):
    return [[[round(median(axis)) for axis in zip(*points, strict=True)] for points in zip(*plan, strict=True)]
            for plan in zip(*views, strict=True)]


def layout_overlap(layout, reference):
    by_id = {room["id"]: shape(room["geometry"]) for room in reference["rooms"]}
    overlaps = []
    for room in layout["rooms"]:
        actual, expected = shape(room["geometry"]), by_id[room["id"]]
        overlaps.append(actual.intersection(expected).area / actual.union(expected).area)
    return overlaps


def evaluate(rows, proposals):
    results = []
    for row, proposal in zip(rows, proposals, strict=True):
        request = json.loads(row["prompt"][-1]["content"])
        reference = json.loads(row["completion"][0]["content"])
        _, frame = envelope_frame(request)
        layout, report = score_and_build(row, request, reference, to_plan_local(proposal, frame))
        report["room_polygon_iou"] = layout_overlap(layout, reference)
        results.append((layout, report))
    return results


def summarize(results):
    report = aggregate([{"result": result} for _, result in results], "result")
    report["mean_room_polygon_iou"] = mean(iou for _, result in results for iou in result["room_polygon_iou"])
    for key in ("valid_json", "coordinate_system_matches", "all_room_polygons_valid"):
        report[key] = sum(result[key] for _, result in results)
    return report


def retest(data_dir, adapter_dir, baseline_dir, output_dir):
    manifest = json.loads((data_dir / "manifest.json").read_text(encoding="utf-8"))
    validation = read_split(data_dir, "validation-layouts.jsonl", "val", manifest["validation_count"],
                            manifest["validation_layout_sha256"])
    test = read_split(data_dir, "test.jsonl", "test", manifest["test_count"], manifest["test_sha256"])
    validation_views = [generate_view(validation, adapter_dir, reflection) for reflection in GRID_REFLECTIONS]
    validation_reports = {"single_view": summarize(evaluate(validation, validation_views[0])),
                          "reflection_ensemble": summarize(evaluate(validation, ensemble(validation_views)))}
    selected = min(validation_reports, key=lambda name: (
        -validation_reports[name]["spatial_checks_passed"],
        validation_reports[name]["mean_room_distance_to_reference_pct_diagonal"],
        -validation_reports[name]["rooms_in_reference"],
    ))
    print(f"Validation selected {selected}: {json.dumps(validation_reports)}", flush=True)

    reflections = GRID_REFLECTIONS if selected == "reflection_ensemble" else GRID_REFLECTIONS[:1]
    test_views = [generate_view(test, adapter_dir, reflection) for reflection in reflections]
    test_proposals = ensemble(test_views) if selected == "reflection_ensemble" else test_views[0]
    parent_test = evaluate(test, generate_view(test, baseline_dir, GRID_REFLECTIONS[0]))
    continued_test = evaluate(test, test_proposals)

    output_dir.mkdir(parents=True, exist_ok=True)
    plans = []
    for row, proposal, (_, parent), (layout, continued) in zip(test, test_proposals, parent_test, continued_test, strict=True):
        plan_id = row["plan_id"]
        (output_dir / f"{plan_id}.proposal.txt").write_text(json.dumps(proposal), encoding="utf-8")
        (output_dir / f"{plan_id}.layout.json").write_text(json.dumps(layout, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        plans.append({"plan_id": plan_id, "valid_json": continued["valid_json"], "parent_adapter": parent,
                      "continued_adapter": continued})
    summary = {"test_examples": len(test), "validation_examples": len(validation), "test_sha256": manifest["test_sha256"],
               "selected_inference": selected, "validation": validation_reports, "parent_adapter": summarize(parent_test),
               "continued_adapter": summarize(continued_test)}
    (output_dir / "summary.json").write_text(json.dumps({"summary": summary, "plans": plans}, indent=2, allow_nan=False) + "\n",
                                             encoding="utf-8")
    shutil.copyfile(adapter_dir / "metrics.json", output_dir / "training-metrics.json")
    archive = Path(shutil.make_archive(str(output_dir), "zip", output_dir))
    print(f"Continuation evaluation summary {json.dumps(summary)}", flush=True)
    return archive


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--adapter-dir", type=Path, required=True)
    parser.add_argument("--baseline-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    retest(args.data_dir, args.adapter_dir, args.baseline_dir, args.output_dir)


if __name__ == "__main__":
    main()
