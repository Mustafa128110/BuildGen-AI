"""Import RPLAN training polygons and reserve unseen ResPlan comparison splits."""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np
from scipy.io import loadmat
from shapely import contains_xy, make_valid
from shapely.affinity import translate
from shapely.errors import GEOSException
from shapely.geometry import Polygon, mapping, shape
from shapely.ops import unary_union

from prepare_geometry_expansion import encode, held_families, sample_holdout
from prepare_layout_views import layout_arrays
from entrance_transfer_data import rplan_annotation
from layout_template_prior import ORIENTATIONS, orient_mask
from placement_data import envelope_frame, to_grid
from retest_polygons import polygon_parts
from room_connections import training_examples


TYPES = {0: "living", 1: "bedroom", 2: "kitchen", 3: "bathroom", 5: "bedroom", 7: "bedroom",
         8: "bedroom", 9: "balcony", 11: "storage"}
MATCH_TYPES = ("balcony", "bathroom", "bedroom", "kitchen", "living")
SIDE = 16
AXIS = (np.arange(SIDE) + 0.5) * 255 / SIDE
GX, GY = np.meshgrid(AXIS, AXIS)
BIT_COUNTS = np.unpackbits(np.arange(256, dtype=np.uint8)[:, None], axis=1).sum(axis=1).astype(np.uint8)


def geometry_payload(record):
    boundary = np.asarray(record["boundary"])
    corner_rows = boundary[boundary[:, 3] == 0, :2]
    if len(corner_rows) < 3 or not np.isfinite(corner_rows).all():
        raise ValueError("Invalid building boundary")
    envelope = Polygon(corner_rows)
    if not envelope.is_valid or envelope.area <= 0:
        raise ValueError("Invalid building boundary")
    room_types = [TYPES.get(int(code)) for code in np.atleast_1d(record["rType"])]
    if not 3 <= len(room_types) <= 16 or None in room_types:
        raise ValueError("Unsupported room program")
    raw_rooms = record["rBoundary"]
    if len(raw_rooms) != len(room_types):
        raise ValueError("Missing room boundaries")
    polygons = []
    for outline in raw_rooms:
        if len(outline) < 3 or not np.isfinite(outline).all():
            raise ValueError("Invalid room boundary coordinates")
        fixed = unary_union(polygon_parts(make_valid(Polygon(outline))))
        if fixed.area <= 3 or fixed.difference(envelope).area > 0.01 * fixed.area:
            raise ValueError("Invalid or out-of-envelope room")
        polygons.append(unary_union(polygon_parts(fixed.intersection(envelope))))
        if polygons[-1].area <= 3:
            raise ValueError("Room collapsed against envelope")
    if any(first.intersection(second).area > 0.01 * min(first.area, second.area)
           for first, second in combinations(polygons, 2)):
        raise ValueError("Overlapping room annotations")

    min_x, min_y, _, _ = envelope.bounds
    geometries, spaces, reference_rooms = [], [], []
    ids = {}
    ordinal = Counter()
    for index in sorted(range(len(room_types)), key=lambda row: (room_types[row], -polygons[row].area, row)):
        kind = room_types[index]
        identifier = f"{kind}_{ordinal[kind]}"
        ids[index] = identifier
        ordinal[kind] += 1
        geometry = translate(polygons[index], -min_x, -min_y)
        x, y, right, bottom = geometry.bounds
        spaces.append({"id": identifier, "type": kind, "measurements": {"bounding_width_source_units": right - x,
                       "bounding_depth_source_units": bottom - y, "area_source_units_squared": geometry.area}})
        reference_rooms.append({"id": identifier, "type": kind, "geometry": mapping(geometry)})
        geometries.append((kind, geometry))

    edge_rows = np.asarray(record["rEdge"]).reshape(-1, 3)
    edges = {tuple(sorted((ids[int(first)], ids[int(second)]))) for first, second, _ in edge_rows
             if first != second and int(first) in ids and int(second) in ids}
    request = {"schema_version": "buildgen-layout-1.0", "units": "source_units", "storeys": 1,
               "building_envelope": mapping(translate(envelope, -min_x, -min_y)), "rooms": spaces, "entrances": [],
               "connections": [{"from": first, "to": second, "type": "adjacency"} for first, second in sorted(edges)]}
    reference = {"coordinate_system": "plan_local", "units": request["units"], "rooms": reference_rooms, "entrances": []}
    return request, reference, geometries


