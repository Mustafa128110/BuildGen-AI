from typing import Annotated
from uuid import UUID

from pydantic import Field, StringConstraints, field_validator

from .plan_geometry import ContractModel, ElementId, PlanGeometry


class NamedResource(ContractModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]

    @field_validator("name")
    @classmethod
    def name_has_no_controls(cls, value: str) -> str:
        if not value.isprintable():
            raise ValueError("Use a name without control characters.")
        return value


class BriefFields(NamedResource):
    plotWidthMm: Annotated[int, Field(strict=True, gt=0, le=1_000_000)]
    plotDepthMm: Annotated[int, Field(strict=True, gt=0, le=1_000_000)]
    text: Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)] = ""


    @field_validator("text")
    @classmethod
    def text_has_no_null(cls, value: str) -> str:
        if "\x00" in value:
            raise ValueError("Remove the null character from the brief.")
        return value


class LegacyBrief(BriefFields):
    requiredRoomTypes: Annotated[list[ElementId], Field(max_length=100)] = Field(default_factory=list)


class SaveRevision(ContractModel):
    baseRevisionId: UUID | None
    briefVersionId: UUID
    geometry: PlanGeometry
    candidateId: UUID | None = None
