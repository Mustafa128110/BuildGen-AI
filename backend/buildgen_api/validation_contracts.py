
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field

from .plan_geometry import ContractModel, PlanGeometry


Outcome = Literal["pass", "fail", "unknown"]
Applicability = Literal["applicable", "inapplicable", "unspecified"]
BriefStatus = Literal["structured", "legacy", "unsupported", "malformed"]


class Finding(ContractModel):
    checkId: str
    subjectKey: str
    outcome: Outcome
    applicability: Applicability = "applicable"
    reasonCode: str
    message: str
    elementIds: list[str] = Field(default_factory=list)
    briefRoomIds: list[str] = Field(default_factory=list)
    roomType: str | None = None
    strength: Literal["mandatory", "preferred"] | None = None
    measuredValue: int | float | dict[str, int] | None = None
    unit: Literal["mm", "mm²", "rooms"] | None = None
    threshold: dict[str, int] | None = None
    evidenceIds: list[str] = Field(default_factory=list)


class DraftValidation(ContractModel):
    geometry: PlanGeometry
    briefVersionId: UUID
    draftToken: UUID
    baseRevisionId: UUID | None = None
    candidateId: UUID | None = None


class CandidateSubject(ContractModel):
    kind: Literal["candidate"] = "candidate"
    candidateId: UUID


class RevisionSubject(ContractModel):
    kind: Literal["revision"] = "revision"
    revisionId: UUID
    candidateId: UUID | None = None


class DraftSubject(ContractModel):
    kind: Literal["draft"] = "draft"
    draftToken: UUID
    baseRevisionId: UUID | None = None
    candidateId: UUID | None = None


class ValidationReport(ContractModel):
    reportSchemaVersion: Literal[1] = 1
    validatorVersion: Literal["1.0.0"] = "1.0.0"
    projectId: UUID
    planId: UUID
    briefVersionId: UUID
    briefSchemaVersion: int | None
    briefStatus: BriefStatus
    subject: Annotated[CandidateSubject | RevisionSubject | DraftSubject, Field(discriminator="kind")]
    geometryFingerprint: str
    findings: list[Finding]
    totals: dict[Outcome, int]
