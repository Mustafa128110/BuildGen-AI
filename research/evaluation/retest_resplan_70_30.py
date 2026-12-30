"""Score a clean 70/30 model comparison on the full test and rendered subsets."""

import argparse
import hashlib
import json
import math
import shutil
import time
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, is_zipfile

import numpy as np
import torch
from safetensors import safe_open
from shapely import contains_xy
from shapely.errors import GEOSException
from shapely.geometry import Point

from evaluate_local_geometry import prepare, read_split, score, write_plans
from entrance_ranker import EntranceRanker
from evaluate_placements import score_placements
from layout_template_prior import ORIENTATIONS, orient_mask
from layout_view_model import (CENTER_CELLS, CENTER_POINTS, CENTER_SIZE, MASK_CELLS, LayoutViewModel, encode,
                               mix_learned_view, swap_dimensions)
from placement_data import GRID_MAX, reference_spaces, to_grid, to_plan_local
from retest_entrance_transfer import fit_door_sizes, rank as rendered_rank, summarize
from retest_room_dimensions import apply as fit_dimensions
from retest_room_graph import area_policy, fit_areas
from spatial_layout_prior import COARSE_X, COARSE_Y, RESOLUTION, X, Y, LayoutPrior, describe, layout_context, measurements
from verify_placement_retest import verify


RAW_POLICIES = ("native", "augmented", "augmented_ensemble", "native_augmented_blend", "native_view_blend")
RENDER_POLICIES = {"native": ("native", False, False), "native_refined": ("native", True, False),
                   "augmented": ("augmented", False, False), "augmented_refined": ("augmented", True, False),
                   "native_ranked_refined": ("native", True, True), "augmented_ranked_refined": ("augmented", True, True)}


def periodic(waiting, predicate, limit):
    deadline = time.monotonic() + limit
    while not predicate() and time.monotonic() < deadline:
        time.sleep(2)
    if not predicate():
        raise FileNotFoundError(waiting)


def checked_rows(archive, member, expected, count):
    raw = archive.read(member)
    rows = list(map(json.loads, raw.splitlines()))
    if hashlib.sha256(raw).hexdigest() != expected or len(rows) != count or len({row["plan_id"] for row in rows}) != count:
        raise ValueError(f"Unexpected contents in {member}")
    return rows


def split_rows(bundle):
    with ZipFile(bundle) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        families = archive.read("family-split.jsonl")
        if hashlib.sha256(families).hexdigest() != manifest["split_sha256"]:
            raise ValueError("Family split checksum changed")
        partitions = {row["family_id"]: row["partition"] for row in map(json.loads, families.splitlines())}
        train = list(map(json.loads, archive.read("train-ids.jsonl").splitlines()))
        calibration = checked_rows(archive, "calibration-layouts.jsonl", manifest["calibration_sha256"], manifest["calibration_count"])
        test = checked_rows(archive, "full-test.jsonl", manifest["full_test_sha256"], manifest["test_originals"])
        fixed = read_split(archive, "test.jsonl", "test", manifest["test_count"], manifest["test_sha256"])
        audit = read_split(archive, "audit-layouts.jsonl", "test", manifest["audit_count"], manifest["audit_sha256"])
    for row_set, name in ((train, "train"), (calibration, "calibration"), (test, "test"), (fixed, "test"), (audit, "test")):
        if any(partitions.get(row["family_id"]) != name for row in row_set):
            raise ValueError(f"Rows crossed the {name} family boundary")
    test_ids = {row["plan_id"] for row in test}
    if not {row["plan_id"] for row in fixed + audit} <= test_ids or len(train) != manifest["optimizer_layouts"]:
        raise ValueError("The benchmark or optimizer selection is inconsistent with the recorded split")
    if {row["family_id"] for row in fixed} & {row["family_id"] for row in audit}:
        raise ValueError("The rendered audit overlaps the regression set")
    return manifest, calibration, test, fixed, audit


