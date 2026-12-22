# Sequence diagram · Save a plan revision

**Status:** implemented and verified against PostgreSQL in the Saved plans workspace.

**Print:** A4 landscape.

## Participants

Designer, React `PlanEditor`, Express proxy, FastAPI revision router, revision store, PostgreSQL.

## Messages and branches

1. The designer selects **Save draft**. `PlanEditor` sends `POST /api/v1/plans/{id}/revisions` through Express with the expected `baseRevisionId`, confirmed `briefVersionId`, and complete versioned geometry.
2. The router resolves the browser session and validates the origin and body. A structurally invalid request returns `422`, and the editor keeps the working geometry.
3. The store begins a transaction and selects the requested plan for the authorized owner with a row lock. A missing or foreign plan returns `404`.
4. If the base differs from the stored head, the transaction ends without an insert and the router returns `409 stale_revision` with the current head ID. The dirty editor remains open and can fetch the latest plan separately to display a comparison. Discarding the draft to reopen requires confirmation.
5. If the base matches, the store checks that the brief belongs to the same project. It inserts a new revision with the next plan-scoped number and the former head as parent. It updates the plan head and commits both writes together.
6. The router returns `201` with saved geometry, revision identity, and any draft warnings. React presents the saved revision. Reopening through `GET /api/v1/plans/{id}` loads the stored head and metadata for earlier revisions.

[Editor](../../../../frontend/src/features/plan-revisions/plan-editor.tsx) · [Router](../../../../backend/buildgen_api/revision_routes.py) · [Store](../../../../backend/buildgen_api/revision_store.py) · [PostgreSQL tests](../../../../tests/plan-revisions/postgres/revisions.test.mjs)

## F01 candidate-linked save

Adoption writes only the tab draft. The explicit save adds optional `candidateId` and sends the candidate's exact brief and the reviewed save base. Inside the existing plan transaction, the store uses the composite scope to verify the source and inserts its ID on the revision. A successful response includes that source ID. React reopens source provenance with an authorized candidate read.

On a conflict, keep dirty geometry, fetch the latest for comparison and wait for explicit application against the reviewed head. The next Save draft sends that reviewed ID once. A second head advance is another conflict.

[F01 evidence](../../../features/F01-generation.md)
