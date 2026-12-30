"""Prepare compact, split-safe conversational SFT records from ResPlan polygons.

Duplicate families are detected geometrically, including rotated, mirrored, and
uniformly scaled layouts. Cross-split families move to their highest-priority
original held-out split. Augmentations retain a separate file and a family label.
Every source record is exported without token truncation.
"""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2
import numpy as np
from scipy.spatial import cKDTree
from shapely import set_precision
from shapely.errors import GEOSException
from shapely.geometry import mapping, shape
from shapely.ops import unary_union

from extract_resplan import PROJECT_ROOT, RESEARCH_DATA_ROOT, ROOT, load_split_map
from polygon_training_data import integer_coordinates


MODEL_ID = "Qwen/Qwen2.5-1.5B-Instruct"
MASK_SIZE = 48
FEATURE_TOLERANCE = 0.075
MASK_IOU_THRESHOLD = 0.90
CATEGORY_IOU_THRESHOLD = 0.75
POPCOUNT = np.unpackbits(np.arange(256, dtype=np.uint8)[:, None], axis=1).sum(axis=1)
SPLIT_PRIORITY = {"train": 0, "val": 1, "test": 2}
FILE_NAMES = {"train": "train.jsonl", "val": "validation.jsonl", "test": "test.jsonl", "augmented": "augmented.jsonl"}
SCHEMA = "buildgen-layout-1.0"
EMPTY_GEOMETRY = {"type": "MultiPolygon", "coordinates": []}
SYSTEM_MESSAGE = (
    "You generate single-storey residential floor plans from structured design requirements. "
    "Return a single valid JSON object using schema_version buildgen-layout-1.0 and the supplied coordinate units. "
    "Use the requested room and entrance IDs, measurements, building envelope and connections. "
    "Represent rooms, walls, doors, windows and other spaces with GeoJSON geometry in local plan coordinates. "
    "Include the fields schema_version, units, coordinate_system, rooms, entrances, walls, doors, "
    "windows, interior_boundary, additional_spaces and connections. Return JSON only."
)


@dataclass
class Fingerprint:
    plan_id: int
    source_split: str
    signature: tuple
    features: np.ndarray
    masks: np.ndarray


class Families:
    def __init__(self, ids):
        self.parent = {plan_id: plan_id for plan_id in ids}

    def root(self, plan_id):
        while self.parent[plan_id] != plan_id:
            self.parent[plan_id] = self.parent[self.parent[plan_id]]
            plan_id = self.parent[plan_id]
        return plan_id

    def merge(self, a, b):
        a, b = self.root(a), self.root(b)
        if a == b:
            return False
        self.parent[max(a, b)] = min(a, b)
        return True


def polygon_parts(geometry):
    if geometry.is_empty:
        return []
    if geometry.geom_type == "Polygon":
        return [geometry]
    if hasattr(geometry, "geoms"):
        return [part for child in geometry.geoms for part in polygon_parts(child)]
    return []


