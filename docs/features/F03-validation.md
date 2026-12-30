
# F03 · Automatic floor plan validation

**Milestone** FYP-I core

**Status** Implemented in Saved plans at `/plans`. See the verification record below.

## Baseline and requirements

`feature/f03-floor-plan-validation` starts at `faeb7ca334b8fa63b388af66edc2e545d4702ff5` (F01), which contains `ed709afba848d93b90e439acc8527144adb03943` (F02). Local and remote `origin/dev` matched `be4fa41f896fdfda7a5e47ae64f2f9de58ef8a5d`, which contains F02. F01 was pushed to the remote feature branch at `faeb7ca` and had no pull request ref on GitHub when checked. The commit is outside the ancestry of `dev`. The clean linked checkout was used for F03. Local edits to `AGENTS.md` and the feature handoff template in the F02 checkout were left in place.

The approved F03 prompt and BuildGen SRS §4.9, UC09 and FR-F3-01–04 define the checks. The approved UC09 interpretation uses automatic checks, inline findings and recomputation against the exact saved revision and brief. It supersedes the SRS flow's explicit validation action, highlighting and stored result expectation for this slice. Bounded repair, building-rule compliance, accessibility, egress and Studio canvas integration are separate scope.

## Code map

| Entry point | Responsibility |
| --- | --- |
| [Saved plans editor](../../frontend/src/features/plan-revisions/plan-editor.tsx) and [candidate review](../../frontend/src/features/plan-revisions/generation/candidate-review.tsx) | Derive subject and effective brief for working/saved, candidate and comparison previews. Keep adoption acknowledgement and existing provenance and editing controls. |
| [Validation hook](../../frontend/src/features/plan-revisions/validation.ts), [request controller](../../frontend/src/features/plan-revisions/validation-request.ts) and [inline findings](../../frontend/src/features/plan-revisions/validation-findings.tsx) | Capture and identify the current snapshot, debounce drafts, reject stale or mismatched responses, retry the same snapshot and render findings within each preview. |
| [Plan router](../../backend/buildgen_api/revision_routes.py) and [snapshot resolver](../../backend/buildgen_api/validation_snapshots.py) | Reuse owner session, scoped stores, exact brief reads, request guards and private responses. Resolve authorized inputs, then compute outside the read scope. |
| [Canonical geometry](../../backend/buildgen_api/plan_geometry.py), [F03 evaluation](../../backend/buildgen_api/floor_plan_validation.py), [geometry evidence](../../backend/buildgen_api/validation_geometry.py) and [report DTOs](../../backend/buildgen_api/validation_contracts.py) | Parse canonical shape, evaluate brief and geometry findings, and issue a versioned report with its fingerprint. |
| [Catalogue gate](../../backend/buildgen_api/generation_catalogue.py) and [F01 adapter](../../backend/buildgen_api/generation_geometry.py) | Reuse F03 measures and relationship evidence while keeping exact eligibility, assignment, ranking and immutable compatibility data in F01. |

## Rules

Canonical v1 uses local millimetres. The plot, authored rooms and walls use integer coordinates and axis-aligned edges. Authored rings are simple, counterclockwise and implicitly closed. Imported room and entrance footprints and the optional interior boundary use closed GeoJSON polygon or multipolygon rings and may include fractional coordinates and diagonal edges. Structural rejection returns `422` with readable issue paths or affected IDs, a structural check ID and fail outcome. A malformed submission has no completed report.