def signature(request, geometries):
    envelope, frame = envelope_frame(request)
    mask = np.zeros((1 + len(MATCH_TYPES), SIDE, SIDE), dtype=bool)
    mask[0] = contains_xy(to_grid(make_valid(envelope), frame), GX, GY)
    counts = Counter()
    for kind, polygon in geometries:
        if kind in MATCH_TYPES:
            counts[kind] += 1
            mask[1 + MATCH_TYPES.index(kind)] |= contains_xy(to_grid(polygon, frame), GX, GY)
    widths = frame[2:]
    aspect = min(widths) / max(widths)
    return tuple(counts[kind] for kind in MATCH_TYPES), mask, aspect


class SimilarLayouts:
    def __init__(self):
        self.groups = defaultdict(list)

    def add(self, item):
        key, mask, aspect = item
        packed = np.packbits(mask.reshape(len(mask), -1), axis=1)
        counts = BIT_COUNTS[packed].sum(axis=1)
        self.groups[key].append((packed, counts, aspect))

    def has_match(self, item):
        key, mask, aspect = item
        comparable = [(packed, counts) for packed, counts, ratio in self.groups.get(key, ()) if abs(ratio - aspect) <= 0.085]
        if not comparable:
            return False
        packed_masks, packed_counts = zip(*comparable, strict=True)
        bank, counts = np.stack(packed_masks), np.stack(packed_counts)
        query = mask.sum(axis=(1, 2))
        for view in ORIENTATIONS:
            oriented = np.packbits(orient_mask(mask, view).reshape(len(mask), -1), axis=1)
            envelope_intersection = BIT_COUNTS[bank[:, 0] & oriented[0]].sum(axis=1)
            eligible = envelope_intersection >= (counts[:, 0] + query[0] - envelope_intersection) * 0.91
            if not eligible.any():
                continue
            intersection = BIT_COUNTS[bank[eligible, 1:] & oriented[1:]].sum(axis=(1, 2))
            union = counts[eligible, 1:].sum(axis=1) + query[1:].sum() - intersection
            if np.any(intersection >= union * 0.87):
                return True
        return False


def index_resplan(sft_dir):
    index = SimilarLayouts()
    for split in ("validation", "test", "train", "augmented"):
        with (sft_dir / f"{split}.jsonl").open(encoding="utf-8") as source:
            for row in map(json.loads, source):
                request = json.loads(row["prompt"][-1]["content"])
                reference = json.loads(row["completion"][0]["content"])
                try:
                    index.add(signature(request, [(room["type"], shape(room["geometry"])) for room in reference["rooms"]]))
                except (ValueError, GEOSException) as error:
                    if split in ("validation", "test"):
                        raise ValueError(f"Cannot audit reserved ResPlan {row['plan_id']}") from error
        print(f"Indexed ResPlan {split} geometry", flush=True)
    return index


def collect(path, index, count, *, include_connections=False, include_entrances=False, prefix=(), previous_rejections=None):
    plans = loadmat(path, variable_names=("data",), simplify_cells=True)["data"]
    rng = np.random.default_rng(806)
    records, ids, connection_samples, entrance_samples = [], list(prefix), [], []
    rejections = Counter(previous_rejections or {})
    previous_ids = iter(row["plan_id"] for row in prefix)
    previous_lookup = {row["plan_id"] for row in prefix}
    next_previous = next(previous_ids, None)
    restored = 0
    seen = set()
    for candidate in rng.permutation(len(plans)):
        plan = plans[candidate]
        name = str(plan["name"])
        if next_previous is not None:
            if name in seen:
                continue
            seen.add(name)
            if name == next_previous:
                request, _, geometries = geometry_payload(plan)
                index.add(signature(request, geometries))
                next_previous = next(previous_ids, None)
                restored += 1
                if restored % 5000 == 0 or next_previous is None:
                    print(f"Restored {restored} audited RPLAN layouts to the duplicate index", flush=True)
            elif name in previous_lookup:
                raise ValueError("The existing RPLAN identities are out of order in this source")
            continue
        if name in seen:
            rejections["duplicate_id"] += 1
            continue
        seen.add(name)
        try:
            request, reference, geometries = geometry_payload(plan)
            item = signature(request, geometries)
            if index.has_match(item):
                rejections["similar_geometry"] += 1
                continue
            arrays = layout_arrays({"prompt": [{"content": json.dumps(request)}], "completion": [{"content": json.dumps(reference)}]})
        except (ValueError, GEOSException, TypeError) as error:
            rejections[str(error)] += 1
            continue
        index.add(item)
        records.append(arrays)
        if include_connections:
            values, labels = training_examples(request, reference, rplan=True)
            connection_samples.append((values, labels))
        if include_entrances:
            annotation = rplan_annotation(plan, request, reference)
            if annotation is not None:
                entrance_samples.append(annotation)
        ids.append({"source": "RPLAN Graph2Plan training split", "plan_id": name})
        if len(ids) % 1000 == 0:
            print(f"Accepted {len(ids)} RPLAN layouts", flush=True)
        if len(ids) == count:
            break
    if next_previous is not None:
        raise ValueError("The supplied training prefix does not match the RPLAN source")
    if len(ids) < count:
        raise ValueError(f"Only {len(ids)} RPLAN layouts passed the audit")
    return records, ids, rejections, len(plans), connection_samples, entrance_samples