def fingerprint(record):
    nodes = [(node["type"], shape(node["geometry"])) for node in record["output"]["graph"]["nodes"]
             if node["type"] != "front_door"]
    types = sorted({name for name, _ in nodes})
    signature = tuple(sorted(Counter(name for name, _ in nodes).items()))
    meaningful = [geometry for _, geometry in nodes if not geometry.is_empty]
    if meaningful:
        min_x = min(geometry.bounds[0] for geometry in meaningful)
        min_y = min(geometry.bounds[1] for geometry in meaningful)
        max_x = max(geometry.bounds[2] for geometry in meaningful)
        max_y = max(geometry.bounds[3] for geometry in meaningful)
    else:
        min_x = min_y = max_x = max_y = 0
    width, height = max_x - min_x, max_y - min_y
    extent = max(width, height, 1)
    center = np.array([(min_x + max_x) / 2, (min_y + max_y) / 2])
    masks = np.zeros((len(types), MASK_SIZE, MASK_SIZE), dtype=np.uint8)
    features = [min(width, height) / extent]

    def pixel_ring(ring):
        coordinates = (np.array(ring.coords)[:, :2] - center) / extent
        return np.rint(coordinates * (MASK_SIZE - 4) + (MASK_SIZE - 1) / 2).astype(np.int32)

    for channel, room_type in enumerate(types):
        areas, short_sides, long_sides, radial_distances = [], [], [], []
        for name, geometry in nodes:
            if name != room_type:
                continue
            if geometry.is_empty:
                areas.append(0)
                short_sides.append(0)
                long_sides.append(0)
                radial_distances.append(0)
                continue
            x1, y1, x2, y2 = geometry.bounds
            areas.append(geometry.area / extent**2)
            short_sides.append(min(x2 - x1, y2 - y1) / extent)
            long_sides.append(max(x2 - x1, y2 - y1) / extent)
            radial_distances.append(float(np.linalg.norm(np.array([(x1 + x2) / 2, (y1 + y2) / 2]) - center) / extent))
            for part in polygon_parts(geometry):
                room_mask = np.zeros((MASK_SIZE, MASK_SIZE), dtype=np.uint8)
                cv2.fillPoly(room_mask, [pixel_ring(part.exterior)], 1)
                for hole in part.interiors:
                    cv2.fillPoly(room_mask, [pixel_ring(hole)], 0)
                masks[channel] |= room_mask
        for values in (areas, short_sides, long_sides, radial_distances):
            features.extend(sorted(values))
    return Fingerprint(record["plan_id"], record["split"], signature, np.asarray(features, dtype=np.float32), masks)


def oriented_masks(mask):
    channels = mask.shape[0]
    variants = [np.rot90(mask, k, axes=(1, 2)) for k in range(4)]
    variants += [np.flip(variant, axis=2) for variant in variants]
    return np.stack([np.packbits(variant.reshape(channels, -1), axis=1) for variant in variants])


def duplicate_families(records):
    families = Families(record.plan_id for record in records)
    buckets = defaultdict(list)
    for record in records:
        buckets[record.signature].append(record)
    stats = Counter()

    for members in buckets.values():
        if len(members) < 2 or not members[0].signature:
            continue
        oriented = [oriented_masks(member.masks) for member in members]
        pixel_counts = [POPCOUNT[variants[0]].sum(axis=1) for variants in oriented]
        exact = {}
        for member, variants in zip(members, oriented):
            if not member.masks.any():
                continue
            digest = min(hashlib.sha256(variant.tobytes()).digest() for variant in variants)
            if digest in exact:
                stats["exact_mask_matches"] += int(families.merge(member.plan_id, exact[digest]))
            else:
                exact[digest] = member.plan_id

        features = np.stack([member.features for member in members])
        candidates = cKDTree(features).query_pairs(FEATURE_TOLERANCE, p=np.inf, output_type="ndarray")
        stats["candidate_pairs"] += len(candidates)
        for i, j in candidates:
            a, b = members[i], members[j]
            if families.root(a.plan_id) == families.root(b.plan_id):
                continue
            intersection = POPCOUNT[np.bitwise_and(oriented[i][0], oriented[j])].sum(axis=2)
            union = pixel_counts[i] + pixel_counts[j] - intersection
            category_iou = np.divide(intersection, union, out=np.ones_like(intersection, dtype=float), where=union != 0)
            total_union = union.sum(axis=1)
            total_iou = np.divide(intersection.sum(axis=1), total_union,
                                  out=np.zeros(len(total_union), dtype=float), where=total_union != 0)
            if np.any((total_iou >= MASK_IOU_THRESHOLD) & (category_iou.min(axis=1) >= CATEGORY_IOU_THRESHOLD)):
                stats["near_mask_matches"] += int(families.merge(a.plan_id, b.plan_id))
    return families, stats


