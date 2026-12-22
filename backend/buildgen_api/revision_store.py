from uuid import UUID

from psycopg.types.json import Jsonb

from .brief_contracts import require_generation_brief
from .database import connect
from .revision_contracts import SaveRevision


class MissingResource(Exception):
    pass


class UnknownBrief(Exception):
    pass


class ConfirmationConflict(Exception):
    pass


class StaleRevision(Exception):
    def __init__(self, current_revision_id: UUID | None):
        self.current_revision_id = current_revision_id


REVISION_METADATA = """
    id, plan_id AS "planId", revision_number AS "revisionNumber",
    parent_revision_id AS "parentRevisionId", brief_version_id AS "briefVersionId",
    author_id AS "authorId", created_at AS "createdAt", candidate_id AS "candidateId"
"""
BRIEF_FIELDS = 'id, brief, confirmed_at AS "confirmedAt"'


async def list_projects(owner_id: UUID):
    async with await connect() as db:
        cursor = await db.execute("""
            SELECT id, name FROM buildgen_design.projects
            WHERE owner_id = %s ORDER BY created_at DESC, id
        """, (owner_id,))
        return await cursor.fetchall()


async def owned_project(db, owner_id: UUID, project_id: UUID):
    cursor = await db.execute("""
        SELECT id, name FROM buildgen_design.projects WHERE id = %s AND owner_id = %s
    """, (project_id, owner_id))
    project = await cursor.fetchone()
    if project is None:
        raise MissingResource
    return project


async def insert_plan(db, project_id: UUID, name: str):
    cursor = await db.execute("""
        INSERT INTO buildgen_design.plans (project_id, name) VALUES (%s, %s)
        RETURNING id, name, project_id AS "projectId"
    """, (project_id, name))
    return await cursor.fetchone()


async def create_project(owner_id: UUID, name: str):
    async with await connect() as db:
        cursor = await db.execute("""
            INSERT INTO buildgen_design.projects (owner_id, name) VALUES (%s, %s)
            RETURNING id, name
        """, (owner_id, name))
        project = await cursor.fetchone()
        plan = await insert_plan(db, project["id"], "Main plan")
        return {**project, "plans": [plan], "briefVersions": []}


async def get_project(owner_id: UUID, project_id: UUID):
    async with await connect() as db:
        project = await owned_project(db, owner_id, project_id)
        plans = await db.execute("""
            SELECT id, name, project_id AS "projectId" FROM buildgen_design.plans
            WHERE project_id = %s ORDER BY name, id
        """, (project_id,))
        briefs = await db.execute(f"""
            SELECT {BRIEF_FIELDS} FROM buildgen_design.brief_versions
            WHERE project_id = %s ORDER BY confirmed_at DESC, id
        """, (project_id,))
        return {**project, "plans": await plans.fetchall(), "briefVersions": await briefs.fetchall()}


async def create_plan(owner_id: UUID, project_id: UUID, name: str):
    async with await connect() as db:
        await owned_project(db, owner_id, project_id)
        return await insert_plan(db, project_id, name)


async def brief_in_project(db, project_id: UUID, version_id: UUID):
    cursor = await db.execute(f"""
        SELECT {BRIEF_FIELDS} FROM buildgen_design.brief_versions
        WHERE project_id = %s AND id = %s
    """, (project_id, version_id))
    version = await cursor.fetchone()
    if version is None:
        raise MissingResource
    return version


async def get_brief(owner_id: UUID, project_id: UUID, version_id: UUID):
    async with await connect() as db:
        await owned_project(db, owner_id, project_id)
        return await brief_in_project(db, project_id, version_id)


async def confirm_brief(owner_id: UUID, project_id: UUID, brief: dict, confirmation_id: UUID | None):
    async with await connect() as db:
        await owned_project(db, owner_id, project_id)
        cursor = await db.execute(f"""
            INSERT INTO buildgen_design.brief_versions (project_id, brief, confirmation_id)
            VALUES (%s, %s, %s)
            ON CONFLICT (project_id, confirmation_id) DO NOTHING
            RETURNING {BRIEF_FIELDS}
        """, (project_id, Jsonb(brief), confirmation_id))
        version = await cursor.fetchone()
        if version is not None:
            return version, True
        cursor = await db.execute(f"""
            SELECT {BRIEF_FIELDS} FROM buildgen_design.brief_versions
            WHERE project_id = %s AND confirmation_id = %s
        """, (project_id, confirmation_id))
        version = await cursor.fetchone()
        if version["brief"] != brief:
            raise ConfirmationConflict
        return version, False