def forward(model, kinds, features, contexts, silhouette, views):
    batches = [encode(kinds, swap_dimensions(features) if view[0] else features, contexts, orient_mask(silhouette, view)) for view in views]
    with torch.inference_mode():
        logits = model(torch.from_numpy(np.concatenate(batches)))
        masks, centers = logits.split((MASK_CELLS, CENTER_CELLS), dim=1)
        masks = masks.sigmoid().numpy().reshape(len(views), len(kinds), RESOLUTION, RESOLUTION)
        centers = centers.softmax(dim=1).numpy().reshape(len(views), len(kinds), CENTER_SIZE, CENTER_SIZE)
    native = (masks[0], centers[0])
    if len(views) == 1:
        return native, native
    inverse = [(swap, flip_y, flip_x) if swap else (swap, flip_x, flip_y) for swap, flip_x, flip_y in views[1:]]
    ensembled = tuple(0.5 * (arrays[0] + np.mean([orient_mask(array, view) for array, view in zip(arrays[1:], inverse, strict=True)], axis=0))
                       for arrays in (masks, centers))
    return native, ensembled


def predict(request, native, augmented, geometry, policies):
    _, frame, grid, spaces, kinds, features, _ = geometry
    contexts = layout_context(request, spaces, frame)
    silhouette = np.broadcast_to(contains_xy(grid, COARSE_X, COARSE_Y), (len(spaces), *COARSE_X.shape))
    result = {}
    if {"native", "native_augmented_blend", "native_view_blend"}.intersection(policies):
        result["native"], _ = forward(native, kinds, features, contexts, silhouette, ORIENTATIONS[:1])
    if set(policies) - {"native"}:
        views = ORIENTATIONS if {"augmented_ensemble", "native_augmented_blend"}.intersection(policies) else ORIENTATIONS[:1]
        result["augmented"], result["augmented_ensemble"] = forward(augmented, kinds, features, contexts, silhouette, views)
    if "native_augmented_blend" in policies:
        result["native_augmented_blend"] = tuple(0.34 * a + 0.66 * b for a, b in zip(result["native"], result["augmented_ensemble"], strict=True))
    if "native_view_blend" in policies:
        result["native_view_blend"] = tuple(0.42 * a + 0.58 * b for a, b in zip(result["native"], result["augmented"], strict=True))
    return {name: result[name] for name in policies}


def raw_points(geometry, masks, centers):
    _, frame, grid, _, kinds, _, _ = geometry
    inside = contains_xy(grid, CENTER_POINTS[:, 0], CENTER_POINTS[:, 1])
    support = masks.reshape(len(kinds), CENTER_SIZE, 2, CENTER_SIZE, 2).mean(axis=(2, 4))
    ranking = centers * (0.25 + 0.75 * support)
    choices = CENTER_POINTS[np.argmax(np.where(inside[None, :], ranking.reshape(len(kinds), -1), -1), axis=1)]
    if not inside.any():
        point = grid.representative_point()
        choices = np.tile((point.x, point.y), (len(kinds), 1))
    return to_plan_local(choices, frame)


def raster_ious(masks, expected, envelope_mask, quota):
    valid = np.flatnonzero(envelope_mask.ravel())
    results = []
    for probability, reference, cells in zip(masks, expected, quota, strict=True):
        take = min(len(valid), int(cells))
        if take:
            quality = probability.ravel()[valid]
            chosen = valid[np.argpartition(-quality, take - 1)[:take]]
            intersection = int(reference.ravel()[chosen].sum())
        else:
            intersection = 0
        union = int(reference.sum()) + take - intersection
        results.append(intersection / union if union else 1.0)
    return results