def assign_splits(records, families):
    grouped = defaultdict(list)
    for record in records:
        grouped[families.root(record.plan_id)].append(record)
    assignments = {}
    duplicate_groups = []
    for family_id, members in sorted(grouped.items()):
        originals = {record.source_split for record in members if record.source_split in SPLIT_PRIORITY}
        family_split = max(originals, key=SPLIT_PRIORITY.__getitem__) if originals else None
        group_members = []
        for record in sorted(members, key=lambda item: item.plan_id):
            split = "augmented" if record.source_split == "augmented" else family_split
            detail = {"plan_id": record.plan_id, "source_split": record.source_split,
                      "split": split, "family_id": family_id, "family_split": family_split}
            assignments[record.plan_id] = detail
            group_members.append(detail)
        if len(members) > 1:
            duplicate_groups.append({"family_id": family_id, "cross_split": len(originals) > 1,
                                     "family_split": family_split, "members": group_members})
    return assignments, duplicate_groups


def compact_payloads(record):
    source_input, source_output = record["input"], record["output"]
    graph = source_output["graph"]
    layers = source_output["layers"]
    rooms = [node for node in graph["nodes"] if node["type"] != "front_door"]
    entrances = [node for node in graph["nodes"] if node["type"] == "front_door"]
    represented = {node["type"] for node in graph["nodes"]}
    structural = {"wall", "door", "window", "inner", "land", "neighbor"}
    additional = {}
    for name, geometry in layers.items():
        if name in structural:
            continue
        source_geometry = shape(geometry)
        if source_geometry.is_empty:
            continue
        if name not in represented:
            additional[name] = geometry
            continue
        # Preserve substantial geometry-only portions of a semantic layer when
        # graph nodes do not cover it, without reproducing the room polygons.
        try:
            node_union = unary_union([shape(node["geometry"]) for node in graph["nodes"] if node["type"] == name])
            residual = source_geometry.difference(node_union)
            if residual.area > max(10000, source_geometry.area * 0.01):
                additional[name] = integer_coordinates(mapping(residual))
        except GEOSException:
            additional[name] = geometry
    requirements = {"schema_version": SCHEMA, "units": source_input["units"], "storeys": source_input["storeys"],
                    "building_envelope": source_input["building_envelope"], "rooms": source_input["rooms"],
                    "entrances": source_input["entrances"], "connections": source_input["connections"]}
    geometry = {"schema_version": SCHEMA, "units": source_output["units"], "coordinate_system": source_output["coordinate_system"],
                "rooms": rooms, "entrances": entrances, "walls": layers.get("wall", EMPTY_GEOMETRY),
                "doors": layers.get("door", EMPTY_GEOMETRY), "windows": layers.get("window", EMPTY_GEOMETRY),
                "interior_boundary": layers.get("inner", EMPTY_GEOMETRY),
                "additional_spaces": additional, "connections": graph["edges"]}
    return requirements, geometry