| Check | Evaluation |
| --- | --- |
| `GEO.SCHEMA`, `GEO.RING`, `GEO.OPENING_HOST` | Canonical parser establishes which structure can be evaluated. Ring findings describe authored rings and imported footprints according to their respective contracts. A plan with no openings has an inapplicable host check. |
| `GEO.RECTILINEAR` | Check the exterior and hole rings of every imported footprint, including multipart rooms, entrances and the optional interior boundary. An edge that changes both X and Y fails, and the report names affected zones by ID. Fractional axis-aligned edges pass. The parser already enforces axis alignment for authored geometry. This finding is advisory for geometry accepted by the schema. |
| `GEO.PLOT_CONTAINMENT`, `GEO.ROOM_OVERLAP` | Full polygon coverage includes boundary contact. Compare room pairs by positive intersection area, including containment. A shared edge or corner has zero area. |
| `BRIEF.PLOT_DIMENSIONS`, `BRIEF.ROOM_COUNT` | Compare plot X/Y extents exactly, including concave plots. Room counts meet type minima and permit extras. Empty plans still report shortages. |
| `BRIEF.ROOM_INSTANCE` | Use the exact-brief F01 source mapping after verifying IDs, types and one-to-one assignment. Manual plans and different brief versions resolve only a unique brief instance and unique geometry zone of the same type. Report ambiguity independently of count. |
| `BRIEF.WIDTH`, `BRIEF.DEPTH`, `BRIEF.AREA` | Compare inclusive min/max bounds using zone X/Y extents and polygon area in mm². An absent endpoint is unbounded. An entirely unspecified measure is excluded from totals. |
| `BRIEF.SHARED_WALL`, `BRIEF.DIRECT_DOOR` | Keep exact brief pair IDs and mandatory/preferred strength. Require a positive-length common boundary and overlapping explicit wall centreline for shared wall. Direct door also requires a hosted zero-sill door with its full span on the common boundary, measured from the directed host start. A missing boundary fails for resolved non-overlapping zones. Overlap, assignment ambiguity and missing modeled evidence are unknown. |
| `GEO.ROOM_CONNECTIVITY` | Pass when modeled doors connect all required rooms, including through other zones. Fail when possible boundary paths cannot connect the resolved rooms. Unresolved rooms, relevant overlaps or possible paths without enough door evidence are unknown. Fewer than two required rooms is inapplicable. |
| `BRIEF.STATUS` | Unsupported or malformed linked brief produces a readable unknown. Available geometry findings still run. Legacy payloads retain plot dimensions and counts, and instance-specific findings are unknown with structured-copy guidance. |

The report counts only applicable outcomes. Design failures and unknowns remain advisory, including mandatory relationships. Catalogue eligibility continues to require its exact plot and room mix, matched bounds, and positive modeled evidence for mandatory pairs.

## Private API and lifecycle

All paths start at `/api/v1/plans/{planId}`.

| Method and suffix | Subject |
| --- | --- |
| `GET /candidates/{candidateId}/validation` | Exact immutable source geometry and its linked brief. |
| `GET /revisions/{revisionId}/validation` | Exact saved geometry and its linked brief. Uses linked candidate mapping when applicable. |
| `POST /validation` | Complete `geometry`, exact `briefVersionId`, UUID `draftToken`, and optional nullable `baseRevisionId` and `candidateId`. Base and source must belong to the authorized plan. The base may be stale. |

Reports include `reportSchemaVersion: 1`, `validatorVersion: "1.0.1"`, project, plan and brief IDs, brief schema/status, discriminated subject, `sha256:` fingerprint of canonical JSON and outcome totals. Each finding carries a check ID, stable subject key, applicability, outcome, reason, readable message and geometry IDs. Relevant brief room IDs, strength, measures, units, thresholds and supporting evidence IDs are separate fields. Brief-only findings can have no geometry ID.

Reads use session authorization and private no-store responses. Draft POST uses existing origin and JSON guards with the 524,288-byte save limit. Missing and foreign report resources use the same scoped `404`. Validation never selects a newer brief. Draft, candidate, head and comparison identities are independent. Changing the geometry or effective subject hides earlier findings during the same render. The controller cancels superseded work and checks subject, scope, brief and generation before displaying a response. Retry reuses the captured snapshot.

## UI preservation and storage

UI-1 replaces candidate placeholders with current findings. UI-2 uses the existing warning placement under working and saved previews. UI-3 adds the exact linked report under the existing comparison preview. UI-4 uses inline checking, readable errors and **Retry validation**. These changes reuse current layout, typography, list and details patterns. The JSX baseline update is limited to Saved plans.

