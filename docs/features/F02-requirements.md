# F02 · Custom design requirements

**Milestone:** FYP-I core  
**Status:** Implemented on `feature/f02-design-requirements` from `origin/dev` at `b4a1a2b`. Verification references below use the local working tree.

## Start here

Open **Brief & Specs** in Studio or **Brief & Requirements** in a persisted project in Saved plans. Studio opens the owned-project chooser. The empty chooser links to existing project creation in Saved plans. Project and brief IDs are server-issued UUIDs. The prototype catalogue still uses sample identifiers.

A fresh editor starts blank. **Review brief** validates and opens a read-only summary locally. **Back to editing** returns to the same draft. **Confirm version** is the write action. It displays the returned immutable version ID and timestamp. Open an exact version from the selector or a Saved plans link. **Revise this brief** copies the version and preserves its room IDs. Cancel returns to the source version. After refresh, eligible recovery data appears as **Unconfirmed draft** and resumes in editing. Confirming or discarding removes the record.

## Code map and UI

| Entry point | Responsibility |
| --- | --- |
| [Requirements page](../../frontend/src/features/requirements/requirements-page.tsx) and [room and relationship cards](../../frontend/src/features/requirements/requirements-fields.tsx) | Render editable and read-only views, pending states, field messages and keyboard focus. |
| [Controller](../../frontend/src/features/requirements/use-requirements.ts), [draft rules](../../frontend/src/features/requirements/model/draft.ts) and [recovery](../../frontend/src/features/requirements/model/recovery.ts) | Coordinate view transitions, local recovery, confirmation operations, stable IDs, counts and exact conversion. |
| [Public project client](../../frontend/src/features/plan-revisions/client.ts) and [browser contract](../../frontend/src/shared/contracts/brief.ts) | Load projects, confirm payloads and read by exact version ID. Validate brief responses and expose the same structured-brief loader for F01 and F03. |
| [Saved plans](../../frontend/src/features/plan-revisions/page.tsx) and [PlanEditor](../../frontend/src/features/plan-revisions/plan-editor.tsx) | Link the project and selected brief into the shared editor. Default to the brief linked from the saved head and use an explicitly chosen brief on a later save. |
| [FastAPI routes](../../backend/buildgen_api/revision_routes.py), [canonical validation](../../backend/buildgen_api/brief_contracts.py) and [revision store](../../backend/buildgen_api/revision_store.py) | Resolve the session and mutation origin, validate input, scope project reads, and append or replay a confirmation transaction. |

The approved editor retains the wrapping header, Projects and Back to Studio links, centered four cards, cream surfaces, editorial typography, blue primary action, responsive relationship cards and horizontally scrolling room table. The approved additions cover project and version status, name, raw metric inputs, instance counts, expandable bounds, relationship editing, confirmation and recovery. The notes textarea replaces the simulated interpretation action. Text inputs with numeric or decimal input hints retain invalid raw keystrokes for field feedback. The static hash baseline is unchanged. Only the Requirements JSX entry and its additional presentation file were refreshed.

## Contracts and PostgreSQL

The optional **Entrance opens into** field stores `entranceRoomId` on the confirmed brief. It refers to one of that version's room IDs. Both review and the API validate the reference, and removing the referenced room clears the selection. Older versions can omit the field. [F01 converts the selection into a model entrance request](F01-generation.md#local-resplan-provider).

