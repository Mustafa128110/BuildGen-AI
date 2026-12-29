import asyncio
import logging
import os
from uuid import UUID

from pydantic import ValidationError

from . import generation_store as store
from .brief_contracts import StructuredBrief, require_generation_brief
from .database import connect
from .generation_catalogue import retrieve
from .generation_geometry import UnusableOutput, adapt_rectangles, source_checks
from .generation_provider import InvalidProviderResponse, ProviderFailed, ProviderUnavailable, configured_provider
from .plan_geometry import ContractModel, PlanGeometry
from .resplan_layout import adapt_resplan
from .revision_store import brief_in_project, owned_plan


logger = logging.getLogger(__name__)

REASONS = {
    "unconfigured": "generation is not configured",
    "unavailable": "generation is unavailable",
    "timed_out": "generation timed out",
    "failed": "generation failed",
    "unusable_output": "generation returned an unusable layout",
}


class GenerateCandidate(ContractModel):
    briefVersionId: UUID
    baseRevisionId: UUID | None
    requestId: UUID


class GenerationError(Exception):
    def __init__(self, status, code, message, **details):
        self.status = status
        self.data = {"code": code, "error": message, **details}


def attempt_budget():
    try:
        requested = float(os.getenv("BUILDGEN_GENERATION_PROVIDER_SECONDS", "4"))
    except ValueError:
        requested = 4
    return max(0.1, min(8, requested))


async def produce_layout(brief: StructuredBrief, provider_factory=configured_provider, catalogue=None):
    reason = "unconfigured"
    try:
        provider = provider_factory()
        if provider is not None:
            timeout = attempt_budget()
            result = await asyncio.wait_for(provider.generate(brief, timeout), timeout)
            adapt = adapt_resplan if result.method == "resplan" else adapt_rectangles
            geometry, mapping = adapt(result.raw, brief)
            provenance = {**result.provenance, "adapterVersion": 1, "outputVersion": 1}
            return geometry, mapping, result.method, provenance
    except TimeoutError:
        reason = "timed_out"
    except (OSError, ProviderUnavailable):
        reason = "unavailable"
    except (UnusableOutput, InvalidProviderResponse):
        reason = "unusable_output"
    except ProviderFailed:
        reason = "failed"
    except Exception as error:
        logger.warning("Floor plan provider failed (%s)", type(error).__name__)
        reason = "failed"

    found = retrieve(brief, catalogue)
    if found is None:
        raise GenerationError(422, "no_usable_layout",
                              f"No usable layout found. {REASONS[reason].capitalize()} and no compatible catalogue entry was found.",
                              fallbackReason=reason)
    geometry, mapping, evidence = found
    return geometry, mapping, "retrieved", {
        **evidence, "adapterVersion": 1, "outputVersion": 1, "fallbackReason": reason,
    }


async def load_brief(db, project_id, brief_id):
    version = await brief_in_project(db, project_id, brief_id)
    return version, require_generation_brief(version["brief"])


async def candidate_view(db, owner_id, plan_id, candidate, version):
    try:
        PlanGeometry.model_validate(candidate["geometry"])
    except ValidationError as error:
        raise GenerationError(422, "candidate_unreadable", "This candidate could not be reopened. Generate another layout.") from error
    plan = await owned_plan(db, owner_id, plan_id)
    return {**candidate, "briefName": version["brief"]["name"], "briefConfirmedAt": version["confirmedAt"],
            "currentRevisionId": plan["head_revision_id"]}


async def generate_candidate(owner_id, plan_id, request: GenerateCandidate, provider_factory=configured_provider):
    async with await connect() as db:
        plan = await owned_plan(db, owner_id, plan_id)
        if not await store.lock_operation(db, plan_id, request.requestId):
            raise GenerationError(409, "candidate_pending", "This layout request is still running. Try again.")
        version, brief = await load_brief(db, plan["projectId"], request.briefVersionId)
        previous = await store.find_request(db, plan_id, request.requestId)
        if previous is not None:
            if (previous["briefVersionId"], previous["baseRevisionId"]) != (request.briefVersionId, request.baseRevisionId):
                raise GenerationError(409, "candidate_request_conflict", "Start a new request for this brief or revision.")
            return await candidate_view(db, owner_id, plan_id, previous, version), False

        # Check the latest head before provider work without locking out a competing save.
        plan = await owned_plan(db, owner_id, plan_id)
        if plan["head_revision_id"] != request.baseRevisionId:
            raise GenerationError(409, "stale_candidate_request", "A newer revision was saved. Review it before generating.",
                                  currentRevisionId=plan["head_revision_id"])
        geometry, mapping, method, provenance = await produce_layout(brief, provider_factory)
        checks = source_checks(geometry, brief, mapping)
        candidate = await store.insert_candidate(db, plan, request, geometry, mapping, method, checks, provenance)
        return await candidate_view(db, owner_id, plan_id, candidate, version), True


async def reopen_candidate(owner_id, plan_id, candidate_id):
    async with await connect() as db:
        plan = await owned_plan(db, owner_id, plan_id)
        candidate = await store.find_candidate(db, plan_id, candidate_id)
        version, _ = await load_brief(db, plan["projectId"], candidate["briefVersionId"])
        return await candidate_view(db, owner_id, plan_id, candidate, version)
