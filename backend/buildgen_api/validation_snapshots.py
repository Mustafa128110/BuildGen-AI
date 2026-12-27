
from starlette.concurrency import run_in_threadpool

from .database import connect
from .floor_plan_validation import report
from .generation_store import find_candidate
from .plan_geometry import PlanGeometry
from .revision_store import brief_in_project, find_revision, owned_plan
from .validation_contracts import CandidateSubject, DraftSubject, RevisionSubject


async def validate_snapshot(owner_id, plan_id, subject, draft=None):
    async with await connect() as db:
        plan = await owned_plan(db, owner_id, plan_id)
        project_id = plan["projectId"]
        source = None
        if isinstance(subject, CandidateSubject):
            source = await find_candidate(db, plan_id, subject.candidateId)
            raw_geometry = source["geometry"]
            brief_id = source["briefVersionId"]
        elif isinstance(subject, RevisionSubject):
            revision = await find_revision(db, plan_id, subject.revisionId)
            subject = subject.model_copy(update={"candidateId": revision["candidateId"]})
            raw_geometry = revision["geometry"]
            brief_id = revision["briefVersionId"]
        else:
            raw_geometry = draft.geometry
            brief_id = draft.briefVersionId
            if subject.baseRevisionId is not None:
                await find_revision(db, plan_id, subject.baseRevisionId)
        if not source and subject.candidateId is not None:
            source = await find_candidate(db, plan_id, subject.candidateId)
        linked = await brief_in_project(db, project_id, brief_id)
        mapping = None
        if source and source["briefVersionId"] == brief_id:
            mapping = source["roomMapping"]
    geometry = raw_geometry if isinstance(subject, DraftSubject) else PlanGeometry.model_validate(raw_geometry)
    return await run_in_threadpool(report, geometry, linked["brief"], subject, project_id, plan_id, brief_id, mapping)