- `POST /api/v1/projects/{projectId}/brief-versions` accepts the [schema 1 payload](../../tests/requirements/fixtures/canonical.json) plus a `confirmationId` UUID. Required fields include the name, plot dimensions, rooms and a relationships array. Missing optional bounds are omitted. Lengths are positive integer mm, area bounds are positive integer mm², and room bounds fit in the JavaScript safe integer range. Plot dimensions use 1–1,000,000 mm. Area entry supports up to six decimal places in m². Room counts come from the instances and set minimum counts. Fit and total area checks belong to downstream work.
- Each instance has one brief-local ID and a supported room type. Each unordered pair has one direct-door or shared-wall rule and one mandatory or preferred strength. Shared wall allows a door. Preferred rules may contribute to ranking or feedback in a future consumer. A room removal lists attached rules before removing them together.
- First confirmation returns `201`. The same scoped operation and canonical payload return the original version with `200`. A changed payload with that operation returns `409 confirmation_conflict`. `401` requires sign-in, `403` rejects the mutation origin, `404` covers foreign and missing resources, `422 invalid_input` carries field paths, and `503 storage_unavailable` supports retry. Invalid JSON returns `400`. The client reports unreadable successes and holds the operation for a retry after an ambiguous result.
- `GET /api/v1/projects/{projectId}/brief-versions/{versionId}` returns the exact row under the same project-owner check. The structured loader rejects legacy, malformed, unsupported and mismatched responses. Its deterministic consumers request the exact brief ID. The F03 test supplies geometry identity separately. Geometry and measurement comparison remain with F03 and F07. The confirmed brief stores requested constraints independently of plan snapshots.
- [Migration 0004](../../backend/migrations/0004_brief_confirmation.sql) adds nullable `confirmation_id` and a unique constraint on `(project_id, confirmation_id)`. The existing JSONB, stored IDs and timestamps, composite revision foreign keys and append-only runtime grants remain. SQL conflict handling supports concurrent retries without updating any confirmed row. Review and tab recovery create no PostgreSQL rows.
- Existing [legacy briefs](../../tests/requirements/fixtures/legacy.json) have no schema version. The original API input remains accepted for prior callers. Legacy versions retain their text, repeated room types, counts and linked revisions. The UI labels them **Legacy brief** and can revise a copy into schema 1. An unsupported legacy type must be changed or removed before confirmation. Legacy stays usable for plan saves. Schema 1 is required for the full F01/F03 brief contract.
- Recovery is best-effort `sessionStorage` in the tab, keyed by authenticated account and project. It preserves raw input, room and relationship IDs, source version and the pending confirmation operation when needed. The editor has a working in-memory draft when storage is disabled. Browser-provided tab cloning and crash restoration are outside the verified recovery cases.

## Scope decisions and source gaps