def raw_metrics(rows, native, augmented, policies, *, log_every=0):
    results = {name: {"room_hits": 0, "rooms": 0, "entrance_hits": 0, "entrances": 0, "room_error": 0.0,
                      "entrance_error": 0.0, "room_iou": 0.0} for name in policies}
    saved, exclusions = [], []
    for index, row in enumerate(rows, 1):
        request = json.loads(row["prompt"][-1]["content"])
        reference = json.loads(row["completion"][0]["content"])
        try:
            geometry = describe(request)
            envelope, frame, grid, _, _, features, _ = geometry
            if grid.is_empty or not np.isfinite(features).all():
                raise ValueError("Model input has an empty envelope or non-finite features")
            truth = list(reference_spaces(request, reference))
            room_count = len(request["rooms"])
            reference_masks = [contains_xy(to_grid(polygon, frame), X, Y) for _, _, polygon in truth[:room_count]]
            envelope_mask = contains_xy(grid, X, Y)
            quotas = np.maximum(1, np.rint([measurements(request, room, frame)[2] * RESOLUTION**2 for room in request["rooms"]])).astype(int)
            outputs = predict(request, native, augmented, geometry, policies)
            diagonal = math.hypot(*frame[2:])
            data = {}
            for name, (masks, centers) in outputs.items():
                points = raw_points(geometry, masks, centers)
                hits, distances = [], []
                for position, (_, _, actual) in zip(points, truth, strict=True):
                    point = Point(position)
                    hits.append(int(actual.covers(point)))
                    distances.append(100 * actual.distance(point) / diagonal)
                data[name] = (points, hits, distances, raster_ious(masks[:room_count], reference_masks, envelope_mask, quotas))
        except (ValueError, GEOSException) as error:
            exclusions.append({"plan_id": row["plan_id"], "reason": str(error)})
            continue
        for name, (_, hits, distances, ious) in data.items():
            target = results[name]
            target["room_hits"] += sum(hits[:room_count])
            target["rooms"] += room_count
            target["entrance_hits"] += sum(hits[room_count:])
            target["entrances"] += len(hits) - room_count
            target["room_error"] += sum(distances[:room_count])
            target["entrance_error"] += sum(distances[room_count:])
            target["room_iou"] += sum(ious)
        saved.append({"plan_id": row["plan_id"], "points": {name: entry[0] for name, entry in data.items()}})
        if log_every and index % log_every == 0:
            print(f"Scored {index}/{len(rows)} full-test records", flush=True)
    for key, target in results.items():
        results[key] = {"rooms_in_reference": target["room_hits"], "rooms": target["rooms"],
                        "entrances_in_reference": target["entrance_hits"], "entrances": target["entrances"],
                        "mean_room_distance_pct_diagonal": target["room_error"] / max(1, target["rooms"]),
                        "mean_entrance_distance_pct_diagonal": target["entrance_error"] / max(1, target["entrances"]),
                        "mean_room_raster_iou": target["room_iou"] / max(1, target["rooms"])}
    return {"total": len(rows), "scored": len(saved), "excluded": exclusions, "metrics": results}, saved


def raw_rank(report):
    return (0.84 * report["mean_room_raster_iou"] + 0.50 * report["rooms_in_reference"] / max(1, report["rooms"])
            + 0.16 * report["entrances_in_reference"] / max(1, report["entrances"])
            - 0.009 * report["mean_room_distance_pct_diagonal"] - 0.003 * report["mean_entrance_distance_pct_diagonal"])


def render_rows(rows, prepared, native, augmented, raw_policy, entrance=None):
    base, fallbacks = prepared
    mixed = []
    for request, reference, prediction in base:
        geometry = describe(request)
        masks, centers = predict(request, native, augmented, geometry, (raw_policy,))[raw_policy]
        order = np.argsort(-centers.reshape(len(masks), -1), axis=1, kind="stable")[:, :24]
        top = np.take_along_axis(centers.reshape(len(masks), -1), order, axis=1)
        neighbors = [(CENTER_POINTS[points], weights / weights.sum()) for points, weights in zip(order, top, strict=True)]
        mixed.append((request, reference, mix_learned_view(request, prediction, (masks, neighbors), 0.62, 0.60)))
    return score(rows, mixed, fallbacks, entrance, 1.25)


def refine(rows, results):
    sized = fit_areas(rows, results)
    shared = area_policy(rows, sized, "balance_shared_boundaries", None)
    dimensions = fit_dimensions(rows, shared, "fit_requested_dimensions", None)
    return fit_door_sizes(rows, dimensions)


def check_saved_predictions(rows, saved, report):
    """Independently recompute point hits from serialized full-test predictions."""
    by_id = {row["plan_id"]: row for row in rows}
    ids = {row["plan_id"] for row in saved}
    exclusions = {row["plan_id"] for row in report["excluded"]}
    if ids & exclusions or (ids | exclusions) != set(by_id) or len(ids) != report["scored"]:
        raise ValueError("The raw predictions and exclusions do not account for the entire 30% holdout")
    counts = {name: np.zeros(4, dtype=int) for name in report["metrics"]}
    for prediction in saved:
        row = by_id[prediction["plan_id"]]
        request = json.loads(row["prompt"][-1]["content"])
        reference = json.loads(row["completion"][0]["content"])
        for name, points in prediction["points"].items():
            entries = score_placements(request, reference, points)
            room_hits = sum(entry["in_reference"] for entry in entries if entry["group"] == "rooms")
            entrance_hits = sum(entry["in_reference"] for entry in entries if entry["group"] == "entrances")
            counts[name] += [room_hits, len(request["rooms"]), entrance_hits, len(request["entrances"])]
    for name, measured in counts.items():
        expected = report["metrics"][name]
        if measured.tolist() != [expected[key] for key in ("rooms_in_reference", "rooms", "entrances_in_reference", "entrances")]:
            raise ValueError(f"The saved full-test points did not reproduce {name} hit counts")


