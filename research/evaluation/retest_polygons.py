"""Generate bounded room placement hints and construct validated plan_local polygons."""

import argparse
import json
import math
import shutil
from itertools import combinations
from pathlib import Path

from shapely import make_valid
from shapely.errors import GEOSException
from shapely.geometry import Point, box, mapping, shape
from shapely.ops import unary_union

from evaluate_layouts import assess_layout


SYSTEM_MESSAGE = (
    "Propose one center point for each requested room, followed by one for each entrance, in input order. "
    "Use the requested plan-local coordinate units and keep centers inside the building envelope. "
    "Return only a compact JSON array of integer [x,y] pairs. Do not include names or polygon vertices."
)


def placement_pattern(count):
    integer = r"-?(0|[1-9][0-9]{0,5})"
    pair = rf"\[ ?{integer} ?, ?{integer} ?\]"
    return r"\[ ?" + r" ?, ?".join([pair] * count) + r" ?\]"


def parse_centers(text, count):
    centers = json.loads(text)
    if not isinstance(centers, list) or len(centers) != count or not all(
        isinstance(pair, list) and len(pair) == 2 and all(type(value) is int and abs(value) <= 999999 for value in pair)
        for pair in centers
    ):
        raise ValueError(f"Expected {count} points with two bounded integer coordinates each")
    return centers


def polygon_parts(geometry):
    if geometry.is_empty:
        return []
    if geometry.geom_type == "Polygon":
        return [geometry]
    if geometry.geom_type in ("MultiPolygon", "GeometryCollection"):
        return [polygon for part in geometry.geoms for polygon in polygon_parts(part)]
    return []


def split_region(region, axis, fraction):
    min_x, min_y, max_x, max_y = region.bounds
    low, high = (min_x, max_x) if axis == 0 else (min_y, max_y)
    target = fraction * region.area
    for _ in range(36):
        cut = (low + high) / 2
        lower = box(min_x, min_y, cut, max_y) if axis == 0 else box(min_x, min_y, max_x, cut)
        if region.intersection(lower).area < target:
            low = cut
        else:
            high = cut
    cut = (low + high) / 2
    if axis == 0:
        lower, upper = box(min_x, min_y, cut, max_y), box(cut, min_y, max_x, max_y)
    else:
        lower, upper = box(min_x, min_y, max_x, cut), box(min_x, cut, max_x, max_y)
    return tuple(unary_union(polygon_parts(region.intersection(half))) for half in (lower, upper))


def partition_rooms(region, indices, centers, weights):
    if region.is_empty or region.area <= 0:
        raise ValueError("A requested space has no positive polygon area")
    if len(indices) == 1:
        return {indices[0]: region}
    min_x, min_y, max_x, max_y = region.bounds
    axis = int(max_y - min_y > max_x - min_x)
    ordered = sorted(indices, key=lambda index: centers[index][axis])
    total = sum(weights[index] for index in ordered)
    split = min(range(1, len(ordered)), key=lambda point: abs(sum(weights[index] for index in ordered[:point]) / total - 0.5))
    left, right = split_region(region, axis, sum(weights[index] for index in ordered[:split]) / total)
    return partition_rooms(left, ordered[:split], centers, weights) | partition_rooms(right, ordered[split:], centers, weights)


def construct_layout(request, centers):
    spaces = request["rooms"] + request["entrances"]
    if not request["rooms"] or len(spaces) != len(centers):
        raise ValueError("Expected a placement hint for every requested room and entrance")
    source_envelope = shape(request["building_envelope"])
    envelope = unary_union(polygon_parts(make_valid(source_envelope)))
    if envelope.is_empty or not envelope.is_valid or not math.isfinite(envelope.area) or envelope.area <= 0:
        raise ValueError("Expected a valid building envelope with positive area")

    area_key = "area_mm2" if request["units"] == "mm" else "area_source_units_squared"
    weights = [space["measurements"][area_key] for space in spaces]
    if any(not math.isfinite(weight) or weight <= 0 for weight in weights):
        raise ValueError("Each requested room and entrance needs a positive area")
    regions = partition_rooms(envelope, list(range(len(spaces))), centers, weights)
    return assemble_layout(request, source_envelope, envelope, regions, centers)


def fits_available_space(geometry, envelope, occupied):
    tolerance = envelope.area * 1e-9
    return (geometry.is_valid and geometry.area > 0 and geometry.difference(envelope).area <= tolerance
            and all(geometry.intersection(other).area <= tolerance for other in occupied))


def assemble_layout(request, source_envelope, envelope, regions, centers):
    spaces = request["rooms"] + request["entrances"]
    placed = [{"id": space["id"], "type": space["type"], "geometry": mapping(regions[index])}
              for index, space in enumerate(spaces)]
    room_count = len(request["rooms"])
    empty_layer = {"type": "MultiPolygon", "coordinates": []}
    layout = {
        "schema_version": request["schema_version"], "units": request["units"], "coordinate_system": "plan_local",
        "rooms": placed[:room_count], "entrances": placed[room_count:],
        "walls": empty_layer, "doors": empty_layer, "windows": empty_layer, "interior_boundary": mapping(envelope),
        "additional_spaces": {}, "connections": [],
    }
    tolerance = envelope.area * 1e-9
    overlaps = sum(a.intersection(b).area > tolerance for a, b in combinations(regions.values(), 2))
    outside = sum(region.difference(source_envelope if source_envelope.is_valid else envelope).area > tolerance
                  for region in regions.values())
    return layout, {
        "overlapping_space_pairs": overlaps, "spaces_outside_envelope": outside,
        "hints_in_assigned_space": sum(regions[index].covers(Point(center)) for index, center in enumerate(centers)),
        "placement_hints": len(centers), "disconnected_rooms": sum(regions[i].geom_type == "MultiPolygon" for i in range(room_count)),
        "normalized_input_envelope": not source_envelope.is_valid,
    }