The approved feature chat supplies the workflow and [diagram scope](#approved-diagram-scope). The attached proposal describes capturing plot dimensions, room types and counts, required dimensions and adjacency preferences. The checkout had a seeded form and simulated alerts, plus a separate minimal confirmation form in Saved plans. F02 replaces those with the authorized, explicit workflow above. The proposal's research plan describes a 1.5B pilot with conditional 7B. The approved F01 training target is **7B**. F02 verification uses deterministic authored fixtures independent of models, datasets and sample rule packs.

## Acceptance and evidence

See the [reproduction procedure](../../tests/README.md#f02-brief-acceptance). The isolated Compose project `buildgen-geometry-test` used PostgreSQL 18.7 and loopback port 3101. The legacy fixture and linked revision were inserted with migrations 1–3 before startup applied version 4. Generated IDs were captured from PostgreSQL or HTTP responses. Chrome evidence records the workflow against the same disposable Compose stack.


| Acceptance | Evidence |
| --- | --- |
| F02-01 and F02-03 | Blank editor, count and instance labels, range/type/bound errors with focus, equal and one-sided bounds, and zero rows written by invalid HTTP requests. |
| F02-02 | Shared decimal cases passed in TypeScript and through the API. Chrome review and reopen showed 10.001 metres and 12.345678 m². PostgreSQL returned 10,001 mm and 12,345,678 mm². |
| F02-04 | Duplicate and competing pairs, self-links and missing endpoints rejected. The room removal prompt listed affected relationships. Removing the first bedroom preserved the second room's identity and surviving relationship. |
| F02-05 | Studio chooser, existing project-creation link, Saved plans entry, review/back/edit, one explicit write, refresh and exact reopening. |
| F02-06 and F02-07 | Actionable 401, 503, malformed-response and dropped-response scenarios. The lost-response retry used the same UUID after refresh and yielded one version. HTTP verified origin, owner and wrong-project revision checks, and rejected malformed JSON. |
| F02-08 | Version and revision links stayed independent through V1/R1 and V2/R2. The existing two-tab geometry test verified manual stale-save recovery. PostgreSQL denied runtime UPDATE and DELETE on brief rows. |
| F02-09 | New and revised drafts resume in editing and preserve raw values and identities. Tests exercised project/account isolation, new-tab isolation, discard, success cleanup, malformed recovery and disabled storage. |
| F02-10 | Pre-migration legacy payload and linked geometry reopened unchanged after migration 0004. Original repeated-room warnings and saved head persisted after appending a structured copy. |
| F02-11 | Both consumer stubs fetched the same authorized V1 after V2, with independent F03 geometry identity. Foreign, malformed, missing, unsupported and unavailable inputs failed explicitly. |
| F02-12 | Static hashes, approved JSX fingerprints, keyboard activation, focus, responsive scroll and wrapping header. Desktop and mobile screenshots were inspected. |

| Command | Result |
| --- | --- |
| `npm test` with `CHROME_NO_SANDBOX=1` | Passed, including `test:auth` and four prototype browser cases. [Log](../../tests/artifacts/requirements/npm-test.log) |
| `npm run lint` | Passed. [Log](../../tests/artifacts/requirements/lint.log) |
| `npm run test:f02` | Six feature cases passed. [Log](../../tests/artifacts/requirements/feature.log) |
| `docker compose -p buildgen-geometry-test -f compose.yaml -f .cache/geometry-test.yaml up --build -d --wait` | Built the React and FastAPI images and started the isolated stack after the legacy upgrade procedure. [Log](../../tests/artifacts/requirements/compose.log) |
| `npm run test:geometry-postgres` | Four cases passed, including two-tab stale recovery. [Log](../../tests/artifacts/requirements/geometry-postgres.log) |
| `npm run test:f02-postgres` | Four cases passed, including the pre-migration legacy record and shared exact decimal fixtures. [Log](../../tests/artifacts/requirements/f02-postgres.log) |
| `npm run test:f02-browser` | Three Chrome cases passed against the disposable stack. [Log](../../tests/artifacts/requirements/f02-browser.log) |
| `node tests/requirements/postgres/storage.mjs` | Runtime role mutations denied. Real test database outage returned 503 with zero writes. Retry after restart committed one version. [Log](../../tests/artifacts/requirements/storage.log) |

The disposable stack and test volume were removed after verification. [Cleanup log](../../tests/artifacts/requirements/cleanup.log)

Desktop and mobile evidence is local and Git-ignored. [Desktop 1440×1000](../../tests/artifacts/requirements/review-desktop-1440x1000.png) · [Mobile 390×844](../../tests/artifacts/requirements/review-mobile-390x844.png) · [Mobile table and relationships 390×844](../../tests/artifacts/requirements/review-mobile-rooms-390x844.png)

## Approved diagram scope

The feature chat approved these five Markdown context paths. The contexts cite the validation contract, API, migration, fixtures and evidence above.

| Action | Path | Reason |
| --- | --- | --- |
| Update | [docs/diagrams/context/activities/brief-to-adopted-plan.md](../diagrams/context/activities/brief-to-adopted-plan.md) | Record verified entry, review, confirmation and revision activities and label planned downstream stages. |
| Create | [docs/diagrams/context/sequences/confirm-brief.md](../diagrams/context/sequences/confirm-brief.md) | Show the owner-scoped write, retry outcomes and exact read across browser, FastAPI and PostgreSQL. |
| Update | [docs/diagrams/context/class.md](../diagrams/context/class.md) | Describe the structured and legacy brief payloads, room requirements, pair rules and revision references. |
| Update | [docs/diagrams/context/components/system.md](../diagrams/context/components/system.md) | Show Requirements and Saved plans sharing the project-scoped brief path. |
| Update | [docs/diagrams/index.md](../diagrams/index.md) | Register the confirmation sequence context. |

## Follow-up

F01 generation and F03/F07 geometry comparison remain separate feature work. F02 acceptance used deterministic consumer stubs. Browser evidence is from Chrome at the two specified viewport sizes. Browser-tab cloning and crash restoration were outside the tested recovery workflow.
