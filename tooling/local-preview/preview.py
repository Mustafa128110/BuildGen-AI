"""Launch the existing BuildGen UI with an isolated, in-memory model preview."""

import argparse
import asyncio
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from uuid import UUID, uuid4

import uvicorn
from fastapi import FastAPI


WEB = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(WEB / "backend"))

from buildgen_api import revision_routes as routes, revision_store as real_store
from buildgen_api.floor_plan_validation import report
from buildgen_api.generation import GenerationError, produce_layout
from buildgen_api.generation_geometry import source_checks
from buildgen_api.generation_provider import ResPlanProvider
from buildgen_api.brief_contracts import StructuredBrief
from buildgen_api.design_chat import design_chat
from buildgen_api.plan_geometry import PlanGeometry
from buildgen_api.validation_contracts import CandidateSubject, DraftSubject
from guided_chat import guide


GUEST_ID = UUID("8b1fe472-da71-4bee-8175-cbbe4c8c7316")
PROJECT_ID = UUID("a8b16ce9-dcb5-4645-af9a-467859e71a1a")
PLAN_ID = UUID("272f5cec-bafd-48af-bf04-2474ae7c5311")
BRIEF_ID = UUID("7aaea45a-5c60-4087-a8d8-4cdf851a3b65")


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def find(records, entry_id):
    if entry_id not in records:
        raise real_store.MissingResource
    return records[entry_id]


class Guest:
    async def session(self, _cookie):
        return {"id": str(GUEST_ID), "name": "Model Preview Guest", "username": None,
                "email": "preview@example.invalid", "organization": "Temporary workspace",
                "role": "Guest", "avatar": "MP", "quotaUsed": 0, "quotaTotal": 25}


