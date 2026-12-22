from psycopg.types.json import Jsonb

from .revision_store import MissingResource


CANDIDATE_FIELDS = """
    id AS "candidateId", project_id AS "projectId", plan_id AS "planId",
    brief_version_id AS "briefVersionId", base_revision_id AS "baseRevisionId",
    request_id AS "requestId", created_at AS "createdAt", method, geometry,
    room_mapping AS "roomMapping", checks, provenance
"""


async def lock_operation(db, plan_id, request_id):
    cursor = await db.execute("""
        SELECT pg_try_advisory_xact_lock(hashtextextended(%s, 1)) AS acquired
    """, (f"floor-plan:{plan_id}:{request_id}",))
    return (await cursor.fetchone())["acquired"]


async def find_request(db, plan_id, request_id):
    cursor = await db.execute(f"""
        SELECT {CANDIDATE_FIELDS} FROM buildgen_design.floor_plan_candidates
        WHERE plan_id = %s AND request_id = %s
    """, (plan_id, request_id))
    return await cursor.fetchone()


async def find_candidate(db, plan_id, candidate_id):
    cursor = await db.execute(f"""
        SELECT {CANDIDATE_FIELDS} FROM buildgen_design.floor_plan_candidates
        WHERE plan_id = %s AND id = %s
    """, (plan_id, candidate_id))
    candidate = await cursor.fetchone()
    if candidate is None:
        raise MissingResource
    return candidate


async def insert_candidate(db, plan, request, geometry, mapping, method, checks, provenance):
    cursor = await db.execute(f"""
        INSERT INTO buildgen_design.floor_plan_candidates (
            project_id, plan_id, brief_version_id, base_revision_id, request_id, method,
            geometry, room_mapping, checks, provenance
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING {CANDIDATE_FIELDS}
    """, (plan["projectId"], plan["id"], request.briefVersionId, request.baseRevisionId, request.requestId,
          method, Jsonb(geometry.model_dump(mode="json")), Jsonb(mapping), Jsonb(checks), Jsonb(provenance)))
    return await cursor.fetchone()