Adoption still requires acknowledgement and the existing replacement and latest-head guards. Edits, replacement attempts, recovery and latest-head comparison reset candidate acknowledgement. The browser adoption guard rejects structurally unusable geometry immediately, including fields the canonical parser forbids. The save API independently rejects malformed geometry. Temporary validation errors leave the save workflow available. Successful revision writes use the submitted expected base, exact brief, full geometry and optional source. A stale save remains a transactional `409 stale_revision` and preserves local work.

Reports use existing `plans`, `plan_revisions`, `brief_versions` and `floor_plan_candidates` records. No migration, report rows or persisted run history are needed. The revision transaction appends geometry and updates the head as before. Revision warning fields project the compatible subset of F03 findings after the transaction closes. New F01 sources project compatible warnings, and existing immutable source findings and provenance reopen unchanged. Dedicated report requests recompute against the current validator version independently of revision writes.

## Acceptance and verification

### Imported geometry regression

The ResPlan integration added valid footprints with diagonal edges while F03 still reported axis alignment unconditionally. Validator 1.0.1 separates schema and footprint validity from rectilinearity. It checks the imported rings as supplied. The worker, canonical representation, revision persistence and compatibility warnings use their existing paths. The validation sequence and diagram context still apply.

The [unit regression](../../tests/validation/unit/test_floor_plan_validation.py) covers angled exteriors, holes, a later multipolygon part, an entrance, the interior boundary and fractional axis-aligned edges. The [PostgreSQL regression](../../tests/validation/postgres/reports.test.mjs) checks the advisory result on a draft, saves the exact geometry, and confirms the same finding and fingerprint after reopen.

Verified on `feature/f03-rectilinearity-fix` from `dev` at `88db775`. `npm run test:f03` passed all 13 cases, `npm run test:f01` passed all 15, and `npm run test:geometry` passed all 7. With the disposable F03 Compose stack below, `npm run test:f03-postgres` passed all 4 cases and `npm run test:f03-browser` passed all 3. The regression uses authored geometry and the browser suite uses fixture generation.

### Original acceptance

[Fixture A](../../frontend/src/features/plan-revisions/data/two-room-plan.json) and [authored V1](../../tests/validation/fixtures/v1.json) use the 10,000 × 8,000 mm plot and exact living measurements. V2 raises kitchen minimum width from 3,500 to 3,501 mm. The deterministic F01 courtyard fixture drives the browser candidate lifecycle. Test accounts and IDs come from the disposable PostgreSQL stack.

| Acceptance | Evidence |
| --- | --- |
| F03-AT01–AT07 | [Rule and parser unit tests](../../tests/validation/unit/test_floor_plan_validation.py) exercise exact evidence, malformed variants, boundary contact, overlap and notch coverage, bounds, indirect paths, repeated room bindings and advisory shortages. |
| F03-AT01, AT02, AT04, AT07–AT09 | [FastAPI and PostgreSQL suite](../../tests/validation/postgres/reports.test.mjs) checks the private report contract, rejected writes, saveable shortages, named scoped mappings, historical V1/V2, legacy and unsupported briefs, authorization, no-write computation, and a competing save race. |
| F03-AT10 | [Controller tests](../../tests/validation/unit/controller.test.mjs) and [Chrome tests](../../tests/validation/postgres/browser.test.mjs) exercise late success/error, brief switching and retry of the exact draft request. The browser delays delivery of real report responses and forces a 503 for retry coverage. |
| F03-AT11 | [Chrome lifecycle case](../../tests/validation/postgres/browser.test.mjs) goes through candidate generation, editing, acknowledgement, adoption, save, refresh and comparison. A direct PostgreSQL query checks the edited geometry, source geometry, exact brief and provenance. |

Verification used Node 24.15.0, the existing backend virtual environment via `BUILDGEN_PYTHON`, Chrome with `CHROME_NO_SANDBOX=1`, and PostgreSQL 18.7 on disposable Compose project `buildgen-f03-test` at `http://localhost:3101`.

