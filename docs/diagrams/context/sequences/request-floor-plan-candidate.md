# Sequence diagram · Request a floor plan candidate

**Status:** implemented. The main app path has fixture and authored catalogue acceptance. See the F01 handoff for separate prompted-provider and ResPlan worker evidence.

**Print:** A4 landscape.

Participants are the designer, Saved plans controller, Express proxy, FastAPI, F01 workflow, optional inference provider, geometry adapter, authored catalogue and PostgreSQL.

1. The designer selects the exact confirmed version. React posts its ID, expected base revision or null, and a scoped request UUID through Express.
2. FastAPI checks the member session, origin and request contract. F01 resolves the owned plan, claims the operation, and loads the exact brief under its project. Invalid briefs and foreign resources end the request.
3. An already completed operation with matching inputs reopens its source. A new operation compares the head and returns a stale-request error before provider work if it differs.
4. Attempt the configured provider once within the provider budget. Fixture or prompted output uses the rectangle adapter. The ResPlan branch sends the confirmed brief translated to `buildgen-layout-1.0` at `POST /v1/layouts`. Verify returned units, IDs, types and polygon layers. Preserve the room and entrance footprints and optional interior boundary. This worker output has empty wall and hosted opening layers.
5. On eligible provider failure, select a compatible authored catalogue entry against the same brief. With neither usable output nor match, return no usable layout and write nothing.
6. Attach draft warnings, relationship intent and unknown checks. Persist a single immutable source with geometry, provenance and original base. Read the current head separately for the response.
7. React presents the scoped source for review, or ignores a result for an inactive request. On refresh, the account, plan and tab scope identifies a recovery record. React uses an authorized candidate read for a source pointer. An uncertain delivery can replay the same exact request identity.

[Workflow](../../../../backend/buildgen_api/generation.py) · [ResPlan adapter](../../../../backend/buildgen_api/resplan_layout.py) · [Source migration](../../../../backend/migrations/0005_floor_plan_candidates.sql) · [ResPlan method migration](../../../../backend/migrations/0006_resplan_candidate_method.sql) · [Evidence](../../../features/F01-generation.md)
