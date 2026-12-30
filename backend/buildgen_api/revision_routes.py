from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from . import revision_store as store
from .auth import SESSION_COOKIE, AuthService
from .json_request import JsonRequestError, json_body
from .floor_plan_validation import revision_warnings
from .plan_geometry import PlanGeometry
from .brief_contracts import ConfirmStructuredBrief, GenerationBriefError
from .design_chat import DesignChatUnavailable, DesignTurn, design_chat
from .generation import GenerateCandidate, GenerationError, generate_candidate, reopen_candidate
from .revision_contracts import LegacyBrief, NamedResource, SaveRevision
from .validation_contracts import CandidateSubject, DraftSubject, DraftValidation, RevisionSubject, ValidationReport
from .validation_snapshots import validate_snapshot


def private_response(data, status: int = 200):
    return JSONResponse(jsonable_encoder(data), status_code=status, headers={
        "Cache-Control": "private, no-store", "Vary": "Cookie",
    })


def revision_response(revision, geometry=None):
    geometry = geometry or PlanGeometry.model_validate(revision["geometry"])
    brief = revision.pop("brief")
    return {**revision, "warnings": revision_warnings(geometry, brief)}


class RevisionHTTPError(Exception):
    def __init__(self, status: int, code: str, message: str, **details):
        self.status = status
        self.data = {"code": code, "error": message, **details}


def validation_issues(error, *, stored_geometry=False):
    checks = {"ring": "GEO.RING", "rectilinear": "GEO.RECTILINEAR", "opening_host": "GEO.OPENING_HOST"}
    issues = []
    for item in error.errors(include_input=False, include_context=False, include_url=False)[:20]:
        path = item["loc"]
        geometry_issue = stored_geometry or path[:1] == ("geometry",)
        if stored_geometry:
            path = ("geometry", *path)
        issue = {"path": ".".join(map(str, path)), "message": item["msg"].removeprefix("Value error, ")}
        if geometry_issue:
            issue.update(checkId=checks.get(item["type"], "GEO.SCHEMA"), outcome="fail")
        issues.append(issue)
    return issues