| Command | Observed result |
| --- | --- |
| `npm run test:f03` | 8 server rule tests, 2 request-controller unit tests and 1 canonical adoption guard test passed. [Log](../../tests/artifacts/validation/unit.log) |
| `npm test` | Passed the default suites, production build, platform boundaries and approved markup checks, HTTP and browser regressions. [Log](../../tests/artifacts/validation/npm-test.log) |
| `npm run lint` | Passed. [Log](../../tests/artifacts/validation/lint.log) |
| `docker compose -p buildgen-f03-test -f compose.yaml -f tests/validation/postgres/compose.test.yaml up --build -d --wait` | Built updated API and web images, ran migrations, and started healthy disposable services. [Log](../../tests/artifacts/validation/compose.log) |
| `npm run test:f03-postgres` | 3 cases passed against the isolated FastAPI and PostgreSQL stack. [Log](../../tests/artifacts/validation/f03-postgres.log) |
| `npm run test:f03-browser` | 2 cases passed. Chrome verified late responses, retry, preservation of a successful save after a failed report request, and candidate-to-history lifecycle. [Log](../../tests/artifacts/validation/f03-browser.log) |
| `npm run test:geometry-postgres` | 4 cases passed, including competing saves and a two-tab stale draft. [Log](../../tests/artifacts/validation/geometry-postgres.log) |
| `npm run test:f01` and `npm run test:f01-ui` | 7 server cases and 1 browser review case passed. [Server log](../../tests/artifacts/validation/f01-unit.log) · [Browser log](../../tests/artifacts/validation/f01-ui.log) |
| `npm run test:f01-postgres` and `npm run test:f01-browser` | 1 API case and 1 Chrome case passed in each mode. Recreated the API with `BUILDGEN_F03_GENERATION_MODE=off` and ran with `BUILDGEN_F01_EXPECT_METHOD=retrieved` for the catalogue pass. [Fixture API](../../tests/artifacts/validation/f01-postgres.log) · [Fixture browser](../../tests/artifacts/validation/f01-browser.log) · [Catalogue API](../../tests/artifacts/validation/f01-postgres-retrieval.log) · [Catalogue browser](../../tests/artifacts/validation/f01-browser-retrieval.log) |
| `npm run test:f02-browser` | 3 cases passed through the real proxy, FastAPI and PostgreSQL. [Log](../../tests/artifacts/validation/f02-browser.log) |
| `docker compose -p buildgen-f03-test -f compose.yaml -f tests/validation/postgres/compose.test.yaml down -v` | Removed the disposable services, network and `buildgen-f03-test-pgdata` volume. [Log](../../tests/artifacts/validation/cleanup.log) |

Desktop and mobile checks used 1440×1000 and 390×844. [Desktop](../../tests/artifacts/validation/edited-review-desktop.png) · [Mobile](../../tests/artifacts/validation/edited-review-mobile.png)

The [reproduction commands](../../tests/README.md#f03-validation-acceptance) use fixture generation and the checked-in catalogue. Live model calls and browser engines other than Chrome were outside this verification. No owner decision is required for the approved UC09 differences above. Verification is local to `feature/f03-floor-plan-validation` at the baseline named above. Logs and screenshots are Git-ignored.

## Approved diagram scope

| Action | Context | Reason |
| --- | --- | --- |
| Create | [Validate plan snapshot](../diagrams/context/sequences/validate-plan-snapshot.md) | Authorized resolution, computation, rendering and late responses. |
| Update | [Candidate review](../diagrams/context/states/candidate-review.md) | Edited copy identity, acknowledgement and adoption. |
| Update | [Plan draft](../diagrams/context/states/plan-draft.md) | Working, saved and comparison identities and stale recovery. |
| Update | [Brief to adopted plan](../diagrams/context/activities/brief-to-adopted-plan.md) | Automatic validation in the verified adoption workflow. |
| Update | [Diagram index](../diagrams/index.md) | Register validation sequence context. |
