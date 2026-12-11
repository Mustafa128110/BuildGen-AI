# BuildGen architecture

## Current checkout

This baseline describes the local FastAPI working tree, which includes changes beyond Git commit `061a215`. Use a verified commit or tag when citing the architecture in an evaluation deliverable.

| Layer | Entry point and role |
| --- | --- |
| Browser | [React entry](../frontend/src/main.tsx), [route selection](../frontend/src/app.tsx), and [feature registry](../frontend/src/lib/feature-registry.ts). Feature controllers and views live under `frontend/src/features/`. |
| Web server | [serve.mjs](../frontend/serve.mjs) serves the SPA, forwards API/confirmation traffic, and checks the auth session before serving member pages. |
| API | [FastAPI app](../backend/buildgen_api/api.py) exposes password registration, login, session validation and logout. The [auth handoff](features/authentication.md) maps transport, business logic and persistence. |
| Data | The Compose database holds accounts and sessions. A [migration runner](../backend/migrations/apply.sql) applies schema changes before the API starts. The API uses a limited role. Project and geometry storage are pending. |
| Verification | [Test guide](../tests/README.md) covers the PostgreSQL-backed auth flow and the fail-closed API without a database. Frontend feature-browser tests can still use an isolated session fixture. |

Projects and requirements currently use local React state. The active Studio route uses its own controller and SVG-based presentation, with simulated copilot behavior. The separate drafting components are candidate reuse points. The [feature records](features/index.md) distinguish the reachable UI from supporting code and planned behavior.

## Target boundaries

- Keep one standalone React frontend and one modular FastAPI application. Use `/api/v1` for new feature contracts. The existing `/api/auth/*` paths remain the browser's account interface.
- Organize frontend modules around feature entry points and backend modules around use cases. Routes handle transport and authorization, domain logic owns decisions, and persistence handles queries and transactions. Reuse the existing authentication and feature boundaries within their approved scope.
- PostgreSQL stores authentication records and is the target for application records. Private file artifacts use local file storage with an authorized application path. The [authentication record](features/authentication.md) identifies where the owner-led OTP work will attach.
- Keep one canonical plan schema and revision identity. Renderers and derived outputs consume the active draft or saved revision through a contract. See the [plan/revision decision](progress/decisions/0001-plan-revision-contract.md) for what still needs agreement.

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