async def owned_plan(db, owner_id: UUID, plan_id: UUID, *, lock: bool = False):
    cursor = await db.execute("""
        SELECT p.id, p.name, p.project_id AS "projectId", p.head_revision_id
        FROM buildgen_design.plans p
        JOIN buildgen_design.projects project ON project.id = p.project_id
        WHERE p.id = %s AND project.owner_id = %s
    """ + (" FOR UPDATE OF p" if lock else ""), (plan_id, owner_id))
    plan = await cursor.fetchone()
    if plan is None:
        raise MissingResource
    return plan


async def find_revision(db, plan_id: UUID, revision_id: UUID):
    cursor = await db.execute(f"""
        SELECT {REVISION_METADATA}, geometry,
            (SELECT brief FROM buildgen_design.brief_versions WHERE id = brief_version_id) AS brief
        FROM buildgen_design.plan_revisions
        WHERE plan_id = %s AND id = %s
    """, (plan_id, revision_id))
    revision = await cursor.fetchone()
    if revision is None:
        raise MissingResource
    return revision


async def get_revision(owner_id: UUID, plan_id: UUID, revision_id: UUID):
    async with await connect() as db:
        await owned_plan(db, owner_id, plan_id)
        return await find_revision(db, plan_id, revision_id)


async def get_plan(owner_id: UUID, plan_id: UUID):
    async with await connect() as db:
        plan = await owned_plan(db, owner_id, plan_id)
        head_id = plan.pop("head_revision_id")
        if head_id is None:
            return {**plan, "head": None, "history": []}
        head = await find_revision(db, plan_id, head_id)
        history = await db.execute(f"""
            SELECT {REVISION_METADATA} FROM buildgen_design.plan_revisions
            WHERE plan_id = %s AND revision_number <= %s ORDER BY revision_number DESC
        """, (plan_id, head["revisionNumber"]))
        return {**plan, "head": head, "history": await history.fetchall()}


async def save_revision(owner_id: UUID, plan_id: UUID, request: SaveRevision):
    async with await connect() as db:
        plan = await owned_plan(db, owner_id, plan_id, lock=True)
        head_id = plan["head_revision_id"]
        if head_id != request.baseRevisionId:
            raise StaleRevision(head_id)
        project_id = plan["projectId"]
        brief_cursor = await db.execute("""
            SELECT brief FROM buildgen_design.brief_versions WHERE project_id = %s AND id = %s
        """, (project_id, request.briefVersionId))
        brief = await brief_cursor.fetchone()
        if request.candidateId is not None:
            source = await db.execute("""
                SELECT id FROM buildgen_design.floor_plan_candidates
                WHERE project_id = %s AND plan_id = %s AND brief_version_id = %s AND id = %s
            """, (project_id, plan_id, request.briefVersionId, request.candidateId))
            if brief is None or await source.fetchone() is None:
                raise MissingResource
            require_generation_brief(brief["brief"])
        elif brief is None:
            raise UnknownBrief
        previous = await db.execute("""
            SELECT revision_number FROM buildgen_design.plan_revisions WHERE id = %s AND plan_id = %s
        """, (head_id, plan_id))
        row = await previous.fetchone()
        revision_number = row["revision_number"] + 1 if row else 1
        cursor = await db.execute(f"""
            INSERT INTO buildgen_design.plan_revisions
                (project_id, plan_id, revision_number, parent_revision_id, brief_version_id, author_id, geometry, candidate_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING {REVISION_METADATA}, geometry
        """, (project_id, plan_id, revision_number, head_id, request.briefVersionId, owner_id,
              Jsonb(request.geometry.model_dump(mode="json")), request.candidateId))
        revision = await cursor.fetchone()
        await db.execute("UPDATE buildgen_design.plans SET head_revision_id = %s WHERE id = %s",
                         (revision["id"], plan_id))
        return {**revision, **brief}
