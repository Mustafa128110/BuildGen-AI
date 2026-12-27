# BuildGen architecture

## Current checkout

This baseline describes the local FastAPI working tree, which includes changes beyond Git commit `061a215`. Use a verified commit or tag when citing the architecture in an evaluation deliverable.

| Layer | Entry point and role |
| --- | --- |
| Browser | [React entry](../frontend/src/main.tsx), [route selection](../frontend/src/app.tsx), and [feature registry](../frontend/src/lib/feature-registry.ts). Feature controllers and views live under `frontend/src/features/`. |
| Web server | [serve.mjs](../frontend/serve.mjs) serves the SPA, forwards API/confirmation traffic, and checks the auth session before serving member pages. |
| API | [FastAPI app](../backend/buildgen_api/api.py) exposes account, project, brief, candidate and revision routes. See [authentication](features/authentication.md) and [projects and revisions](features/projects-revisions.md) for feature ownership. |
| Data | PostgreSQL holds accounts, projects, confirmed briefs, plans, immutable candidate sources and revision snapshots. A [migration runner](../backend/migrations/apply.sql) applies schema changes before the API starts. The API uses a limited role. |
| Verification | [Test guide](../tests/README.md) covers the PostgreSQL-backed auth flow and the fail-closed API without a database. Frontend feature-browser tests can still use an isolated session fixture. |

Studio links to [Requirements](features/F02-requirements.md) and [Saved plans](features/projects-revisions.md). Both use the owner-scoped project API for immutable confirmed briefs. Requirements supports local review, same-tab draft recovery, confirmation and exact-version reopening. Saved plans edits and retains independent geometry snapshots. The sample project catalogue and Studio copilot use local prototype data. The [feature records](features/index.md) track which consumers use the canonical contract.

## Target boundaries

- Keep one standalone React frontend and one modular FastAPI application. Use `/api/v1` for new feature contracts. The existing `/api/auth/*` paths remain the browser's account interface.
- Organize frontend modules around feature entry points and backend modules around use cases. Routes handle transport and authorization, domain logic owns decisions, and persistence handles queries and transactions. Reuse the existing authentication and feature boundaries within their approved scope.
- PostgreSQL stores authentication records and is the target for application records. Private file artifacts use local file storage with an authorized application path. The [authentication record](features/authentication.md) identifies where the owner-led OTP work will attach.
- Keep one canonical plan schema and revision identity. Renderers and derived outputs consume the active draft or saved revision through the [plan and revision contract](progress/decisions/0001-plan-revision-contract.md).

## Ownership and testing

| Concern | Owner |
| --- | --- |
| Confirmed brief and design preferences | F02. Generation and validation consume the brief contract. |
| Plan identities, revision history, authorization, and conflict handling | Projects and revisions. The editor and adoption workflows use its save contract. |
| Metric geometry and element identity | Shared plan contract. Establish coordinates, units, and tolerances before adding another representation. |
| Geometry and brief checks | F03. Generation, repair and comparison consume these checks. |
| Editable canvas and temporary interaction state | F05. Other views consume its active plan identity and data, independent of its internal view state. |
| 3D, measurements, regulatory results and outputs | F06–F09 and costing own their derivations and consume plan data through public contracts. |

Keep repeated business rules in the owning module. A shared module needs a clearly shared responsibility. Use a narrow provider boundary for retrieval and prompted generation. Keep conversion at the boundaries between schema, database, and renderers, with shared fixtures where two runtimes implement the same contract. Reuse a table or public query for a derived view when its scope requires no stored record.

For each vertical slice, verify a feature-specific rule, relevant HTTP/storage behavior, and a user-visible result. Write migrations for persisted changes and use test data to verify constraints, ownership, and behavior against existing records. See the [test guide](../tests/README.md) for the current commands. The end-to-end FYP-I milestone proves confirm → generate/retrieve → validate → adopt → edit → save → reopen, with 2D, 3D, and measurements identifying the same plan revision.

## F01 generation path

Studio's Generate floor plan action enters Saved plans. The F01 controller requests a source against an exact confirmed brief and expected head through Express and FastAPI. The use case resolves scoped data through the project/revision store, invokes one interchangeable provider attempt and adapts rectangular output. The authored catalogue serves as the compatibility-gated fallback. PostgreSQL holds immutable candidate sources and optional links on saved revisions. Adoption stays in the editor until the designer saves through the existing revision route. [F01 handoff](features/F01-generation.md)