def evaluation_data(sft_dir, holdout_bundles, previous_reports):
    excluded = set()
    fixed = None
    license_text = None
    for path in holdout_bundles:
        with ZipFile(path) as archive:
            raw_test = archive.read("test.jsonl")
            if fixed is not None and raw_test != fixed:
                raise ValueError("Historical holdout bundle changed the fixed eight")
            fixed = raw_test
            license_text = archive.read("ResPlan-LICENSE.txt")
            for filename in ("test.jsonl", "validation-layouts.jsonl", "calibration-layouts.jsonl", "audit-layouts.jsonl"):
                excluded.update(held_families(archive, filename))
    previous_audits = set()
    for path in previous_reports:
        with ZipFile(path) as archive:
            report = json.loads(archive.read("summary.json"))
            previous_audits.update(plan["plan_id"] for plan in report["fresh_audit_plans"])
    with (sft_dir / "test.jsonl").open(encoding="utf-8") as source:
        historical = {row["plan_id"]: row["family_id"] for row in map(json.loads, source)
                      if row["plan_id"] in previous_audits}
    if set(historical) != previous_audits:
        raise ValueError("An earlier audit plan is absent from the ResPlan SFT test split")
    excluded.update(historical.values())
    calibration = sample_holdout(sft_dir / "validation.jsonl", "val", excluded, 112, 807)
    audit = sample_holdout(sft_dir / "test.jsonl", "test", excluded | {row["family_id"] for row in calibration}, 96, 808)
    return fixed, encode(calibration), encode(audit), license_text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("sft-dir", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    for name in ("rplan-train", "arrays", "reuse-training", "connection-arrays", "entrance-arrays", "extend-bundle", "extend-arrays"):
        parser.add_argument(f"--{name}", type=Path)
    parser.add_argument("--holdout-bundle", type=Path, action="append", required=True)
    parser.add_argument("--previous-report", type=Path, action="append", default=[])
    parser.add_argument("--count", type=int, default=6500)
    args = parser.parse_args()
    if args.count < 1 or args.output.exists():
        parser.error("Use a positive count and a new output path")
    if not args.reuse_training and (not args.rplan_train or not args.arrays or args.arrays.exists()):
        parser.error("Supply the RPLAN training file and a new arrays path when importing layouts")
    if args.connection_arrays and (args.reuse_training or args.connection_arrays.exists()):
        parser.error("Connection arrays require a new training import and a new output path")
    if args.entrance_arrays and (args.reuse_training or args.entrance_arrays.exists()):
        parser.error("Entrance arrays require a new training import and a new output path")
    if bool(args.extend_bundle) != bool(args.extend_arrays):
        parser.error("Supply both the existing bundle and arrays to extend an earlier import")
    if args.extend_bundle and (args.reuse_training or args.connection_arrays or args.entrance_arrays):
        parser.error("An extension reuses polygon arrays and writes a new training bundle")

    fixed, calibration, audit, license_text = evaluation_data(args.sft_dir, args.holdout_bundle, args.previous_report)
    test_sha256 = hashlib.sha256(fixed).hexdigest()
    if args.reuse_training:
        with ZipFile(args.reuse_training) as archive:
            manifest = json.loads(archive.read("manifest.json"))
            training_ids = archive.read("rplan-training-ids.jsonl")
        if (manifest["test_sha256"] != test_sha256
                or hashlib.sha256(training_ids).hexdigest() != manifest["rplan_training_ids_sha256"]):
            raise ValueError("Reused training identities or fixed test do not match the source manifest")
    else:
        prefix, existing, rejected = [], {}, None
        if args.extend_bundle:
            with ZipFile(args.extend_bundle) as archive:
                previous = json.loads(archive.read("manifest.json"))
                raw_ids = archive.read("rplan-training-ids.jsonl")
            prefix = list(map(json.loads, raw_ids.splitlines()))
            if (hashlib.sha256(raw_ids).hexdigest() != previous["rplan_training_ids_sha256"] or previous["test_sha256"] != test_sha256
                    or len({row["plan_id"] for row in prefix}) != len(prefix)
                    or len(prefix) != previous["additional_rplan_layouts"] or len(prefix) >= args.count):
                raise ValueError("The training extension must preserve the existing IDs and add new layouts")
            with np.load(args.extend_arrays, allow_pickle=False) as arrays:
                if (str(arrays["variant_sha256"]) != previous["rplan_training_ids_sha256"] or str(arrays["test_sha256"]) != test_sha256
                        or len(arrays["offsets"]) != len(prefix) + 1):
                    raise ValueError("The polygon arrays do not belong to the audited existing bundle")
                existing = {name: arrays[name] for name in ("types", "features", "contexts", "centered_envelopes", "points", "masks", "offsets")}
            rejected = previous.get("rejected")
        records, ids, rejections, available, connections, entrances = collect(
            args.rplan_train, index_resplan(args.sft_dir), args.count,
            include_connections=args.connection_arrays is not None, include_entrances=args.entrance_arrays is not None,
            prefix=prefix, previous_rejections=rejected)
        types, features, contexts, envelopes, points, masks = zip(*records, strict=True)
        base_offsets = existing.get("offsets", np.array([0]))
        offsets = np.r_[base_offsets, base_offsets[-1] + np.cumsum([len(row) for row in types])]
        training_ids = encode(ids)
        manifest = {"source": "RPLAN via Graph2Plan", "additional_rplan_layouts": len(ids), "source_train_pool": available,
                    "additional_rplan_rooms": int(offsets[-1]), "rejected": dict(rejections),
                    "rplan_training_ids_sha256": hashlib.sha256(training_ids).hexdigest()}
        new_arrays = {"types": np.concatenate(types), "features": np.concatenate(features), "contexts": np.concatenate(contexts),
                      "centered_envelopes": np.stack(envelopes), "points": np.concatenate(points), "masks": np.concatenate(masks)}
        array_data = {name: np.concatenate((existing[name], value)) if name in existing else value for name, value in new_arrays.items()}
        with args.arrays.open("xb") as output:
            np.savez_compressed(output, **array_data, offsets=offsets, variant_sha256=manifest["rplan_training_ids_sha256"], test_sha256=test_sha256)
        if args.connection_arrays:
            columns, gaps = zip(*connections, strict=True)
            manifest["rplan_connection_examples"] = sum(len(gap) for gap in gaps)
            with args.connection_arrays.open("xb") as output:
                np.savez_compressed(output, columns=np.concatenate(columns), gap_pct=np.concatenate(gaps), rplan_layouts=len(ids),
                                    rplan_training_ids_sha256=manifest["rplan_training_ids_sha256"], test_sha256=test_sha256)
        if args.entrance_arrays:
            coordinates, frames, sizes, room_contexts, lines = zip(*entrances, strict=True)
            manifest["rplan_entrance_annotations"] = len(lines)
            with args.entrance_arrays.open("xb") as output:
                np.savez_compressed(output, coordinates=np.concatenate(coordinates), offsets=np.r_[0, np.cumsum([len(c) for c in coordinates])],
                                    frames=np.asarray(frames), sizes=np.asarray(sizes), contexts=np.asarray(room_contexts), lines=np.stack(lines),
                                    rplan_layouts=len(ids), rplan_training_ids_sha256=manifest["rplan_training_ids_sha256"], test_sha256=test_sha256)
    manifest.update(test_count=len(fixed.splitlines()), test_sha256=test_sha256, calibration_count=len(calibration.splitlines()),
                    calibration_sha256=hashlib.sha256(calibration).hexdigest(), audit_count=len(audit.splitlines()),
                    audit_sha256=hashlib.sha256(audit).hexdigest())
    with ZipFile(args.output, "x", ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", json.dumps(manifest, indent=2) + "\n")
        archive.writestr("rplan-training-ids.jsonl", training_ids)
        archive.writestr("test.jsonl", fixed)
        archive.writestr("calibration-layouts.jsonl", calibration)
        archive.writestr("audit-layouts.jsonl", audit)
        archive.writestr("ResPlan-LICENSE.txt", license_text)
    print(json.dumps(manifest, indent=2), flush=True)


if __name__ == "__main__":
    main()
