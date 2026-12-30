"""Generate a polygon-based training representation of every extracted plan.

The polygon representation supports ResPlan's arbitrary room outlines, holes,
multipart geometries, and typed connectivity. Metric dimensions are estimates
derived from the extraction's scale. Geometry normalization is recorded without
dropping a source plan; original coordinates remain in the extracted dataset.
"""

import json
import math
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from shapely import make_valid, set_precision
from shapely.affinity import affine_transform
from shapely.errors import GEOSException
from shapely.geometry import mapping, shape

from extract_resplan import ROOT, load_split_map


SCHEMA_VERSION = "resplan-polygon-1.0"


def integer_coordinates(value):
    """Keep fractional fallback coordinates and serialize whole numbers compactly."""
    if isinstance(value, dict):
        return {key: integer_coordinates(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [integer_coordinates(item) for item in value]
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def measure(geometry, units):
    if geometry.is_empty:
        width = depth = area = 0
    else:
        min_x, min_y, max_x, max_y = geometry.bounds
        width, depth, area = round(max_x - min_x, 3), round(max_y - min_y, 3), round(geometry.area, 3)
    if units == "mm":
        return {"bounding_width_mm": width, "bounding_depth_mm": depth, "area_mm2": area}
    return {"bounding_width_source_units": width, "bounding_depth_source_units": depth,
            "area_source_units_squared": area}


def component_count(geometry):
    if geometry.is_empty:
        return 0
    if hasattr(geometry, "geoms"):
        return sum(component_count(part) for part in geometry.geoms)
    if geometry.geom_type == "Polygon":
        return 1 + len(geometry.interiors)
    return 1


def normalize_geometry(geometry, scale, origin, quality):
    """Use the finest necessary metric precision while preserving source features."""
    transformed = affine_transform(geometry, [scale, 0, 0, scale, -origin[0] * scale, -origin[1] * scale])
    if transformed.is_empty:
        return transformed
    if not transformed.is_valid:
        try:
            repaired = make_valid(transformed)
            if repaired.is_empty:
                quality["geometry_retained_with_validity_warning"] += 1
                return transformed
            transformed = repaired
            quality["source_geometry_repaired"] += 1
        except GEOSException:
            quality["geometry_retained_with_validity_warning"] += 1
            return transformed

    if not transformed.is_valid:
        quality["geometry_retained_with_validity_warning"] += 1
        return transformed

    # A 1 mm grid keeps polygon tokens compact. Tiny source features and
    # geometries whose topology is sensitive to rounding retain finer precision.
    original_parts = component_count(transformed)
    for grid in (1.0, 0.1, 0.01):
        try:
            candidate = set_precision(transformed, grid, mode="valid_output")
        except GEOSException:
            continue
        if (not candidate.is_empty and candidate.is_valid and
                component_count(candidate) >= original_parts and
                abs(candidate.area - transformed.area) <= max(0.001, 0.005 * transformed.area)):
            if grid < 1:
                quality["finer_precision_geometry"] += 1
            return candidate
    quality["full_precision_geometry"] += 1
    return transformed


def polygon_pair(record):
    source = record["source"]
    metric_scale = source["metric_scale"].get("estimated_mm_per_source_unit")
    if metric_scale is not None and math.isfinite(metric_scale) and metric_scale > 0:
        scale, units = metric_scale, "mm"
    else:
        scale, units = 1.0, "source_units"

    graph = record["output"]["graph"]
    layer_shapes = {name: shape(geometry) for name, geometry in record["output"]["layers"].items()
                    if name != "neighbor"}
    neighbor_shapes = [shape(geometry) for geometry in record["output"]["layers"].get("neighbor", [])]
    node_shapes = {node["id"]: shape(node["geometry"]) for node in graph["nodes"]}
    nonempty = [g for g in [*layer_shapes.values(), *node_shapes.values()] if not g.is_empty]
    origin = (min(g.bounds[0] for g in nonempty), min(g.bounds[1] for g in nonempty)) if nonempty else (0.0, 0.0)
    quality = Counter()

    def convert(geometry):
        if units == "mm":
            return normalize_geometry(geometry, scale, origin, quality)
        quality["native_coordinate_geometry"] += 1
        return affine_transform(geometry, [1, 0, 0, 1, -origin[0], -origin[1]])

    layers = {name: convert(geometry) for name, geometry in layer_shapes.items()}
    output_layers = {name: integer_coordinates(mapping(geometry)) for name, geometry in layers.items()}
    output_layers["neighbor"] = [integer_coordinates(mapping(convert(geometry))) for geometry in neighbor_shapes]

    rooms = []
    entrances = []
    output_nodes = []
    for node in graph["nodes"]:
        geometry = convert(node_shapes[node["id"]])
        description = {"id": node["id"], "type": node["type"], "measurements": measure(geometry, units)}
        if node["type"] == "front_door":
            entrances.append(description)
        else:
            rooms.append(description)
        output_nodes.append({"id": node["id"], "type": node["type"], "geometry": integer_coordinates(mapping(geometry))})

    # ResPlan land geometry is a conditioning envelope, not a surveyed site.
    envelope = output_layers.get("land", output_layers.get("inner"))
    input_payload = {"schema_version": SCHEMA_VERSION, "units": units, "storeys": 1,
                     "building_envelope": envelope,
                     "room_counts": dict(sorted(Counter(room["type"] for room in rooms).items())),
                     "rooms": rooms, "entrances": entrances, "connections": graph["edges"]}
    output_payload = {"schema_version": SCHEMA_VERSION, "units": units, "coordinate_system": "plan_local", "layers": output_layers,
                      "graph": {"nodes": output_nodes, "edges": graph["edges"]}}
    return {"plan_id": record["plan_id"], "split": record["split"], "input": input_payload, "output": output_payload,
            "metadata": {"metric_scale": source["metric_scale"], "source_origin": list(origin),
                         "geometry_normalization": dict(quality), "source_room_count": len(rooms),
                         "envelope_is_source_land": "land" in output_layers}}


def json_line(record):
    return json.dumps(record, allow_nan=False, separators=(",", ":")) + "\n"


def generate_polygon_pairs(input_path, output_path, limit=None, selected_split=None):
    """Publish the paired dataset and separately aligned input/output JSONL files."""
    expected = load_split_map(ROOT / "split.json")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    destinations = [output_path, output_path.with_suffix(".inputs.jsonl"), output_path.with_suffix(".outputs.jsonl")]
    if input_path.resolve() in {path.resolve() for path in destinations}:
        raise ValueError("Output files cannot overwrite the extracted input")
    counts = Counter()
    quality = Counter()
    seen = set()
    with TemporaryDirectory(dir=output_path.parent) as directory:
        paths = [Path(directory) / name for name in ("pairs.jsonl", "inputs.jsonl", "outputs.jsonl")]
        with (input_path.open(encoding="utf-8") as source,
              paths[0].open("w", encoding="utf-8", newline="\n") as pairs,
              paths[1].open("w", encoding="utf-8", newline="\n") as inputs,
              paths[2].open("w", encoding="utf-8", newline="\n") as outputs):
            for line in source:
                record = json.loads(line)
                plan_id, split = record["plan_id"], record["split"]
                if selected_split is not None and split != selected_split:
                    continue
                if plan_id in seen or expected.get(plan_id) != split:
                    raise ValueError(f"Invalid or duplicate plan identity: {plan_id}")
                pair = polygon_pair(record)
                shared = {"plan_id": plan_id, "split": split, "metadata": pair["metadata"]}
                pairs.write(json_line(pair))
                inputs.write(json_line({**shared, "input": pair["input"]}))
                outputs.write(json_line({**shared, "output": pair["output"]}))
                seen.add(plan_id)
                counts[split] += 1
                quality.update(pair["metadata"]["geometry_normalization"])
                if len(seen) % 500 == 0:
                    print(f"Generated {len(seen)} polygon pairs", flush=True)
                if limit is not None and len(seen) >= limit:
                    break
        for path, destination in zip(paths, destinations):
            path.replace(destination)
    print(f"Generated {len(seen)} polygon pairs with zero dropped records: {dict(counts)}")
    print(f"Geometry normalization: {dict(quality)}")
    print(f"Pairs: {destinations[0]}")
    print(f"Inputs: {destinations[1]}")
    print(f"Outputs: {destinations[2]}")
