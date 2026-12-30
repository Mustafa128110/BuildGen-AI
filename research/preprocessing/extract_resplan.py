"""Extract ResPlan geometry and measured design inputs into JSON Lines.

Run with the ResPlan virtual environment. Only load a trusted pickle file.
Original coordinates are preserved. Estimated metric measurements use the
listed gross area and the land polygon area as a provisional scale reference.
These records are an intermediate dataset for BuildGen's geometry converter.
"""

import argparse
import json
import math
import pickle
from collections import Counter
from pathlib import Path
from tempfile import NamedTemporaryFile

from shapely.geometry import mapping
from shapely.geometry.base import BaseGeometry


PROJECT_ROOT = Path(__file__).resolve().parents[2]
ROOT = PROJECT_ROOT / "dataset" / "ResPlan"
RESEARCH_DATA_ROOT = PROJECT_ROOT / "research" / "data" / "resplan"


def finite_number(value):
    if value is None:
        return None
    value = float(value)
    return value if math.isfinite(value) else None


def metric_scale(plan):
    """Estimate millimetres per source unit using a gross-area reference."""
    gross_area = finite_number(plan.get("area"))
    land = plan.get("land")
    if gross_area is None or gross_area <= 0 or land is None:
        return None
    if not math.isfinite(land.area) or land.area <= 0:
        return None
    return 1000 * math.sqrt(gross_area / land.area)


def measurements(geometry, scale):
    """Measure axis-aligned bounds and true polygon area in source units."""
    if geometry.is_empty:
        return None
    min_x, min_y, max_x, max_y = geometry.bounds
    width, depth, area = max_x - min_x, max_y - min_y, geometry.area
    result = {
        "width": width,
        "depth": depth,
        "area": area,
    }
    if scale is not None:
        result["estimated_width_mm"] = round(width * scale)
        result["estimated_depth_mm"] = round(depth * scale)
        result["estimated_area_mm2"] = round(area * scale**2)
    return result


def extract_plan(plan, split):
    scale = metric_scale(plan)
    graph = plan["graph"]
    room_requirements = []
    entrance_requirements = []
    nodes = []

    for node_id, attributes in sorted(graph.nodes(data=True)):
        geometry = attributes["geometry"]
        entry = {
            "id": node_id,
            "type": attributes["type"],
            "measurements": measurements(geometry, scale),
        }
        if entry["type"] == "front_door":
            entrance_requirements.append(entry)
        else:
            room_requirements.append(entry)
        nodes.append({**entry, "geometry": mapping(geometry)})

    connections = []
    for first, second, attributes in graph.edges(data=True):
        a, b = sorted((first, second))
        connections.append({"from": a, "to": b, "type": attributes["type"]})
    connections.sort(key=lambda edge: (edge["from"], edge["to"], edge["type"]))

    layers = {
        key: mapping(geometry)
        for key, geometry in sorted(plan.items())
        if isinstance(geometry, BaseGeometry)
    }
    # ResPlan stores neighboring/party-wall geometries as a tuple of layers.
    layers["neighbor"] = [mapping(geometry) for geometry in plan.get("neighbor", ())]

    return {
        "plan_id": int(plan["id"]),
        "split": split,
        "source": {
            "dataset": "ResPlan",
            "coordinate_units": "source_units",
            "listed_gross_area_m2": finite_number(plan.get("area")),
            "net_area_raw": finite_number(plan.get("net_area")),
            "wall_depth_source_units": finite_number(plan.get("wall_depth")),
            "area_change_sqft": finite_number(plan.get("area_change_sqft")),
            "metric_scale": {
                "status": "estimated" if scale is not None else "unavailable",
                "estimated_mm_per_source_unit": scale,
                "method": "sqrt(listed_gross_area_m2 / land_polygon_area) * 1000",
                "land_polygon_area_source_units_squared": finite_number(plan["land"].area),
            },
        },
        "input": {
            "units": "source_units",
            "interior_bounds_measurements": measurements(plan["inner"], scale),
            "land_bounds_measurements": measurements(plan["land"], scale),
            "room_counts": dict(sorted(Counter(room["type"] for room in room_requirements).items())),
            "rooms": room_requirements,
            "entrances": entrance_requirements,
            "connections": connections,
        },
        "output": {
            "units": "source_units",
            "layers": layers,
            "graph": {"nodes": nodes, "edges": connections},
        },
    }


def load_split_map(path):
    with path.open(encoding="utf-8") as file:
        splits = json.load(file)
    membership = {}
    for split, ids in splits.items():
        for plan_id in ids:
            if plan_id in membership:
                raise ValueError(f"Plan {plan_id} appears in multiple splits")
            membership[plan_id] = split
    return membership


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT / "ResPlan.pkl")
    parser.add_argument("--splits", type=Path, default=ROOT / "split.json")
    parser.add_argument("--split", choices=("train", "val", "test", "augmented", "all"), default="train")
    parser.add_argument("--limit", type=int, help="Maximum number of selected plans to extract")
    parser.add_argument("--output", type=Path, help="Output JSONL file (defaults to research/data/resplan/extracted/<split>.jsonl)")
    args = parser.parse_args()
    if args.limit is not None and args.limit <= 0:
        parser.error("--limit must be positive")

    membership = load_split_map(args.splits)
    with args.data.open("rb") as file:
        plans = pickle.load(file)

    output = args.output or RESEARCH_DATA_ROOT / "extracted" / f"{args.split}.jsonl"
    output.parent.mkdir(parents=True, exist_ok=True)
    counts = Counter()
    temporary_path = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n", suffix=".tmp", dir=output.parent, delete=False) as file:
            temporary_path = Path(file.name)
            for plan in plans:
                split = membership[plan["id"]]
                if args.split != "all" and split != args.split:
                    continue
                record = extract_plan(plan, split)
                file.write(json.dumps(record, allow_nan=False, separators=(",", ":")) + "\n")
                counts[split] += 1
                if args.limit is not None and counts.total() >= args.limit:
                    break
        temporary_path.replace(output)
    finally:
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()

    print(f"Extracted {counts.total()} plans to {output}")
    print(f"Split counts: {dict(counts)}")


if __name__ == "__main__":
    main()