def generate_centers(rows, adapter_dir, *, make_messages=None, pattern=placement_pattern, batch_size=None):
    import torch
    from lmformatenforcer import RegexParser
    from lmformatenforcer.integrations.transformers import (
        build_token_enforcer_tokenizer_data,
        build_transformers_prefix_allowed_tokens_fn,
    )
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer

    if torch.cuda.device_count() != 1:
        raise RuntimeError("The placement generator needs one NVIDIA CUDA GPU")
    metrics = json.loads((adapter_dir / "metrics.json").read_text(encoding="utf-8"))
    base = AutoModelForCausalLM.from_pretrained(
        metrics["base_model"], revision=metrics["base_model_revision"], token=False, use_safetensors=True,
        dtype=torch.float16, attn_implementation="sdpa", device_map={"": 0},
    )
    model = PeftModel.from_pretrained(base, adapter_dir).merge_and_unload(safe_merge=True).eval()
    tokenizer = AutoTokenizer.from_pretrained(adapter_dir, padding_side="left")
    token_data = build_token_enforcer_tokenizer_data(tokenizer)
    prompts, counts = [], []
    for row in rows:
        request = json.loads(row["prompt"][-1]["content"])
        count = len(request["rooms"]) + len(request["entrances"])
        counts.append(count)
        messages = (make_messages(request) if make_messages else
                    [{"role": "system", "content": f"{SYSTEM_MESSAGE} Return exactly {count} pairs."}, row["prompt"][-1]])
        prompts.append(tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True))
    prefixes = {count: build_transformers_prefix_allowed_tokens_fn(token_data, RegexParser(pattern(count)))
                for count in set(counts)}

    print(f"Generating bounded proposals for {len(rows)} test plans on {torch.cuda.get_device_name(0)}", flush=True)
    outputs = []
    batch_size = batch_size or len(rows)
    for start in range(0, len(rows), batch_size):
        batch_counts = counts[start:start + batch_size]

        def allowed_tokens(batch_id, tokens):
            return prefixes[batch_counts[batch_id]](batch_id, tokens)

        encoded = tokenizer(prompts[start:start + batch_size], padding=True, add_special_tokens=False,
                            return_tensors="pt").to(model.device)
        with torch.inference_mode():
            sequences = model.generate(
                **encoded, prefix_allowed_tokens_fn=allowed_tokens, max_new_tokens=max(batch_counts) * 20 + 8,
                eos_token_id=tokenizer.eos_token_id, pad_token_id=tokenizer.pad_token_id, do_sample=False,
                temperature=None, top_p=None, top_k=None, use_cache=True,
            )[:, encoded["input_ids"].shape[1]:]
        outputs.extend(tokenizer.batch_decode(sequences, skip_special_tokens=True))
    return outputs, metrics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--adapter-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    manifest = json.loads((args.data_dir / "manifest.json").read_text(encoding="utf-8"))
    rows = [json.loads(line) for line in (args.data_dir / "test.jsonl").read_text(encoding="utf-8").splitlines()]
    if not rows or len(rows) != manifest["test_count"] or any(row["split"] != "test" for row in rows):
        raise ValueError("Expected the original expanded run's test split")
    args.output_dir.mkdir(parents=True, exist_ok=False)
    proposals, metrics = generate_centers(rows, args.adapter_dir)
    reports = []
    for row, proposal in zip(rows, proposals, strict=True):
        plan_id = row["plan_id"]
        (args.output_dir / f"{plan_id}.proposal.txt").write_text(proposal, encoding="utf-8")
        request = json.loads(row["prompt"][-1]["content"])
        try:
            centers = parse_centers(proposal, len(request["rooms"]) + len(request["entrances"]))
            layout, spatial = construct_layout(request, centers)
            raw = json.dumps(layout, allow_nan=False, indent=2) + "\n"
            report = {**assess_layout(raw, row), **spatial, "valid_proposal": True}
            report["passes_spatial_checks"] = (report["passes_layout_checks"] and not spatial["overlapping_space_pairs"]
                                              and not spatial["spaces_outside_envelope"])
            (args.output_dir / f"{plan_id}.layout.json").write_text(raw, encoding="utf-8")
        except (ValueError, TypeError, GEOSException) as error:
            report = {"plan_id": plan_id, "error": str(error), "passes_spatial_checks": False}
        reports.append(report)
        print(json.dumps(report), flush=True)

    summary = {"test_examples": len(rows), "checkpoint_training_steps": metrics["global_step"],
               "generation": "constrained integer placement hints and area-weighted envelope partition"}
    for key in ("valid_proposal", "valid_json", "coordinate_system_matches", "all_room_polygons_valid", "passes_spatial_checks"):
        summary[key] = sum(bool(report.get(key)) for report in reports)
    summary["hints_in_assigned_space"] = sum(report.get("hints_in_assigned_space", 0) for report in reports)
    summary["placement_hints"] = sum(report.get("placement_hints", 0) for report in reports)
    (args.output_dir / "summary.json").write_text(json.dumps({"summary": summary, "plans": reports}, indent=2) + "\n", encoding="utf-8")
    archive = shutil.make_archive(str(args.output_dir), "zip", args.output_dir)
    print(f"Polygon retest summary {json.dumps(summary)}", flush=True)
    print(f"Result ZIP saved at {archive}", flush=True)


if __name__ == "__main__":
    main()