def revision_router(origin: str, accounts: AuthService | None, chat=design_chat) -> APIRouter:
    router = APIRouter(prefix="/api/v1")

    async def owner(request: Request) -> UUID:
        if accounts is None:
            raise RevisionHTTPError(503, "storage_unavailable", "Project storage is unavailable. Try again.")
        user = await accounts.session(request.cookies.get(SESSION_COOKIE))
        if user is None:
            raise RevisionHTTPError(401, "sign_in_required", "Sign in again to access your projects.")
        return UUID(user["id"])

    def confirmation_model(value):
        model = ConfirmStructuredBrief if isinstance(value, dict) and (
            {"schemaVersion", "confirmationId", "rooms", "relationships"} & value.keys()
        ) else LegacyBrief
        return model.model_validate(value)

    async def parse(request: Request, validate, max_bytes: int = 16_384):
        try:
            value = await json_body(request, origin, max_bytes)
            return validate(value)
        except JsonRequestError as error:
            raise RevisionHTTPError(error.status, "invalid_request", str(error)) from error
        except ValidationError as error:
            raise RevisionHTTPError(422, "invalid_input", "Check the request fields.",
                                    issues=validation_issues(error)) from error

    @router.post("/design-chat")
    async def reply_to_design_chat(request: Request, _account_id: Annotated[UUID, Depends(owner)]):
        turn = await parse(request, DesignTurn.model_validate, max_bytes=262_144)
        try:
            reply = await chat(turn)
        except DesignChatUnavailable as error:
            raise RevisionHTTPError(503, "design_chat_unavailable",
                                    "The design assistant is unavailable right now. Try sending your message again.") from error
        return private_response(reply.model_dump(mode="json", exclude_none=True))

    @router.get("/projects")
    async def list_projects(account_id: Annotated[UUID, Depends(owner)]):
        return private_response(await store.list_projects(account_id))

    @router.post("/projects")
    async def create_project(request: Request, account_id: Annotated[UUID, Depends(owner)]):
        data = await parse(request, NamedResource.model_validate)
        return private_response(await store.create_project(account_id, data.name), 201)

    @router.get("/projects/{project_id}")
    async def get_project(project_id: UUID, account_id: Annotated[UUID, Depends(owner)]):
        return private_response(await store.get_project(account_id, project_id))

    @router.post("/projects/{project_id}/plans")
    async def create_plan(project_id: UUID, request: Request, account_id: Annotated[UUID, Depends(owner)]):
        data = await parse(request, NamedResource.model_validate)
        return private_response(await store.create_plan(account_id, project_id, data.name), 201)

    @router.post("/projects/{project_id}/brief-versions")
    async def confirm_brief(project_id: UUID, request: Request, account_id: Annotated[UUID, Depends(owner)]):
        data = await parse(request, confirmation_model, max_bytes=2_097_152)
        payload = data.model_dump(mode="json", exclude_none=True, exclude={"confirmationId"})
        try:
            version, created = await store.confirm_brief(
                account_id, project_id, payload, getattr(data, "confirmationId", None),
            )
        except store.ConfirmationConflict as error:
            raise RevisionHTTPError(
                409, "confirmation_conflict", "This confirmation was already used for different requirements. Review your draft again.",
            ) from error
        return private_response(version, 201 if created else 200)

    @router.get("/projects/{project_id}/brief-versions/{version_id}")
    async def get_brief(project_id: UUID, version_id: UUID, account_id: Annotated[UUID, Depends(owner)]):
        return private_response(await store.get_brief(account_id, project_id, version_id))


    @router.get("/plans/{plan_id}")
    async def get_plan(plan_id: UUID, account_id: Annotated[UUID, Depends(owner)]):
        plan = await store.get_plan(account_id, plan_id)
        if plan["head"] is not None:
            plan["head"] = revision_response(plan["head"])
        return private_response(plan)

    @router.post("/plans/{plan_id}/candidates")
    async def request_candidate(plan_id: UUID, request: Request, account_id: Annotated[UUID, Depends(owner)]):
        data = await parse(request, GenerateCandidate.model_validate)
        candidate, created = await generate_candidate(account_id, plan_id, data)
        return private_response(candidate, 201 if created else 200)

    @router.get("/plans/{plan_id}/candidates/{candidate_id}")
    async def get_candidate(plan_id: UUID, candidate_id: UUID, account_id: Annotated[UUID, Depends(owner)]):
        return private_response(await reopen_candidate(account_id, plan_id, candidate_id))

    async def snapshot_response(account_id, plan_id, subject, draft=None):
        try:
            result = await validate_snapshot(account_id, plan_id, subject, draft)
        except ValidationError as error:
            raise RevisionHTTPError(422, "invalid_geometry", "The stored geometry could not be validated.",
                                    issues=validation_issues(error, stored_geometry=True)) from error
        return private_response(result.model_dump(mode="json", exclude_none=False))

    @router.get("/plans/{plan_id}/candidates/{candidate_id}/validation", response_model=ValidationReport)
    async def candidate_validation(plan_id: UUID, candidate_id: UUID, account_id: Annotated[UUID, Depends(owner)]):
        return await snapshot_response(account_id, plan_id, CandidateSubject(candidateId=candidate_id))

    @router.get("/plans/{plan_id}/revisions/{revision_id}/validation", response_model=ValidationReport)
    async def revision_validation(plan_id: UUID, revision_id: UUID, account_id: Annotated[UUID, Depends(owner)]):
        return await snapshot_response(account_id, plan_id, RevisionSubject(revisionId=revision_id))

    @router.post("/plans/{plan_id}/validation", response_model=ValidationReport, openapi_extra={
        "requestBody": {"required": True, "content": {"application/json": {"schema": DraftValidation.model_json_schema(
            ref_template="#/paths/~1api~1v1~1plans~1{plan_id}~1validation/post/requestBody/content/application~1json/schema/$defs/{model}"
            .replace("{plan_id}", "{{plan_id}}"),
        )}}},
    })
    async def draft_validation(plan_id: UUID, request: Request, account_id: Annotated[UUID, Depends(owner)]):
        data = await parse(request, DraftValidation.model_validate, max_bytes=524_288)
        subject = DraftSubject(draftToken=data.draftToken, baseRevisionId=data.baseRevisionId, candidateId=data.candidateId)
        return await snapshot_response(account_id, plan_id, subject, data)

    @router.get("/plans/{plan_id}/revisions/{revision_id}")
    async def get_revision(plan_id: UUID, revision_id: UUID, account_id: Annotated[UUID, Depends(owner)]):
        return private_response(revision_response(await store.get_revision(account_id, plan_id, revision_id)))

    @router.post("/plans/{plan_id}/revisions")
    async def save_revision(plan_id: UUID, request: Request, account_id: Annotated[UUID, Depends(owner)]):
        data = await parse(request, SaveRevision.model_validate, max_bytes=524_288)
        revision = await store.save_revision(account_id, plan_id, data)
        return private_response(revision_response(revision, data.geometry), 201)

    return router


async def generation_error(_request: Request, error: GenerationError):
    return private_response(error.data, error.status)


async def generation_brief_error(_request: Request, error: GenerationBriefError):
    return private_response(error.data, 422)


async def revision_http_error(_request: Request, error: RevisionHTTPError):
    return private_response(error.data, error.status)


async def missing_resource(_request: Request, _error: store.MissingResource):
    return private_response({"code": "not_found", "error": "That project, brief version, plan, or revision could not be found."}, 404)


async def unknown_brief(_request: Request, _error: store.UnknownBrief):
    return private_response({
        "code": "unknown_brief",
        "error": "Select a confirmed brief from this project.",
    }, 422)


async def stale_revision(_request: Request, error: store.StaleRevision):
    return private_response({
        "code": "stale_revision",
        "error": "A newer revision was saved. Your edits are still here.",
        "currentRevisionId": error.current_revision_id,
    }, 409)
