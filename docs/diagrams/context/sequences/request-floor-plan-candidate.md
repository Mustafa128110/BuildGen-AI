# Sequence diagram · Request a floor plan candidate

**Status:** verified on the disposable Compose stack with fixture, catalogue and loopback-provider evidence.

**Print:** A4 landscape.

Participants are the designer, Saved plans controller, Express proxy, FastAPI, F01 workflow, provider, rectangle adapter, authored catalogue and PostgreSQL.

1. The designer selects the exact confirmed version. React posts its ID, expected base revision or null, and a scoped request UUID through Express.
2. FastAPI checks the member session, origin and request contract. F01 resolves the owned plan, claims the operation, and loads the exact brief under its project. Invalid briefs and foreign resources end the request.
3. An already completed operation with matching inputs reopens its source. A new operation compares the head and returns a stale-request error before provider work if it differs.
4. Attempt the configured provider once within the provider budget. Decode exact integer rectangles, validate canonical plot and derived corners, and map brief instances to application element IDs.
5. On eligible provider failure, select a compatible authored catalogue entry against the same brief. With neither usable output nor match, return no usable layout and write nothing.
6. Attach draft warnings, relationship intent and unknown checks. Persist a single immutable source with geometry, provenance and original base. Read the current head separately for the response.
7. React presents the scoped source for review, or ignores a result for an inactive request. On refresh, the account, plan and tab scope identifies a recovery record. React uses an authorized candidate read for a source pointer. An uncertain delivery can replay the same exact request identity.

[Workflow](../../../../backend/buildgen_api/generation.py) · [Migration](../../../../backend/migrations/0005_floor_plan_candidates.sql) · [Evidence](../../../features/F01-generation.md)
