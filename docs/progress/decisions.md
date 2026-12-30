# Architecture decisions

Record the decision, its status, and the reason in one or two sentences. Link a separate decision record only when it needs contract details or alternatives.

| Status | Decision and reason |
| --- | --- |
| In use | Standalone React served through Express and a separate FastAPI service. The same-origin proxy keeps browser session and API routing in one place. |
| In use | Organize code around feature boundaries. Share genuine rules through the owning module and keep cross-feature calls at public contracts to avoid competing implementations. |
| In use | Keep source explanations and shared fixes in the [maintenance record](maintenance.md) and feature handoffs. A later chat can trace decisions from Markdown and code paths. |
| In use | [Canonical metric geometry and immutable revisions](decisions/0001-plan-revision-contract.md). Geometry uses local millimetres and stable IDs. Authored coordinates are integers and imported footprints may contain fractional coordinates. A transactional head pointer prevents stale saves from overwriting approved history. |
| In use | Use [Docker Compose](../../compose.yaml) to run web, API, and PostgreSQL separately. The database volume persists independently of app images. |
| In use | Use [PostgreSQL-backed opaque sessions](../features/authentication.md). A server-side session can expire or be revoked immediately; the browser holds a random token and the database holds only its digest. |
| In use | Apply [versioned migrations](../../backend/migrations/apply.sql) with an administrator service before starting FastAPI. The runtime role can operate on its tables without schema management privileges. |
| In use | [Normalize and constrain registration identities](../features/authentication.md#changes-delivered) in FastAPI and enforce uniqueness in PostgreSQL. Field-specific duplicate responses help users recover. Legacy email-only accounts keep their sign-in path. |
| In use | Keep F01 candidate sources immutable and optionally reference them from revisions under the same plan, project and brief. Recover unsaved review and adopted copies in the account's plan tab and reauthorize their source on reload. Keep the original request base independently of the explicitly reviewed save base. [F01 handoff](../features/F01-generation.md) |
| In use | Recompute versioned F03 reports from authorized geometry, exact brief and source records. Editable subjects use a draft token and the server fingerprints the evaluated geometry. Read-only validation needs no report rows or revision transaction changes. [F03 rules and lifecycle](../features/F03-validation.md) |
| In use | Studio uses the canonical Saved plans SVG and shares validation and the revision client. The gesture preview stays local, and each committed snapshot supplies one identity to validation, history and later consumers. [F05 handoff](../features/F05-editor.md) |
| In use | F06 derives its scene from the committed Studio snapshot under the [canonical plan and revision contract](decisions/0001-plan-revision-contract.md). Keeping the camera and scene in the browser ties rendered geometry to the same revision or draft identity without expanding the storage contract. [F06 handoff](../features/F06-visualization.md) |
