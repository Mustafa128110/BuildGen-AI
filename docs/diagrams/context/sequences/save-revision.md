# Sequence diagram · Save a plan revision

**Status** Implemented in Saved plans and in Studio for an existing head.

**Print** A4 landscape.

## Participants

Designer, React Saved plans editor or Studio, Express proxy, FastAPI revision router, revision store, PostgreSQL.

## Messages and branches

1. The designer selects **Save draft**. The browser posts to `/api/v1/plans/{id}/revisions` through Express with `baseRevisionId`, `briefVersionId`, whole canonical geometry and applicable `candidateId`. Studio captures the committed snapshot and retains the opened head's exact brief and candidate source.
2. The router resolves the browser session and validates the origin and body. A structurally invalid request returns `422`, and the editor keeps the working geometry.
3. The store begins a transaction and selects the requested plan for the authorized owner with a row lock. A missing or foreign plan returns `404`.
4. If the base differs from the stored head, the transaction ends without an insert. The router returns `409 stale_revision` and the current head ID. Studio keeps the local snapshot and undo/redo history, blocks another save against that base, and can fetch the latest head for independent read-only comparison and F03 findings. Confirming discard reloads the plan before the designer reapplies edits.
5. If the base matches, the store checks the brief and optional source in the owning scope. It inserts a new revision with the next plan-scoped number and the former head as parent. It updates the plan head and commits both writes together.
6. The router returns `201` with saved geometry, revision identity, source and any draft warnings. Studio sets the returned head, resets history and requests F03 findings by the new revision ID. Reopening through `GET /api/v1/plans/{id}` loads the current head.

## F01 candidate-linked save

Adoption writes the tab draft in Saved plans. The first explicit save adds `candidateId` and sends the candidate's exact brief and reviewed save base. Subsequent Studio saves carry the source under that same brief. Saved plans can explicitly apply a complete adopted layout against a reviewed head after a conflict. A second head advance can still return another conflict.

[Saved plans editor](../../../../frontend/src/features/plan-revisions/plan-editor.tsx) · [Studio controller](../../../../frontend/src/features/studio/use-saved-studio.ts) · [Router](../../../../backend/buildgen_api/revision_routes.py) · [Store](../../../../backend/buildgen_api/revision_store.py) · [F05 evidence](../../../features/F05-editor.md)
