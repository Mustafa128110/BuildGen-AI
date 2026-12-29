import json
from typing import Literal

from pydantic import TypeAdapter, ValidationError, field_validator
from shapely.geometry import Polygon, mapping
from shapely.ops import unary_union

from .brief_contracts import StructuredBrief
from .generation_geometry import UnusableOutput, rectangle, unique_fields
from .plan_geometry import ContractModel, Footprint, PlanGeometry, PolygonZone


SCHEMA = "buildgen-layout-1.0"
ROOM_TYPES = {"living": "living", "bedroom": "bedroom", "kitchen": "kitchen", "bath": "bathroom", "terrace": "balcony"}
EDGE_TYPES = {"shared_wall": "adjacency", "direct_door": "via_door"}
FOOTPRINT_ADAPTER = TypeAdapter(Footprint)


def target(default, lower, upper):
    if lower is not None and upper is not None:
        return (lower + upper) // 2
    if lower is not None:
        return max(lower, default)
    if upper is not None:
        return min(upper, default)
    return default


def measurements(width, depth, area):
    return {"bounding_width_mm": width, "bounding_depth_mm": depth, "area_mm2": area}


def model_request(brief: StructuredBrief):
    plot_width, plot_depth = brief.plotWidthMm, brief.plotDepthMm
    room_scale = len(brief.rooms) ** 0.5
    rooms = []
    for room in brief.rooms:
        width = target(max(1, round(plot_width / room_scale)), room.minWidthMm, room.maxWidthMm)
        depth = target(max(1, round(plot_depth / room_scale)), room.minDepthMm, room.maxDepthMm)
        area = target(width * depth, room.minAreaMm2, room.maxAreaMm2)
        rooms.append({"id": room.id, "type": ROOM_TYPES[room.type], "measurements": measurements(width, depth, area)})

    links = [{"from": rule.roomA, "to": rule.roomB, "type": EDGE_TYPES[rule.kind]} for rule in brief.relationships]
    entrances = []
    if brief.entranceRoomId:
        ids = {room.id for room in brief.rooms}
        entrance_id = "front-door"
        for index in range(1, len(ids) + 1):
            if entrance_id not in ids:
                break
            entrance_id = f"front-door-{index}"
        width, depth = min(900, plot_width), min(150, plot_depth)
        entrances.append({"id": entrance_id, "type": "front_door", "measurements": measurements(width, depth, width * depth)})
        links.append({"from": entrance_id, "to": brief.entranceRoomId, "type": "direct"})

    ring = rectangle(0, 0, plot_width, plot_depth)
    return {
        "schema_version": SCHEMA, "units": "mm", "storeys": 1,
        "building_envelope": {"type": "Polygon", "coordinates": [ring + ring[:1]]},
        "rooms": rooms, "entrances": entrances, "connections": links,
    }


class EmptyLayer(ContractModel):
    type: Literal["MultiPolygon"]
    coordinates: tuple[()]


class ResPlanLayout(ContractModel):
    schema_version: Literal["buildgen-layout-1.0"]
    units: Literal["mm"]
    coordinate_system: Literal["plan_local"]
    rooms: list[PolygonZone]
    entrances: list[PolygonZone]
    walls: EmptyLayer
    doors: EmptyLayer
    windows: EmptyLayer
    interior_boundary: Footprint
    additional_spaces: dict[str, Footprint]
    connections: tuple[()]

    @field_validator("interior_boundary", mode="before")
    @classmethod
    def polygonal_boundary(cls, value):
        if not isinstance(value, dict) or value.get("type") != "GeometryCollection":
            return value
        members = value.get("geometries")
        if not isinstance(members, list) or not 1 <= len(members) <= 256:
            raise ValueError("Expected polygonal surfaces in the interior boundary.")
        surfaces = []
        for member in members:
            if not isinstance(member, dict):
                raise ValueError("Invalid interior boundary member.")
            if member.get("type") in ("LineString", "MultiLineString", "Point", "MultiPoint"):
                continue
            footprint = FOOTPRINT_ADAPTER.validate_python(member).footprint()
            if not footprint.is_valid or footprint.area <= 0:
                raise ValueError("Invalid interior boundary surface.")
            surfaces.append(footprint)
        if not surfaces:
            raise ValueError("The interior boundary has no polygonal area.")
        return mapping(unary_union(surfaces))


def verify_zones(zones, specifications):
    expected = {item["id"]: item["type"] for item in specifications}
    if len(zones) != len(expected) or {zone.id: zone.type for zone in zones} != expected:
        raise UnusableOutput("ResPlan layout changed requested space IDs or types")


def adapt_resplan(raw: str, brief: StructuredBrief):
    try:
        result = ResPlanLayout.model_validate(json.loads(raw, object_pairs_hook=unique_fields))
        request = model_request(brief)
        verify_zones(result.rooms, request["rooms"])
        verify_zones(result.entrances, request["entrances"])
        plot = rectangle(0, 0, brief.plotWidthMm, brief.plotDepthMm)
        if result.additional_spaces:
            raise UnusableOutput("ResPlan layout supplied unsupported layers")
        boundary = result.interior_boundary.footprint()
        plot_shape = Polygon(plot)
        if not boundary.is_valid or boundary.area <= 0 or not plot_shape.covers(boundary):
            raise UnusableOutput("ResPlan interior boundary is invalid or outside the requested plot")
        room_types = {room.id: room.type for room in brief.rooms}
        rooms = [zone.model_copy(update={"type": room_types[zone.id]}) for zone in result.rooms]
        plan = PlanGeometry(schemaVersion=1, units="mm", plot=plot, rooms=rooms,
                            walls=[], openings=[], entrances=result.entrances,
                            interiorBoundary=None if plot_shape.equals(boundary) else result.interior_boundary)
        return plan, {zone.id: zone.id for zone in rooms}
    except (ValidationError, ValueError, RecursionError) as error:
        if isinstance(error, UnusableOutput):
            raise
        raise UnusableOutput("Invalid ResPlan polygon layout") from error