def reuse_raw(args, manifest, aug_policy):
    if not (args.reuse_raw and args.reuse_models and is_zipfile(args.reuse_raw) and is_zipfile(args.reuse_models)):
        return None
    with ZipFile(args.reuse_raw) as archive:
        previous = json.loads(archive.read("summary.json"))["summary"]
        if (previous["split"]["full_test_sha256"] != manifest["full_test_sha256"] or previous["augmented_policy"] != aug_policy):
            return None
        points = list(map(json.loads, archive.read("full-test-points.jsonl").splitlines()))
    with ZipFile(args.reuse_models) as archive:
        for path, member in ((args.native, "native.safetensors"), (args.augmented, "augmented.safetensors")):
            if archive.read(member) != path.read_bytes():
                return None
    print("Reusing full-test predictions for byte-identical checkpoints and the same inference policy", flush=True)
    return previous["full_test_raw"], points


def run(args):
    if args.output_dir.exists() or args.models.exists():
        raise FileExistsError("Choose new report and model-package paths")
    torch.set_num_threads(2)
    manifest, calibration, test, fixed, audit = split_rows(args.bundle)
    prior = LayoutPrior(args.prior)
    with np.load(args.prior, allow_pickle=False) as archive:
        if str(archive["split_sha256"]) != manifest["split_sha256"] or prior.train_count != manifest["geometry_prior_families"]:
            raise ValueError("The geometry prior does not come from the clean training families")
    if not all(path.exists() for path in (args.native, args.augmented)):
        print("Waiting for the two fresh ResPlan checkpoints", flush=True)
    periodic("fresh ResPlan checkpoints", lambda: all(path.is_file() and path.stat().st_size > 1_000_000 for path in (args.native, args.augmented)),
             args.wait_for_weights)
    native, augmented = (LayoutViewModel(path, prior) for path in (args.native, args.augmented))
    for checkpoint, mode in ((native, "native"), (augmented, "augmented")):
        if checkpoint.metadata["split_sha256"] != manifest["split_sha256"] or checkpoint.metadata["mode"] != mode:
            raise ValueError("The checkpoints are not from the specified model and clean split")

    calibration_raw, _ = raw_metrics(calibration, native.model, augmented.model, RAW_POLICIES)
    aug_policy = max(RAW_POLICIES[1:], key=lambda method: raw_rank(calibration_raw["metrics"][method]))
    print(f"Train-side raw calibration selected {aug_policy}: {json.dumps(calibration_raw['metrics'])}", flush=True)
    prepared = prepare(calibration, prior)
    old = render_rows(calibration, prepared, native.model, augmented.model, "native")
    new = render_rows(calibration, prepared, native.model, augmented.model, aug_policy)
    calibration_rendered = {"native": summarize(calibration, old), "native_refined": summarize(calibration, refine(calibration, old)),
                            "augmented": summarize(calibration, new), "augmented_refined": summarize(calibration, refine(calibration, new))}
    entrance_ranker = None
    entrance_labels = None
    if args.entrance:
        if not args.entrance.exists():
            print("Waiting for the clean entrance ranker", flush=True)
        periodic("the clean entrance checkpoint", lambda: args.entrance.is_file() and args.entrance.stat().st_size > 20_000,
                 args.wait_for_weights)
        with safe_open(args.entrance, framework="pt") as archive:
            meta = archive.metadata()
            if meta["split_sha256"] != manifest["split_sha256"]:
                raise ValueError("The entrance ranker used a different family split")
            entrance_labels = int(meta["entrance_labels"])
        entrance_ranker = EntranceRanker(args.entrance, prior)
        for shape_mode, name in (("native", "native"), (aug_policy, "augmented")):
            ranked = render_rows(calibration, prepared, native.model, augmented.model, shape_mode, entrance_ranker)
            calibration_rendered[f"{name}_ranked_refined"] = summarize(calibration, refine(calibration, ranked))
    selected = max(calibration_rendered, key=lambda mode: rendered_rank(calibration_rendered[mode]))
    selected_type, use_refinement, use_ranker = RENDER_POLICIES[selected]
    print(f"Train-side rendered calibration selected {selected}: {json.dumps(calibration_rendered)}", flush=True)

    cached = reuse_raw(args, manifest, aug_policy)
    full, full_predictions = cached if cached else raw_metrics(test, native.model, augmented.model, ("native", aug_policy), log_every=500)
    check_saved_predictions(test, full_predictions, full)

    def paired(rows):
        geometry = prepare(rows, prior)
        before = render_rows(rows, geometry, native.model, augmented.model, "native")
        shape_mode = aug_policy if selected_type == "augmented" else "native"
        after = (render_rows(rows, geometry, native.model, augmented.model, shape_mode, entrance_ranker if use_ranker else None)
                 if selected_type == "augmented" or use_ranker else before)
        return before, refine(rows, after) if use_refinement else after

    fixed_before, fixed_after = paired(fixed)
    fresh_before, fresh_after = paired(audit)
    summary = {"selected_inference": selected, "augmented_policy": aug_policy, "split": manifest,
               "native_training": native.metadata, "augmented_training": augmented.metadata,
               "clean_entrance_training_labels": entrance_labels,
               "calibration_raw": calibration_raw, "calibration_rendered": calibration_rendered, "full_test_raw": full,
               "test_examples": len(fixed), "test_sha256": manifest["test_sha256"], "audit_sha256": manifest["audit_sha256"],
               "previous_workflow": summarize(fixed, fixed_before), "selected_workflow": summarize(fixed, fixed_after),
               "fresh_audit": {"examples": len(audit), "previous_geometry_only": summarize(audit, fresh_before),
                               "selected_geometry_only": summarize(audit, fresh_after)}}
    args.output_dir.mkdir(parents=True, exist_ok=False)
    audit_dir = args.output_dir / "fresh-audit"
    audit_dir.mkdir()
    payload = {"summary": summary, "plans": write_plans(args.output_dir, fixed, fixed_after),
               "fresh_audit_plans": write_plans(audit_dir, audit, fresh_after)}
    (args.output_dir / "summary.json").write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    with (args.output_dir / "full-test-points.jsonl").open("w", encoding="utf-8") as file:
        for record in full_predictions:
            file.write(json.dumps(record, separators=(",", ":"), allow_nan=False) + "\n")
    report_path = shutil.make_archive(str(args.output_dir), "zip", args.output_dir)
    verify(args.bundle, report_path, audit=True)
    with ZipFile(args.models, "x", ZIP_DEFLATED) as output:
        for path, name in ((args.native, "native.safetensors"), (args.augmented, "augmented.safetensors"), (args.prior, "training-prior.npz")):
            output.write(path, name)
        if args.entrance:
            output.write(args.entrance, "entrance.safetensors")
        directory = Path(__file__).parent
        for filename in ("retest_resplan_70_30.py", "train_resplan_70_30.py", "train_resplan_70_30_entrance.py", "layout_template_prior.py", "layout_view_model.py", "placement_data.py",
                         "evaluate_local_geometry.py", "evaluate_layouts.py", "evaluate_placements.py", "retest_placement_continuation.py",
                         "retest_polygons.py", "spatial_layout_prior.py", "retest_spatial_placement.py", "room_connections.py", "room_gap_model.py",
                         "entrance_ranker.py", "entrance_transfer_data.py", "entrance_transfer_model.py", "retest_entrance_transfer.py",
                         "retest_room_connections.py", "retest_room_dimensions.py", "retest_room_graph.py", "retest_room_recovery.py",
                         "retest_rplan_transfer.py", "room_graph_model.py", "room_recovery_model.py", "room_shape_model.py", "retest_layout_views.py",
                         "calibrate_rplan_anchors.py", "verify_placement_retest.py"):
            output.write(directory / filename, filename)
        output.writestr("selected-configuration.json", json.dumps({"renderer": selected, "augmentation_policy": aug_policy}, indent=2) + "\n")
        with ZipFile(args.bundle) as data:
            output.writestr("ResPlan-LICENSE.txt", data.read("ResPlan-LICENSE.txt"))
    print(json.dumps({"full_test": full, "fixed": summary["selected_workflow"], "audit": summary["fresh_audit"], "archive": report_path}), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("bundle", "prior", "native", "augmented", "output-dir", "models"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--wait-for-weights", type=int, default=0)
    parser.add_argument("--entrance", type=Path, help="Also calibrate the clean learned perimeter ranker")
    parser.add_argument("--reuse-raw", type=Path, help="Optionally reuse an existing full-test point report")
    parser.add_argument("--reuse-models", type=Path, help="Model package corresponding to --reuse-raw")
    run(parser.parse_args())


if __name__ == "__main__":
    main()
