# Projects and plan revisions

**Milestone:** FYP-I foundation.

**Status:** implemented and verified in the Saved plans workspace on `feature/geometry-revisions`.

Open a persisted head with **Open in Studio**. Studio edits and saves through the same owner-scoped endpoints and immutable revision transaction. [F05 workflow and verification](F05-editor.md)

## Start here and changes delivered

From `/studio`, select **Saved plans**. Create a project, open **Brief & Requirements** to confirm a brief, return to the plan and select the version, and start with an empty plot or load the [two-room example](../../frontend/src/features/plan-revisions/data/two-room-plan.json). Use supported wall and opening edits, save a draft, refresh to reopen the head, or compare a previous revision. Stale drafts remain in their own tab for review.

## Code map

| Path | Responsibility |
| --- | --- |
| [Workspace](../../frontend/src/features/plan-revisions/page.tsx) and [editor](../../frontend/src/features/plan-revisions/plan-editor.tsx) | Member entry point, brief selection, draft state, revision history, save errors and conflict controls. |
| [Geometry edits](../../frontend/src/features/plan-revisions/model/geometry-edits.ts) and [SVG preview](../../frontend/src/features/plan-revisions/plan-preview.tsx) | Update supported geometry and preserve element identity. The preview converts local Y-up coordinates to SVG Y-down. |
| [Browser client](../../frontend/src/features/plan-revisions/client.ts) and [FastAPI router](../../backend/buildgen_api/revision_routes.py) | Same-origin JSON transport, account session, validation and readable error responses. |
| [Canonical geometry parser](../../backend/buildgen_api/plan_geometry.py) and [store](../../backend/buildgen_api/revision_store.py) | Validate geometry structure, scope all reads and writes to the project owner, and write revisions atomically. |
| [F03 validation](F03-validation.md) | Computes the current preview report and projects geometry and type-shortage findings into the revision warning response after the save transaction. |

## Contract and data

- `GET/POST /api/v1/projects` lists or creates the owner's projects. Creation adds a main plan in the same transaction. `GET /api/v1/projects/{id}` lists that project's plans and confirmed briefs. `POST /api/v1/projects/{id}/plans` adds an alternative. `POST /api/v1/projects/{id}/brief-versions` confirms a brief independently of saving geometry. `GET /api/v1/projects/{id}/brief-versions/{versionId}` reopens the exact version. [F02](F02-requirements.md) defines structured and legacy payloads and confirmation retry behavior.
- `GET /api/v1/plans/{id}` returns head and history. `GET /api/v1/plans/{id}/revisions/{revisionId}` opens a historical snapshot. `POST /api/v1/plans/{id}/revisions` uses the [approved geometry and save contract](../progress/decisions/0001-plan-revision-contract.md). Save returns `201` with the new immutable identity and warnings. `401` requires sign-in, `404` covers unavailable or foreign resources, `422` covers malformed inputs or a brief from the wrong project, and `409 stale_revision` preserves local edits. Mutations require the configured origin.
- F01 adds the optional `candidateId` to the same revision save. It must identify a source in the same project, plan and brief. The source keeps its original base, and the editor sends the head explicitly reviewed for the save. [F01 source and recovery](F01-generation.md#contracts-and-storage)
- [Migration 0003](../../backend/migrations/0003_plan_revisions.sql) adds `buildgen_design.projects`, `brief_versions`, `plans`, and `plan_revisions`. The brief, head, and parent references use composite foreign keys to enforce their scope. The API role can append briefs and revisions and change a plan's head. Existing authentication rows are preserved. The sample catalogue's browser-only projects have no persisted records to migrate.

## Acceptance and evidence

| Check | Evidence |
| --- | --- |
| Exact integer geometry, supported edit identity, draft warnings and rejected structural defects | `npm run test:geometry`: five Python and two TypeScript cases against the shared fixture. |
| Ownership, project-scoped brief links, roundtrip, immutable history and concurrent writes | `npm run test:geometry-postgres`: three API/PostgreSQL cases plus one two-tab Chrome case. Both initial and later races returned one `201` and one `409`; the browser preserved the losing draft and compared it with the saved revision. |
| Existing auth and application flows | `npm test`, `npm run lint`, and five `npm run test:auth-postgres` cases passed. |
| Migration and role boundaries | Disposable PostgreSQL 18.7 applied versions 1–3 on a fresh database and applied 3 to an auth-only database with a preserved fixture account. PostgreSQL privilege checks confirmed runtime revision update/delete are denied and head update is allowed. |

See the [test guide](../../tests/README.md#postgresql-revision-acceptance) for the isolated Compose commands.

## Diagram delivery and follow-up

Updated the [ERD](../diagrams/context/erd.md), [class](../diagrams/context/class.md), [component](../diagrams/context/components/system.md), [save sequence](../diagrams/context/sequences/save-revision.md) and [diagram index](../diagrams/index.md). Added the [draft state](../diagrams/context/states/plan-draft.md) and [fixture object](../diagrams/context/objects/two-room-plan.md) contexts. The [brief-to-adoption activity](../diagrams/context/activities/brief-to-adopted-plan.md) gained a note about the implemented save workflow and remains planned.

This slice predates the [per-file approval process](_handoff.md). Agree on exact diagram paths and actions before starting any follow-up work.

The full F02 requirements form uses this API. A reopened plan selects the brief linked to its saved head. Selecting another confirmed version affects only a later explicit save. Saved plans includes live F03 reports. F05 canvas, F06 3D and later outputs have their own feature work. The shipped workspace supports explicit example or empty-plot starts, isolated wall edits and manual stale-save recovery. The full canvas and its undo/redo, generation and 3D synchronization have their own acceptance criteria.
