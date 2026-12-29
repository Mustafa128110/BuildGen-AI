from collections import Counter
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, WrapValidator, field_validator, model_validator
from pydantic_core import PydanticCustomError
from shapely.geometry import MultiPolygon, Polygon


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

    def footprint(self):
        return Polygon(self.polygon)


MetricCoordinate = Annotated[float, Field(strict=True, ge=-1_000_000, le=1_000_000, allow_inf_nan=False)]
MetricPoint = tuple[MetricCoordinate, MetricCoordinate]
GeoJSONRing = Annotated[list[MetricPoint], Field(min_length=4, max_length=8193)]
PolygonCoordinates = Annotated[list[GeoJSONRing], Field(min_length=1, max_length=256)]


def closed_polygon(coordinates: PolygonCoordinates):
    if any(ring[0] != ring[-1] for ring in coordinates):
        raise ValueError("Close each GeoJSON ring by repeating its first point.")
    return Polygon(coordinates[0], coordinates[1:])


class GeoJSONPolygon(ContractModel):
    type: Literal["Polygon"]
    coordinates: PolygonCoordinates

    def footprint(self):
        return closed_polygon(self.coordinates)


class GeoJSONMultiPolygon(ContractModel):
    type: Literal["MultiPolygon"]
    coordinates: Annotated[list[PolygonCoordinates], Field(min_length=1, max_length=256)]

    def footprint(self):
        return MultiPolygon([closed_polygon(part) for part in self.coordinates])


Footprint = Annotated[GeoJSONPolygon | GeoJSONMultiPolygon, Field(discriminator="type")]


class PolygonZone(ContractModel):
    id: ElementId
    type: ElementId
    geometry: Footprint

    def footprint(self):
        return self.geometry.footprint()

    @model_validator(mode="after")
    def validate_footprint(self):
        geometry = self.footprint()
        if not geometry.is_valid or geometry.area <= 0:
            raise ValueError("Use a valid polygon or multipolygon with positive area.")
        return self


def validate_room(value, handler):
    if isinstance(value, dict):
        model = PolygonZone if "geometry" in value else Room
        return model.model_validate(value)
    return handler(value)


PlanRoom = Annotated[Room | PolygonZone, WrapValidator(validate_room)]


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
    rooms: Annotated[list[PlanRoom], Field(max_length=100)]
    walls: Annotated[list[Wall], Field(max_length=400)]
    openings: Annotated[list[Opening], Field(max_length=400)]
    entrances: Annotated[list[PolygonZone], Field(max_length=100)] = Field(default_factory=list, exclude_if=lambda zones: not zones)
    interiorBoundary: Footprint | None = Field(default=None, exclude_if=lambda boundary: boundary is None)

    _validate_plot = field_validator("plot")(validate_ring)

    @model_validator(mode="after")
    def validate_references(self):
        if self.interiorBoundary is not None:
            boundary = self.interiorBoundary.footprint()
            if not boundary.is_valid or boundary.area <= 0:
                raise ValueError("Use a valid interior boundary with positive area.")
        if any(entrance.type != "front_door" for entrance in self.entrances):
            raise ValueError("Use front_door for entrance placements.")
        ids = [element.id for element in (*self.rooms, *self.walls, *self.openings, *self.entrances)]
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