class PreviewStorage:
    ConfirmationConflict = real_store.ConfirmationConflict

    def __init__(self, provider):
        self.provider = provider
        self.projects = {PROJECT_ID: {"id": PROJECT_ID, "name": "Temporary ResPlan preview"}}
        self.plans = {PLAN_ID: {"id": PLAN_ID, "name": "Sample floor plan", "projectId": PROJECT_ID}}
        brief = json.loads((WEB / "tests/requirements/fixtures/canonical.json").read_text(encoding="utf-8"))
        brief["entranceRoomId"] = brief["rooms"][0]["id"]
        self.briefs = {PROJECT_ID: {BRIEF_ID: {"id": BRIEF_ID, "brief": brief, "confirmedAt": timestamp()}}}
        self.confirmations = {}
        self.revisions = {PLAN_ID: {}}
        self.candidates = {PLAN_ID: {}}
        self.requests = {}
        self.generation_lock = asyncio.Lock()

    async def list_projects(self, _owner):
        return list(self.projects.values())

    async def get_project(self, _owner, project_id):
        project = find(self.projects, project_id)
        return {**project, "plans": [plan for plan in self.plans.values() if plan["projectId"] == project_id],
                "briefVersions": list(reversed(self.briefs[project_id].values()))}

    async def create_project(self, owner, name):
        project_id = uuid4()
        self.projects[project_id] = {"id": project_id, "name": name}
        self.briefs[project_id] = {}
        await self.create_plan(owner, project_id, "Main plan")
        return await self.get_project(owner, project_id)

    async def create_plan(self, _owner, project_id, name):
        find(self.projects, project_id)
        plan_id = uuid4()
        plan = {"id": plan_id, "name": name, "projectId": project_id}
        self.plans[plan_id] = plan
        self.revisions[plan_id] = {}
        self.candidates[plan_id] = {}
        return plan

    async def get_brief(self, _owner, project_id, version_id):
        return find(find(self.briefs, project_id), version_id)

    async def confirm_brief(self, _owner, project_id, brief, confirmation_id):
        versions = find(self.briefs, project_id)
        key = (project_id, confirmation_id)
        if key in self.confirmations:
            previous = self.confirmations[key]
            if previous["brief"] != brief:
                raise self.ConfirmationConflict
            return previous, False
        version_id = uuid4()
        version = {"id": version_id, "brief": brief, "confirmedAt": timestamp()}
        versions[version_id] = version
        if confirmation_id is not None:
            self.confirmations[key] = version
        return version, True

    def head_id(self, plan_id):
        return next(reversed(find(self.revisions, plan_id)), None)

    async def get_plan(self, _owner, plan_id):
        plan = find(self.plans, plan_id)
        revisions = list(reversed(self.revisions[plan_id].values()))
        history = [{key: value for key, value in rev.items() if key not in {"geometry", "brief"}} for rev in revisions]
        return {**plan, "head": dict(revisions[0]) if revisions else None, "history": history}

    async def get_revision(self, _owner, plan_id, revision_id):
        return dict(find(find(self.revisions, plan_id), revision_id))

    async def save_revision(self, owner, plan_id, request):
        plan = find(self.plans, plan_id)
        head_id = self.head_id(plan_id)
        if request.baseRevisionId != head_id:
            raise real_store.StaleRevision(head_id)
        linked = await self.get_brief(owner, plan["projectId"], request.briefVersionId)
        if request.candidateId is not None:
            source = find(self.candidates[plan_id], request.candidateId)
            if source["briefVersionId"] != request.briefVersionId:
                raise real_store.MissingResource
        revisions = self.revisions[plan_id]
        revision_id = uuid4()
        revision = {"id": revision_id, "planId": plan_id, "revisionNumber": len(revisions) + 1,
                    "parentRevisionId": head_id, "briefVersionId": request.briefVersionId,
                    "authorId": owner, "candidateId": request.candidateId, "createdAt": timestamp(),
                    "geometry": request.geometry.model_dump(mode="json"), "brief": linked["brief"]}
        revisions[revision_id] = revision
        return dict(revision)

    async def reopen_candidate(self, _owner, plan_id, candidate_id):
        source = find(find(self.candidates, plan_id), candidate_id)
        return {**source, "currentRevisionId": self.head_id(plan_id)}

    async def generate_candidate(self, owner, plan_id, request):
        async with self.generation_lock:
            plan = find(self.plans, plan_id)
            key = (plan_id, request.requestId)
            if key in self.requests:
                previous = await self.reopen_candidate(owner, plan_id, self.requests[key])
                if (previous["briefVersionId"], previous["baseRevisionId"]) != (request.briefVersionId, request.baseRevisionId):
                    raise GenerationError(409, "candidate_request_conflict", "Start a new layout request.")
                return previous, False
            if self.head_id(plan_id) != request.baseRevisionId:
                raise GenerationError(409, "stale_candidate_request", "A newer draft was saved. Review it first.",
                                      currentRevisionId=self.head_id(plan_id))
            version = await self.get_brief(owner, plan["projectId"], request.briefVersionId)
            brief = StructuredBrief.model_validate(version["brief"])
            geometry, mapping, method, provenance = await produce_layout(
                brief, provider_factory=lambda: self.provider, catalogue={"entries": []},
            )
            candidate_id = uuid4()
            source = {**request.model_dump(), "candidateId": candidate_id, "projectId": plan["projectId"],
                      "planId": plan_id, "currentRevisionId": self.head_id(plan_id), "method": method,
                      "briefName": brief.name, "briefConfirmedAt": version["confirmedAt"], "createdAt": timestamp(),
                      "geometry": geometry.model_dump(mode="json"), "roomMapping": mapping,
                      "checks": source_checks(geometry, brief, mapping), "provenance": provenance}
            self.candidates[plan_id][candidate_id] = source
            self.requests[key] = candidate_id
            return source, True

    async def validate_snapshot(self, owner, plan_id, subject, draft=None):
        plan = find(self.plans, plan_id)
        if isinstance(subject, CandidateSubject):
            snapshot = await self.reopen_candidate(owner, plan_id, subject.candidateId)
        elif isinstance(subject, DraftSubject):
            snapshot = draft.model_dump()
        else:
            snapshot = await self.get_revision(owner, plan_id, subject.revisionId)
            subject = subject.model_copy(update={"candidateId": snapshot["candidateId"]})
        source = await self.reopen_candidate(owner, plan_id, subject.candidateId) if subject.candidateId else None
        brief_id = snapshot["briefVersionId"]
        linked = await self.get_brief(owner, plan["projectId"], brief_id)
        mapping = source["roomMapping"] if source and source["briefVersionId"] == brief_id else None
        return report(PlanGeometry.model_validate(snapshot["geometry"]), linked["brief"], subject,
                      plan["projectId"], plan_id, brief_id, mapping)


