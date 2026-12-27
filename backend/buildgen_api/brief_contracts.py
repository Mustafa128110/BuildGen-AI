from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, ValidationError, field_validator, model_validator
from pydantic_core import PydanticCustomError

from .plan_geometry import ContractModel, ElementId
from .revision_contracts import BriefFields, LegacyBrief


PositiveInteger = Annotated[int, Field(strict=True, gt=0, le=9_007_199_254_740_991)]
RoomType = Literal["living", "kitchen", "bedroom", "bath", "terrace"]


def issue(path, message):
    return {"type": PydanticCustomError("brief_field", message), "loc": path, "input": None}


class RoomRequirement(ContractModel):
    id: ElementId
    type: RoomType
    minWidthMm: PositiveInteger | None = None
    maxWidthMm: PositiveInteger | None = None
    minDepthMm: PositiveInteger | None = None
    maxDepthMm: PositiveInteger | None = None
    minAreaMm2: PositiveInteger | None = None
    maxAreaMm2: PositiveInteger | None = None

    @field_validator("minWidthMm", "maxWidthMm", "minDepthMm", "maxDepthMm", "minAreaMm2", "maxAreaMm2", mode="before")
    @classmethod
    def omit_unbounded(cls, value):
        if value is None:
            raise ValueError("Omit unbounded endpoints.")
        return value

    @model_validator(mode="after")
    def ordered_bounds(self):
        issues = []
        for measure in ("WidthMm", "DepthMm", "AreaMm2"):
            low, high = getattr(self, f"min{measure}"), getattr(self, f"max{measure}")
            if low is not None and high is not None and low > high:
                issues.append(issue((f"min{measure}",), "Minimum must be less than or equal to maximum."))
        if issues:
            raise ValidationError.from_exception_data(type(self).__name__, issues)
        return self


class Relationship(ContractModel):
    roomA: ElementId
    roomB: ElementId
    kind: Literal["direct_door", "shared_wall"]
    strength: Literal["mandatory", "preferred"]

    @model_validator(mode="after")
    def order_endpoints(self):
        self.roomA, self.roomB = sorted((self.roomA, self.roomB))
        return self


class StructuredBrief(BriefFields):
    schemaVersion: Literal[1]
    rooms: Annotated[list[RoomRequirement], Field(min_length=1, max_length=100)]
    relationships: Annotated[list[Relationship], Field(max_length=4950)]

    @field_validator("schemaVersion", mode="before")
    @classmethod
    def strict_version(cls, value):
        if type(value) is not int:
            raise ValueError("Use integer schema version 1.")
        return value

    @model_validator(mode="after")
    def validate_references(self):
        issues, room_ids, pairs = [], set(), set()
        for index, room in enumerate(self.rooms):
            if room.id in room_ids:
                issues.append(issue(("rooms", index, "id"), "Room IDs must be unique."))
            room_ids.add(room.id)
        for index, rule in enumerate(self.relationships):
            pair = (rule.roomA, rule.roomB)
            if rule.roomA == rule.roomB:
                issues.append(issue(("relationships", index, "roomB"), "Choose two different rooms."))
            elif not room_ids.issuperset(pair):
                issues.append(issue(("relationships", index), "Choose two rooms in this brief."))
            elif pair in pairs:
                issues.append(issue(("relationships", index), "Edit the existing rule for this pair."))
            pairs.add(pair)
        if issues:
            raise ValidationError.from_exception_data(type(self).__name__, issues)
        return self


class ConfirmStructuredBrief(StructuredBrief):
    confirmationId: UUID


class GenerationBriefError(Exception):
    def __init__(self, code, message):
        self.data = {"code": code, "error": message}


def require_generation_brief(payload) -> StructuredBrief:
    if not isinstance(payload, dict):
        raise GenerationBriefError("malformed_brief", "This confirmed brief could not be read. Select another version.")
    if "schemaVersion" not in payload:
        try:
            LegacyBrief.model_validate(payload)
        except ValidationError as error:
            raise GenerationBriefError("malformed_brief", "This confirmed brief could not be read. Select another version.") from error
        raise GenerationBriefError("legacy_brief", "Legacy brief. Open it in Requirements and confirm a structured copy.")
    if type(payload["schemaVersion"]) is int and payload["schemaVersion"] != 1:
        raise GenerationBriefError("unsupported_brief", "This brief version is unsupported. Open Requirements to confirm a supported version.")
    try:
        return StructuredBrief.model_validate(payload)
    except ValidationError as error:
        raise GenerationBriefError("malformed_brief", "This confirmed brief could not be read. Open Requirements and select or confirm another version.") from error


def required_room_types(brief):
    if brief.get("schemaVersion") == 1:
        try:
            return [room.type for room in StructuredBrief.model_validate(brief).rooms]
        except ValidationError:
            return []
    legacy_types = brief.get("requiredRoomTypes")
    return [kind for kind in legacy_types if isinstance(kind, str)] if isinstance(legacy_types, list) else []
