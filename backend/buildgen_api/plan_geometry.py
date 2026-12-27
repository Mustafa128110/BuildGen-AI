from collections import Counter
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator
from pydantic_core import PydanticCustomError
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
    if len(set(ring)) != len(ring):
        raise PydanticCustomError("ring", "Use distinct ring vertices and leave the closing vertex implicit.")
    if any(not rectilinear(a, b) for a, b in edges):
        raise PydanticCustomError("rectilinear", "Use horizontal or vertical ring edges with distinct endpoints.")
    double_area = sum(a[0] * b[1] - b[0] * a[1] for a, b in edges)
    if double_area <= 0 or not Polygon(ring).is_valid:
        raise PydanticCustomError("ring", "Use a counterclockwise boundary with positive area and no self-intersections.")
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
            raise PydanticCustomError("rectilinear", "A wall must be a horizontal or vertical segment with distinct endpoints.")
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
        duplicates = sorted(key for key, count in Counter(ids).items() if count > 1)
        if duplicates:
            raise PydanticCustomError("duplicate_elements", "Use unique element IDs. Repeated: {ids}.",
                                      {"ids": ", ".join(duplicates)})
        walls = {wall.id: wall for wall in self.walls}
        for opening in self.openings:
            wall = walls.get(opening.wallId)
            if wall is None:
                raise PydanticCustomError("opening_host", f"Opening {opening.id} needs an existing host wall ({opening.wallId}).")
            if opening.offsetMm + opening.widthMm > wall.length_mm or opening.sillMm + opening.heightMm > wall.heightMm:
                raise PydanticCustomError("opening_host", f"Opening {opening.id} extends beyond its host wall ({wall.id}).")
        return self