def compact_json(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def compact_envelope(data):
    """Simplify noisy land traces with a bounded source-area difference."""
    original_text_length = len(compact_json(data))
    if original_text_length <= 1500:
        return data, None
    original = shape(data)
    if original.is_empty or not original.is_valid or original.area <= 0:
        return data, None
    parts = polygon_parts(original)
    significant = [part for part in parts if part.area >= 10000]
    if significant and sum(part.area for part in parts if part.area < 10000) <= 0.001 * original.area:
        base = unary_union(significant)
    else:
        base = original
    best = data
    best_length = original_text_length
    audit = None
    for tolerance in (10, 20, 40, 60):
        try:
            candidate = set_precision(base.simplify(tolerance, preserve_topology=True), 1, mode="valid_output")
            if candidate.is_empty or not candidate.is_valid or len(polygon_parts(candidate)) < len(polygon_parts(base)):
                continue
            delta = original.symmetric_difference(candidate).area / original.area
            if delta > 0.005:
                continue
        except GEOSException:
            continue
        converted = integer_coordinates(mapping(candidate))
        length = len(compact_json(converted))
        if length < best_length:
            best, best_length = converted, length
            audit = {"source_characters": original_text_length, "prepared_characters": length,
                     "symmetric_area_difference_fraction": round(delta, 6), "tolerance_mm": tolerance}
    return best, audit


def token_count(tokenizer, prompt, completion):
    prompt_text = tokenizer.apply_chat_template(prompt, tokenize=False, add_generation_prompt=True)
    full_text = tokenizer.apply_chat_template(prompt + completion, tokenize=False, add_generation_prompt=False)
    prompt_ids = tokenizer.encode(prompt_text, add_special_tokens=False, truncation=False, verbose=False)
    all_ids = tokenizer.encode(full_text, add_special_tokens=False, truncation=False, verbose=False)
    return {"prompt": len(prompt_ids), "completion": len(all_ids) - len(prompt_ids), "total": len(all_ids)}


def length_stats(values):
    if not values:
        return None
    return {"min": min(values), "p50": int(np.percentile(values, 50)), "p90": int(np.percentile(values, 90)),
            "p95": int(np.percentile(values, 95)), "p99": int(np.percentile(values, 99)), "max": max(values),
            "over_2048": sum(length > 2048 for length in values), "over_4096": sum(length > 4096 for length in values),
            "over_8192": sum(length > 8192 for length in values), "over_16384": sum(length > 16384 for length in values)}


def read_fingerprints(input_path, limit):
    expected = load_split_map(ROOT / "split.json")
    fingerprints = []
    seen = set()
    with input_path.open(encoding="utf-8") as file:
        for line in file:
            record = json.loads(line)
            plan_id = record["plan_id"]
            if plan_id in seen or expected.get(plan_id) != record["split"]:
                raise ValueError(f"Invalid or duplicate plan ID {plan_id}")
            seen.add(plan_id)
            fingerprints.append(fingerprint(record))
            if len(fingerprints) % 2000 == 0:
                print(f"Fingerprinted {len(fingerprints)} plans", flush=True)
            if limit is not None and len(fingerprints) >= limit:
                break
    return fingerprints


def prepare(input_path, output_dir, tokenizer, tokenizer_model, limit):
    fingerprints = read_fingerprints(input_path, limit)
    families, duplicate_stats = duplicate_families(fingerprints)
    assignments, duplicate_groups = assign_splits(fingerprints, families)
    print(f"Detected {len(duplicate_groups)} duplicate families; {sum(group['cross_split'] for group in duplicate_groups)} cross original splits", flush=True)
    output_dir.mkdir(parents=True, exist_ok=True)
    split_counts = Counter()
    source_counts = Counter()
    token_lengths = defaultdict(list)
    prompt_lengths = defaultdict(list)
    completion_lengths = defaultdict(list)
    character_lengths = defaultdict(list)
    envelope_audits = []

    with TemporaryDirectory(dir=output_dir) as directory:
        path = Path(directory)
        files = {name: (path / filename).open("w", encoding="utf-8", newline="\n") for name, filename in FILE_NAMES.items()}
        try:
            with input_path.open(encoding="utf-8") as source:
                for line in source:
                    record = json.loads(line)
                    if record["plan_id"] not in assignments:
                        continue
                    assignment = assignments[record["plan_id"]]
                    split = assignment["split"]
                    requirements, geometry = compact_payloads(record)
                    requirements["building_envelope"], envelope_audit = compact_envelope(requirements["building_envelope"])
                    prompt = [{"role": "system", "content": SYSTEM_MESSAGE}, {"role": "user", "content": compact_json(requirements)}]
                    completion = [{"role": "assistant", "content": compact_json(geometry)}]
                    lengths = token_count(tokenizer, prompt, completion) if tokenizer is not None else None
                    example = {**assignment, "prompt": prompt, "completion": completion, "token_count": lengths}
                    if envelope_audit is not None:
                        example["envelope_simplification"] = envelope_audit
                        envelope_audits.append(envelope_audit)
                    files[split].write(compact_json(example) + "\n")
                    split_counts[split] += 1
                    source_counts[record["split"]] += 1
                    character_lengths[split].append(len(prompt[1]["content"]) + len(completion[0]["content"]))
                    if lengths:
                        prompt_lengths[split].append(lengths["prompt"])
                        completion_lengths[split].append(lengths["completion"])
                        token_lengths[split].append(lengths["total"])
                    if split_counts.total() % 500 == 0:
                        print(f"Prepared {split_counts.total()} SFT records", flush=True)
        finally:
            for file in files.values():
                file.close()

        assert split_counts.total() == len(assignments)
        with (path / "split_assignments.jsonl").open("w", encoding="utf-8") as file:
            for assignment in sorted(assignments.values(), key=lambda item: item["plan_id"]):
                file.write(compact_json(assignment) + "\n")
        with (path / "duplicate_groups.jsonl").open("w", encoding="utf-8") as file:
            for group in duplicate_groups:
                file.write(compact_json(group) + "\n")

        manifest = {"schema_version": SCHEMA, "total_records": split_counts.total(), "source_split_counts": dict(source_counts),
                    "effective_split_counts": dict(split_counts), "tokenizer": tokenizer_model if tokenizer is not None else None,
                    "tokenizer_revision": tokenizer.init_kwargs.get("_commit_hash") if tokenizer is not None else None,
                    "tokenizer_vocab_size": len(tokenizer) if tokenizer is not None else None,
                    "chat_template_sha256": hashlib.sha256(str(tokenizer.chat_template).encode()).hexdigest() if tokenizer else None,
                    "envelope_simplification": {"records": len(envelope_audits), "max_area_difference_fraction":
                    max((audit["symmetric_area_difference_fraction"] for audit in envelope_audits), default=0)},
                    "tokenization_truncated": False, "duplicate_audit": {**duplicate_stats, "mask_resolution": MASK_SIZE,
                    "feature_tolerance": FEATURE_TOLERANCE, "mask_iou_threshold": MASK_IOU_THRESHOLD,
                    "per_category_iou_threshold": CATEGORY_IOU_THRESHOLD, "duplicate_families": len(duplicate_groups),
                    "cross_split_families": sum(group["cross_split"] for group in duplicate_groups),
                    "moved_original_records": sum(r["source_split"] != r["split"] for r in assignments.values()),
                    "unmatched_augmentations": sum(r["source_split"] == "augmented" and r["family_split"] is None for r in assignments.values())},
                    "length_statistics": {split: {"characters": length_stats(character_lengths[split]),
                    "prompt_tokens": length_stats(prompt_lengths[split]), "completion_tokens": length_stats(completion_lengths[split]),
                    "total_tokens": length_stats(token_lengths[split])} for split in FILE_NAMES}}
        (path / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        for filename in (*FILE_NAMES.values(), "split_assignments.jsonl", "duplicate_groups.jsonl", "manifest.json"):
            (path / filename).replace(output_dir / filename)
    print(f"Prepared {split_counts.total()} records: {dict(split_counts)}")
    print(f"Manifest: {output_dir / 'manifest.json'}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=RESEARCH_DATA_ROOT / "training" / "polygon" / "all.jsonl")
    parser.add_argument("--output-dir", type=Path, default=RESEARCH_DATA_ROOT / "training" / "sft")
    parser.add_argument("--tokenizer", default=MODEL_ID, help="Hugging Face tokenizer ID or local tokenizer directory")
    parser.add_argument("--skip-token-count", action="store_true", help="Export without loading a tokenizer")
    parser.add_argument("--limit", type=int, help="Number of source records for a quick smoke test")
    args = parser.parse_args()
    if args.limit is not None and args.limit <= 0:
        parser.error("--limit must be positive")
    tokenizer = None
    if not args.skip_token_count:
        from transformers import AutoTokenizer
        tokenizer = AutoTokenizer.from_pretrained(args.tokenizer, cache_dir=PROJECT_ROOT / "research" / ".cache" / "huggingface",
                                                  trust_remote_code=False, token=False)
    prepare(args.input, args.output_dir, tokenizer, args.tokenizer, args.limit)


if __name__ == "__main__":
    main()