def create_app(origin, worker_url, live_chat=False):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    guest = Guest()
    storage = PreviewStorage(ResPlanProvider(worker_url, "resplan-70-30-native-ranked"))
    routes.store = storage
    routes.generate_candidate = storage.generate_candidate
    routes.reopen_candidate = storage.reopen_candidate
    routes.validate_snapshot = storage.validate_snapshot
    app.include_router(routes.revision_router(origin, guest, chat=design_chat if live_chat else guide))
    app.add_exception_handler(GenerationError, routes.generation_error)
    app.add_exception_handler(routes.RevisionHTTPError, routes.revision_http_error)
    app.add_exception_handler(real_store.MissingResource, routes.missing_resource)
    app.add_exception_handler(real_store.UnknownBrief, routes.unknown_brief)
    app.add_exception_handler(real_store.StaleRevision, routes.stale_revision)

    @app.api_route("/api/auth/session", methods=["GET", "HEAD"])
    async def session():
        return routes.private_response({"success": True, "user": await guest.session(None)})

    return app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=3000)
    parser.add_argument("--qwen-port", type=int, help="Use the real local Qwen 7B service instead of the preview guide")
    args = parser.parse_args()
    origin = f"http://127.0.0.1:{args.port}"
    model_python = os.getenv("BUILDGEN_RESPLAN_PYTHON", str(WEB / "tooling/.venv/Scripts/python.exe"))
    worker_command = [model_python, "-B", str(WEB / "tooling/serve-resplan.py"),
                      "--port", "0", "--bundle", str(WEB / "research/runs/buildgen-resplan-70-30-final-models.zip")]
    os.environ["BUILDGEN_GENERATION_PROVIDER_SECONDS"] = "8"
    if args.qwen_port:
        os.environ["APP_ENV"] = "development"
        os.environ["BUILDGEN_QWEN_CHAT_ENDPOINT"] = f"http://127.0.0.1:{args.qwen_port}/v1/chat/completions"
    with subprocess.Popen(worker_command, stdout=subprocess.PIPE, text=True, creationflags=subprocess.CREATE_NO_WINDOW) as worker:
        frontend = None
        try:
            banner = worker.stdout.readline().strip()
            worker_url = banner.removeprefix("ResPlan serving at ")
            if not worker_url.startswith("http://127.0.0.1:"):
                raise RuntimeError("Could not start the trained ResPlan worker.")
            app = create_app(origin, worker_url, live_chat=bool(args.qwen_port))
            with socket.socket() as backend_socket:
                backend_socket.bind(("127.0.0.1", 0))
                backend_port = backend_socket.getsockname()[1]
                env = os.environ | {"FRONTEND_HOST": "127.0.0.1", "FRONTEND_PORT": str(args.port),
                                    "BACKEND_URL": f"http://127.0.0.1:{backend_port}"}
                frontend = subprocess.Popen(["node", "serve.mjs"], cwd=WEB / "frontend", env=env,
                                            creationflags=subprocess.CREATE_NO_WINDOW)
                print(f"Guest model preview: {origin}/plans?plan={PLAN_ID}", flush=True)
                uvicorn.Server(uvicorn.Config(app, access_log=False)).run(sockets=[backend_socket])
        finally:
            for process in (frontend, worker):
                if process and process.poll() is None:
                    process.terminate()
                    process.wait(timeout=10)


if __name__ == "__main__":
    main()
