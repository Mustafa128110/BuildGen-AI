"""Generate floor plans on a held-out split and check their JSON and room geometry."""

import argparse
import json
import math
from collections import Counter
from pathlib import Path

from shapely.errors import GEOSException
from shapely.geometry import shape


def reject_constant(value):
    raise ValueError(f"Invalid JSON constant {value}")


def unique_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("JSON object repeats a key")
    return obj


def valid_room_geometry(geometry):
    if not isinstance(geometry, dict) or not isinstance(geometry.get("coordinates"), list):
        return False
    geometry_type = geometry.get("type")
    if geometry_type not in ("Polygon", "MultiPolygon"):
        return False
    coordinates = geometry["coordinates"]
    polygons = [coordinates] if geometry_type == "Polygon" else coordinates
    if not polygons:
        return False
    for polygon in polygons:
        if not isinstance(polygon, list) or not polygon:
            return False
        for ring in polygon:
            if not isinstance(ring, list) or len(ring) < 4 or ring[0] != ring[-1]:
                return False
            if not all(
                isinstance(point, list) and len(point) == 2 and all(
                    type(value) is int or (type(value) is float and math.isfinite(value)) for value in point
                ) for point in ring
            ):
                return False
    try:
        polygon = shape(geometry)
        return polygon.is_valid and math.isfinite(polygon.area) and polygon.area > 0
    except (GEOSException, OverflowError, TypeError, ValueError):
        return False


def room_signature(items):
    return Counter(
        (str(item.get("id")), str(item.get("type"))) for item in items if isinstance(item, dict)
    )


def assess_layout(raw, row):
    report = {"plan_id": row["plan_id"], "valid_json": False, "passes_layout_checks": False}
    try:
        plan = json.loads(raw, parse_constant=reject_constant, object_pairs_hook=unique_object)
    except ValueError as error:
        return {**report, "parse_error": str(error)}

    report["valid_json"] = True
    if not isinstance(plan, dict):
        return {**report, "error": "Expected a JSON object"}
    request = json.loads(row["prompt"][-1]["content"])
    expected = json.loads(row["completion"][0]["content"])
    rooms = plan.get("rooms")
    coordinate_system = plan.get("coordinate_system")
    valid_rooms = sum(
        valid_room_geometry(room.get("geometry")) for room in rooms if isinstance(room, dict)
    ) if isinstance(rooms, list) else 0
    report.update(
        missing_fields=sorted(set(expected) - set(plan)),
        schema_and_units_match=(plan.get("schema_version"), plan.get("units")) == (request["schema_version"], request["units"]),
        coordinate_system=coordinate_system if isinstance(coordinate_system, str) else None,
        coordinate_system_matches=coordinate_system == "plan_local",
        generated_rooms=len(rooms) if isinstance(rooms, list) else 0,
        requested_rooms=len(request["rooms"]),
        valid_room_polygons=valid_rooms,
    )
    for field in ("rooms", "entrances"):
        generated = plan.get(field)
        report[f"{field}_match"] = (
            isinstance(generated, list)
            and len(generated) == len(request[field])
            and room_signature(generated) == room_signature(request[field])
        )
    report["all_room_polygons_valid"] = bool(report["generated_rooms"]) and valid_rooms == report["generated_rooms"]
    report["passes_layout_checks"] = not report["missing_fields"] and all(report[key] for key in (
        "schema_and_units_match", "coordinate_system_matches", "rooms_match", "entrances_match", "all_room_polygons_valid",
    ))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--adapter-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--max-new-tokens", type=int, default=4096)
    args = parser.parse_args()
    if min(args.batch_size, args.max_new_tokens) < 1 or args.output_dir.exists():
        parser.error("Use positive batch and token limits and a new output directory")

    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer

    if torch.cuda.device_count() != 1:
        parser.error("Evaluation needs one NVIDIA CUDA GPU")
    manifest = json.loads((args.data_dir / "manifest.json").read_text(encoding="utf-8"))
    metrics = json.loads((args.adapter_dir / "metrics.json").read_text(encoding="utf-8"))
    with (args.data_dir / "test.jsonl").open(encoding="utf-8") as source:
        rows = [json.loads(line) for line in source]
    if not rows or len(rows) != manifest["test_count"] or any(row["split"] != "test" for row in rows):
        raise ValueError("Expected the untouched test split from the run bundle")

    model = AutoModelForCausalLM.from_pretrained(
        metrics["base_model"], revision=metrics["base_model_revision"], token=False,
        use_safetensors=True, dtype=torch.float16, attn_implementation="sdpa", device_map={"": 0},
    )
    model = PeftModel.from_pretrained(model, args.adapter_dir).merge_and_unload(safe_merge=True).eval()
    tokenizer = AutoTokenizer.from_pretrained(args.adapter_dir, padding_side="left")
    args.output_dir.mkdir(parents=True)
    reports = []
    eos_ids = model.generation_config.eos_token_id
    if isinstance(eos_ids, int):
        eos_ids = [eos_ids]
    eos_ids = set(eos_ids or [])
    for offset in range(0, len(rows), args.batch_size):
        batch = rows[offset:offset + args.batch_size]
        prompts = [tokenizer.apply_chat_template(row["prompt"], tokenize=False, add_generation_prompt=True) for row in batch]
        inputs = tokenizer(prompts, padding=True, add_special_tokens=False, return_tensors="pt").to(model.device)
        print(f"Generating test plans {[row['plan_id'] for row in batch]}", flush=True)
        with torch.inference_mode():
            outputs = model.generate(
                **inputs, max_new_tokens=args.max_new_tokens, do_sample=False, use_cache=True,
                temperature=None, top_p=None, top_k=None, pad_token_id=tokenizer.pad_token_id,
            )[:, inputs["input_ids"].shape[1]:].tolist()
        for row, ids in zip(batch, outputs):
            eos_index = next((index for index, token_id in enumerate(ids) if token_id in eos_ids), len(ids))
            raw = tokenizer.decode(ids[:eos_index], skip_special_tokens=True)
            report = {**assess_layout(raw, row), "generated_tokens": eos_index, "stopped_at_eos": eos_index < len(ids)}
            (args.output_dir / f"{row['plan_id']}.txt").write_text(raw, encoding="utf-8")
            reports.append(report)
            print(json.dumps(report, allow_nan=False), flush=True)

    summary = {"test_examples": len(reports), "greedy_decoding": True, "max_new_tokens": args.max_new_tokens}
    for key in ("valid_json", "coordinate_system_matches", "all_room_polygons_valid", "passes_layout_checks"):
        summary[key] = sum(bool(report.get(key)) for report in reports)
    report_text = json.dumps({"summary": summary, "plans": reports}, indent=2, allow_nan=False) + "\n"
    (args.output_dir / "summary.json").write_text(report_text, encoding="utf-8")
    print(f"Evaluation summary {json.dumps(summary)}", flush=True)


if __name__ == "__main__":
    main()
