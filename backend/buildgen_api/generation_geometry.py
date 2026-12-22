import json
from typing import Annotated

from pydantic import Field, ValidationError

from .brief_contracts import StructuredBrief
from .plan_geometry import ContractModel, Coordinate, ElementId, Length, PlanGeometry, draft_warnings


class Rectangle(ContractModel):
    roomRef: ElementId
    x: Coordinate
    y: Coordinate
    width: Length
    depth: Length


class RectangleOutput(ContractModel):
    schemaVersion: Annotated[int, Field(strict=True, ge=1, le=1)]
    rooms: Annotated[list[Rectangle], Field(min_length=1, max_length=100)]


class UnusableOutput(ValueError):
    pass


def rectangle(x, y, width, depth):
    return [(x, y), (x + width, y), (x + width, y + depth), (x, y + depth)]


def unique_fields(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise UnusableOutput("Duplicate JSON field")
    return result


def adapt_rectangles(raw: str, brief: StructuredBrief):
    try:
        output = RectangleOutput.model_validate(json.loads(raw, object_pairs_hook=unique_fields))
        requirements = {room.id: room.type for room in brief.rooms}
        mapping = {}
        rooms = []
        for zone in output.rooms:
            ref = zone.roomRef
            if ref not in requirements or ref in mapping:
                raise UnusableOutput("Unknown or repeated room reference")
            # Brief IDs can occupy the whole canonical element-ID field.
            mapping[ref] = ref
            rooms.append({"id": ref, "type": requirements[ref],
                          "polygon": rectangle(zone.x, zone.y, zone.width, zone.depth)})
        geometry = PlanGeometry(
            schemaVersion=1, units="mm", plot=rectangle(0, 0, brief.plotWidthMm, brief.plotDepthMm),
            rooms=rooms, walls=[], openings=[],
        )
        return geometry, mapping
    except (ValidationError, json.JSONDecodeError, RecursionError) as error:
        raise UnusableOutput("Invalid rectangular layout") from error


def source_checks(geometry: PlanGeometry, brief: StructuredBrief, mapping: dict):
    warnings = draft_warnings(geometry, [room.type for room in brief.rooms])
    missing = [room.id for room in brief.rooms if room.id not in mapping]
    warnings.extend({"code": "missing_room_instance", "elementIds": [], "message": f"Add room instance {ref}."}
                    for ref in missing)
    return {
        "schemaVersion": 1,
        "structural": "pass",
        "warnings": [{**warning, "status": "fail"} for warning in warnings],
        "checks": {key: "unknown" for key in ("dimensions", "area", "adjacency", "connectivity")},
        "relationshipIntent": [
            {**rule.model_dump(), "elementIds": [mapping[ref] for ref in (rule.roomA, rule.roomB) if ref in mapping]}
            for rule in brief.relationships
        ],
    }
