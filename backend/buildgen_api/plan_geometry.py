from collections import Counter
from itertools import combinations
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator
from shapely.geometry import Polygon


class ContractModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


Coordinate = Annotated[int, Field(strict=True, ge=-1_000_000, le=1_000_000)]
Offset = Annotated[int, Field(strict=True, ge=0, le=2_000_000)]
Length = Annotated[int, Field(strict=True, gt=0, le=2_000_000)]
Point = tuple[Coordinate, Coordinate]
Ring = Annotated[list[Point], Field(min_length=4, max_length=128)]
ElementId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")]


def rectilinear(start: Point, end: Point) -> bool:
    return (start[0] == end[0]) != (start[1] == end[1])


def validate_ring(ring: Ring) -> Ring:
    edges = list(zip(ring, ring[1:] + ring[:1]))
    if len(set(ring)) != len(ring) or any(not rectilinear(a, b) for a, b in edges):
        raise ValueError("Use distinct vertices joined by horizontal or vertical edges. Leave the closing vertex implicit.")
    double_area = sum(a[0] * b[1] - b[0] * a[1] for a, b in edges)
    if double_area <= 0 or not Polygon(ring).is_valid:
        raise ValueError("Use a counterclockwise boundary with positive area and no self-intersections.")
    return ring


class Room(ContractModel):
    id: ElementId
    type: ElementId
    polygon: Ring

    _validate_polygon = field_validator("polygon")(validate_ring)


class Wall(ContractModel):
    id: ElementId
    start: Point
    end: Point
    thicknessMm: Length
    heightMm: Length

    @field_validator("end")
    @classmethod
    def validate_end(cls, end: Point, info) -> Point:
        if "start" in info.data and not rectilinear(info.data["start"], end):
            raise ValueError("A wall must be a horizontal or vertical segment with distinct endpoints.")
        return end

    @property
    def length_mm(self) -> int:
        return abs(self.end[0] - self.start[0]) + abs(self.end[1] - self.start[1])


class Opening(ContractModel):
    id: ElementId
    kind: Literal["door", "window"]
    wallId: ElementId
    offsetMm: Offset
    widthMm: Length
    heightMm: Length
    sillMm: Offset


class PlanGeometry(ContractModel):
    schemaVersion: Annotated[int, Field(strict=True, ge=1, le=1)]
    units: Literal["mm"]
    plot: Ring
    rooms: Annotated[list[Room], Field(max_length=100)]
    walls: Annotated[list[Wall], Field(max_length=400)]
    openings: Annotated[list[Opening], Field(max_length=400)]

    _validate_plot = field_validator("plot")(validate_ring)

    @model_validator(mode="after")
    def validate_references(self):
        ids = [element.id for element in (*self.rooms, *self.walls, *self.openings)]
        if len(ids) != len(set(ids)):
            raise ValueError("Each room, wall, and opening must have a unique element ID.")
        walls = {wall.id: wall for wall in self.walls}
        for opening in self.openings:
            wall = walls.get(opening.wallId)
            if wall is None:
                raise ValueError(f"Opening {opening.id} needs an existing host wall.")
            if opening.offsetMm + opening.widthMm > wall.length_mm or opening.sillMm + opening.heightMm > wall.heightMm:
                raise ValueError(f"Opening {opening.id} extends beyond its host wall.")
        return self


def draft_warnings(geometry: PlanGeometry, required_room_types: list[str]) -> list[dict]:
    plot = Polygon(geometry.plot)
    rooms = [(room.id, Polygon(room.polygon)) for room in geometry.rooms]
    outside = [
        {"code": "room_outside_plot", "elementIds": [room_id], "message": f"{room_id} extends beyond the plot."}
        for room_id, polygon in rooms if not plot.covers(polygon)
    ]
    overlaps = [
        {"code": "room_overlap", "elementIds": [left_id, right_id], "message": f"{left_id} overlaps {right_id}."}
        for (left_id, left), (right_id, right) in combinations(rooms, 2)
        if left.relate_pattern(right, "2********")
    ]
    actual_types = Counter(room.type for room in geometry.rooms)
    missing = [
        {"code": "missing_required_room", "elementIds": [], "message": f"Add {count} required room(s) of type {room_type}."}
        for room_type, count in (Counter(required_room_types) - actual_types).items()
    ]
    return outside + overlaps + missing
