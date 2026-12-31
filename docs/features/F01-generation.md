# F01 · Natural-language floor plan generation

**Milestone:** FYP-I core  
**Status:** Implemented and verified through the deterministic FYP-I workflow on `feature/f01-floor-plan-generation`. The branch starts at `origin/dev` commit `be4fa41`, which contains F02 at `ed709af`.

## Start here and code map

| Entry point | Responsibility |
| --- | --- |
| [Studio Copilot](../../frontend/src/features/studio/studio-page.tsx) and [Saved plans](../../frontend/src/features/plan-revisions/page.tsx) | Desktop and mobile entry into the existing owned project and plan chooser. The original canvas, 3D controls and scripted chat remain the Sample Studio demo. |
| [PlanEditor](../../frontend/src/features/plan-revisions/plan-editor.tsx) and [candidate review](../../frontend/src/features/plan-revisions/generation/candidate-review.tsx) | Exact F02 version selection, review alongside working geometry, SVG previews, wall and opening controls, room-zone movement, acknowledgement, adoption and existing stale-save comparison. |
| [F01 controller](../../frontend/src/features/plan-revisions/generation/use-generation.ts), [recovery](../../frontend/src/features/plan-revisions/generation/recovery.ts) and [typed client](../../frontend/src/features/plan-revisions/generation/client.ts) | Track requests, ignore inactive results, guard replacement, recover working copies and decode scoped responses. |
| [Revision router](../../backend/buildgen_api/revision_routes.py), [F01 use case](../../backend/buildgen_api/generation.py) and [candidate store](../../backend/buildgen_api/generation_store.py) | Session and origin, scoped exact-version read and head preflight, provider/fallback selection, immutable insert and authorized reopen. |
| [Provider](../../backend/buildgen_api/generation_provider.py), [adapter](../../backend/buildgen_api/generation_geometry.py) and [catalogue gate](../../backend/buildgen_api/generation_catalogue.py) | Bounded prompt request, authored fixture, canonical rectangle conversion and exact eligibility with immutable source evidence. |
| [Revision store](../../backend/buildgen_api/revision_store.py) | Scope-check the optional source link and append the revision with a transactional head update. |

The approved changes extend the existing cream workspace, editorial headings, selectors, form styles and comparison controls. The new review panel stays separate until **Adopt as draft**, then **Save draft** persists a separate revision. Finish requirement edits in F02 with **Revise this brief**, **Review brief**, and **Confirm version** and select the version in Saved plans. Saved plans now opts into the shared editorial theme and uses a scoped stylesheet for the approved responsive layout. The baseline used editorial utility markup outside its required style scope. The existing static asset hash baseline is unchanged. JSX fingerprints cover the approved Studio changes and the Saved plans presentations.

Current candidate review findings and the geometry predicates used by catalogue eligibility are owned by [F03](F03-validation.md). Source checks and provenance remain immutable. Their compatibility warnings for new candidates are projected from F03 findings.

## Contracts and storage

- `POST /api/v1/plans/{id}/candidates` accepts UUID `requestId`, exact `briefVersionId` and nullable `baseRevisionId`. It returns `201` for a new immutable source and `200` for matching replay. `GET /api/v1/plans/{id}/candidates/{candidateId}` reauthorizes the same scope and reports the current head separately. A request-specific PostgreSQL advisory lock prevents concurrent execution of the same request, and a plan-scoped unique constraint prevents duplicate rows.
- Missing and foreign resources return the same 404. Unsupported, unreadable and legacy versions return explicit brief errors. Stale preflight, pending replay and changed replay inputs return separate 409 codes. Storage unavailability uses the existing 503 path. The UI uses a single final response and reports the actual provider or retrieval result when it arrives.
- The adapter accepts one version 1 JSON object with exact references, integer X/Y and positive width/depth. It uses the brief plot, room types and room IDs to build counterclockwise canonical rings. For example, `x=0,y=0,width=3200,depth=4000` becomes `[[0,0],[3200,0],[3200,4000],[0,4000]]`. It checks derived corners and leaves prompted walls and openings empty. Repeated room types use distinct instance IDs. Omitted rooms, overlap and out-of-plot zones can reach review as draft warnings. Dimensions, area, adjacency and connectivity remain unknown under F03 ownership. A geometry edit invalidates findings for changed zones on the editable copy. Original omission warnings and findings about unchanged zones retain their source evidence.
- The versioned [BuildGen catalogue](../../backend/buildgen_api/generation_data/catalogue-v1.json) requires exact plot, room mix, a bijective fit for inclusive bounds and evidence for every mandatory relationship. Preferred evidence wins and entry ID breaks ties. The authored release accepts up to eight zones per entry to bound exact matching. Catalogue walls and openings retain their original, validated IDs and hosted spans.
- [Migration 0005](../../backend/migrations/0005_floor_plan_candidates.sql) adds `buildgen_design.floor_plan_candidates` and the nullable `plan_revisions.candidate_id`. Composite foreign keys scope candidate plan, project, brief and original revision. The API role has SELECT and INSERT on sources. The existing head update privilege and immutable revision history continue. Source data stores method, mapping, check evidence, creation time and applicable fixture, model or catalogue provenance. Raw responses and credentials stay outside candidate records.
- Recovery uses session storage scoped to account and plan, plus an exclusive tab-wide Web Lock and a history-entry marker to stop a newly opened tab from resuming copied state. The API reauthorizes saved pointers. Recovery can restore edits and an adopted draft, or present a retry for an uncertain operation. Working copies remain in memory when storage is unavailable. Revision save uses the adopted brief and the explicitly reviewed save base. Recovery also checks the head in the reauthorized source response in case the plan loaded just before another save. A comparison made before adoption applies to that candidate and revision. An intervening save returns another conflict and preserves edits.

## Model and acceptance evidence

### Structured generation and optional chat

**Generate floor plan** in Studio opens **Saved plans** directly. Create or select an owned project and plan, enter the brief in Requirements, and choose **Review brief → Confirm version**. **Draft with chat** opens the optional assistant. **Open brief in Requirements** creates a project and uses the F02 account-and-project scoped tab recovery store to stage its suggestion. Choose **Resume draft** to edit it, then use the same review and confirmation. If chat or tab storage is unavailable, the structured route remains available through Saved plans.

Both routes converge in Saved plans. Select the exact confirmed brief and generate or retrieve a candidate. Review F03 findings, acknowledge them, adopt the candidate and save the draft explicitly. The chat UI only drafts requirements. The worker, provider configuration, candidate contract and immutable revision store keep their existing interfaces.

The [chat controller](../../frontend/src/features/studio/use-design-studio.ts) owns the assistant conversation and the explicit handoff. The [F02 draft entry](../../frontend/src/features/requirements/draft-handoff.ts) projects validated brief fields into the existing recovery shape without a confirmed version or pending confirmation operation. It uses the same storage, editor and confirmed version API as a manually entered brief. No database migration is required.

The authenticated `/api/v1/design-chat` route receives the recent conversation and any previous structured draft. Qwen2.5-7B-Instruct responds with a conversational reply and an optional brief, which FastAPI validates before returning. The chat response cannot generate geometry or save a revision by itself. No conversation table or database migration is needed. ResPlan inference uses its own provider and configuration.

Set `BUILDGEN_QWEN_CHAT_ENDPOINT` to the Qwen chat-completions URL and `BUILDGEN_QWEN_CHAT_TOKEN` if the endpoint requires it. For a remote HTTPS endpoint, `BUILDGEN_QWEN_LIVE_APPROVED=true` enables forwarding the user's design conversation. An explicitly configured loopback endpoint can use HTTP in a development runtime. Review the mock provider coverage in [test_design_chat.py](../../tests/generation/unit/test_design_chat.py).

The prior local smoke check used Qwen2.5-7B-Instruct Q4_K_M through llama.cpp on CPU. Qwen interpreted a follow-up as a 10 × 8 metre brief with two bedrooms, one bathroom and a kitchen. The trained ResPlan worker generated those four rooms and the preview saved and reopened the revision. Successful chat turns took about 79 and 83 seconds. This is historical evidence for the model services and temporary preview. The signed-in shared workflow is covered separately below. The Qwen weights and portable runtime are under ignored `local-artifacts/qwen-7b/`.

The owner approved these exact diagram context updates on `feature/f01-shared-review`: [components](../diagrams/context/components/system.md), [candidate request sequence](../diagrams/context/sequences/request-floor-plan-candidate.md), [brief confirmation sequence](../diagrams/context/sequences/confirm-brief.md), [brief-to-adoption activity](../diagrams/context/activities/brief-to-adopted-plan.md), [class](../diagrams/context/class.md), and [ERD](../diagrams/context/erd.md). They record optional chat, the shared workflow, ResPlan polygon shapes and the migration 0006 method constraint.

### Validation gate for candidate adoption

The Saved plans editor enables acknowledgement only when F03 has a completed report for the active candidate or edited copy. The generation controller binds acknowledgement to that exact report. Checking, unavailable and mismatched results keep the candidate in review. A retry evaluates the same captured snapshot, and a late response for an earlier snapshot cannot restore the controls. A completed report with advisory failures or unknown findings can still be acknowledged, adopted and saved through the existing revision flow.

The owner approved updating [the candidate-review state chart](../diagrams/context/states/candidate-review.md) for this fix. The [PostgreSQL browser test](../../tests/validation/postgres/browser.test.mjs) covers an unavailable report, retry, superseded geometry, and saving a candidate with an advisory failure.

Verification on `feature/f01-adoption-validation-gate` from `dev` at `c0d4467`: the new browser regression reproduced the enabled checkbox after HTTP 503 on the baseline and passed with the fix. `npm test`, `npm run lint`, `npm run test:f01`, `npm run test:f03`, `npm run test:f01-ui`, `npm run test:f03-browser` and `npm run test:f03-postgres` passed. `npm run test:f01-browser` passed in fixture and authored retrieval modes on disposable PostgreSQL.

`npm run test:geometry-postgres` initially passed seven of eight cases. The remaining Studio pan-position assertion also failed on the unchanged `dev` application. [The Studio timing fix](F06-visualization.md#pan-position-test-timing) resolved the test failure in PR #12.

Verification from `dev` at `88db775`: `npm test` passed. On the disposable PostgreSQL stack, `npm run test:f01-postgres` passed, `npm run test:f01-browser` passed both routes in fixture and retrieval modes, and `npm run test:f02-browser` and `npm run test:f03-browser` each passed three cases. The chat browser case stubs the assistant reply and runs the confirmed brief, generation, validation, acknowledgement, adoption and save through the running app. Live Qwen and ResPlan acceptance was outside this run.

### Local ResPlan provider

[The ResPlan adapter](../../backend/buildgen_api/resplan_layout.py) converts the confirmed brief to the single-storey `buildgen-layout-1.0` metric request. It uses the plot rectangle as the building envelope and retains exact room IDs. Two supplied bounds yield their midpoint. Otherwise, a dimension defaults to the plot dimension divided by the square root of the room count, with the supplied bound applied. The default area comes from the chosen dimensions. A brief with an entrance target adds a `front_door` footprint of up to 900 × 150 mm and a `direct` connection to that room. The original bounds and relationship strength remain in the brief for F03.

The worker uses the native model weights, training prior, entrance ranker, and native ranked renderer from the trusted 70/30 model archive. It takes JSON at `POST /v1/layouts`. The offline benchmark refinements and reference-based scoring do not run in the worker. F01 verifies the response schema, units, exact requested space IDs and types, and geometry before creating the candidate. It saves room polygons, entrance placements, and a distinct interior boundary. A candidate is labeled **ResPlan model layout**. F03 evaluates the saved shapes, and Studio draws and measures the same geometry. The renderer supplies empty wall and opening layers. An entrance footprint provides placement evidence for review.

[Migration 0006](../../backend/migrations/0006_resplan_candidate_method.sql) adds `resplan` to the candidate method constraint. Candidate ownership, revisions, and existing JSONB brief and geometry columns continue to use their existing rules. Older candidates and plans are readable.

From the repository root, start the worker with the model Python environment from the [application setup](../../README.md#run-the-trained-resplan-model).

```powershell
& tooling/.venv/Scripts/python.exe -B tooling/serve-resplan.py --bundle research/runs/buildgen-resplan-70-30-final-models.zip
```

Set these values in `backend/.env.local` for a native API process. The setting for Compose belongs in the project environment used by Compose.

```dotenv
BUILDGEN_GENERATION_MODE=resplan
BUILDGEN_RESPLAN_ENDPOINT=http://127.0.0.1:8765/v1/layouts
BUILDGEN_RESPLAN_SERVING_RELEASE=resplan-70-30-native-ranked
```

The API and worker must be able to reach each other. For a container connecting to a host worker, use `host.docker.internal` and a reachable bind address with the same `BUILDGEN_RESPLAN_TOKEN` in both processes. The worker binds to loopback by default. Remote endpoints use HTTPS. Start the API after the regular migrations and choose a confirmed brief in **Saved plans → Generate layout**.

The [trained-worker smoke test](../../tests/generation/resplan-smoke.py) exercises F01 over HTTP and decodes the result with the canonical saved-plan contract.

```powershell
& backend/.venv/Scripts/python.exe -B tests/generation/resplan-smoke.py --model-python tooling/.venv/Scripts/python.exe --bundle research/runs/buildgen-resplan-70-30-final-models.zip
```

The trained-worker smoke test passed with three requested rooms, both with and without an entrance. The canonical geometry round-tripped 104 archived ResPlan outputs and 104 archived room-refit outputs. Four repaired interior boundaries contained line remnants alongside polygonal surfaces. The adapter retains the surfaces. `npm run test:f01`, `npm run test:f03`, `npm run test:geometry`, and `npm run test:f01-ui` passed. The Chrome suite included polygon review and adoption against a candidate fixture. Live PostgreSQL migration and persistence were unavailable in this checkout.

The prompted adapter targets the official [Qwen checkpoint and tokenizer snapshot](https://huggingface.co/Qwen/Qwen2.5-7B-Instruct/tree/a09a35458c702b33eeacc393d103063234e8bc28) under Apache 2.0. The approved deterministic trial used the local HTTP stub. Live inference remains disabled pending compute or endpoint access, credentials, cost, serving release, quantization and hosted brief terms. The loopback provider records its own serving identity and makes no hosted inference calls.

The final runs used Windows, Docker Engine 29.10.1, Compose, PostgreSQL `18.7-bookworm`, Node 24.15, Python 3.13 and Chrome. The fixture, retrieval and loopback modes ran on `buildgen-f01-test` through port 3101, with loopback stub controls on 3102. The auth, F02 and revision regressions ran on `buildgen-geometry-test` through port 3103. The latter stack applied migrations 1–3 and seeded an F02 legacy brief and linked revision before applying migrations 0004 and 0005. Both stacks used distinct disposable volumes and `buildgen_app` for runtime access. The host standalone suites used the existing backend virtual environment through `BUILDGEN_PYTHON`, host loopback access and `CHROME_NO_SANDBOX=1`.

| Command | Observed result |
| --- | --- |
| `docker compose -p buildgen-f01-test -f compose.yaml -f .cache/f01-test.yaml up --build -d --wait` | Passed. Web, API, migration and PostgreSQL services started. [Build and startup](../../tests/artifacts/generation/compose-fixture.log) |
| `docker compose -p buildgen-f01-test -f compose.yaml -f .cache/f01-test.yaml -f .cache/f01-retrieval.yaml up -d --wait` | Passed. The override sets `BUILDGEN_GENERATION_MODE=off`. [Retrieval startup](../../tests/artifacts/generation/compose-retrieval.log) |
| `docker compose -p buildgen-f01-test -f compose.yaml -f .cache/f01-test.yaml -f tests/generation/postgres/compose.loopback.yaml up --build -d --wait` | Passed. The API and provider stub shared loopback. [Transport startup](../../tests/artifacts/generation/compose-loopback.log) |
| `npm run test:f01`, `npm run test:f01-ui` | Seven Python cases and one Chrome fixture case passed. [Unit](../../tests/artifacts/generation/test-f01.log) · [Chrome](../../tests/artifacts/generation/test-f01-ui.log) |
| `npm run test:f01-postgres` | Passed in fixture and retrieval modes. [Fixture](../../tests/artifacts/generation/test-f01-postgres-fixture.log) · [Retrieval](../../tests/artifacts/generation/test-f01-postgres-retrieval.log) |
| `npm run test:f01-browser` | Passed in fixture and retrieval modes through Chrome → Express → FastAPI → PostgreSQL. The retrieval pass used `BUILDGEN_F01_EXPECT_METHOD=retrieved`. [Fixture](../../tests/artifacts/generation/test-f01-browser-fixture.log) · [Retrieval](../../tests/artifacts/generation/test-f01-browser-retrieval.log) |
| `npm run test:f01-transport-postgres` | Two passed. The second case completed in about 8.4 seconds, including an eight-second provider timeout. [Transport](../../tests/artifacts/generation/test-f01-transport-postgres-loopback.log) |
| `npm run test:f01-storage` | Passed on PostgreSQL 18.7. Verified migration 0005, source grants, scope, exact-brief faults, provider call counts and persisted source links. [Storage](../../tests/artifacts/generation/test-f01-storage-loopback.log) |
| `npm test`, `npm run lint`, `npm run test:f02` | Passed on the final application code. The JSX fingerprint and original static asset hash checks passed. [Regression](../../tests/artifacts/generation/test.log) · [Lint](../../tests/artifacts/generation/lint.log) · [F02](../../tests/artifacts/generation/test-f02.log) |
| `npm run test:geometry-postgres`, `npm run test:f02-postgres`, `npm run test:f02-browser` | Four revision, four brief and three Chrome cases passed. [Revisions](../../tests/artifacts/generation/test-geometry-postgres.log) · [F02 HTTP](../../tests/artifacts/generation/test-f02-postgres.log) · [F02 Chrome](../../tests/artifacts/generation/test-f02-browser.log) |
| `node tests/requirements/postgres/storage.mjs`, `npm run test:auth-postgres` | F02 runtime grant, database-outage and retry checks passed. Five PostgreSQL auth cases passed. [F02 storage](../../tests/artifacts/generation/f02-storage.log) · [Auth](../../tests/artifacts/generation/test-auth-postgres.log) |

The legacy stack used `docker compose -p buildgen-geometry-test -f compose.yaml -f .cache/geometry-test.yaml up -d --wait db`, the migration-1–3 pipeline and seed from the [F02 test guide](../../tests/README.md#f02-brief-acceptance), and `docker compose -p buildgen-geometry-test -f compose.yaml -f .cache/geometry-test.yaml up --build -d --wait`. Both disposable stacks and volumes were removed with `docker compose down -v --remove-orphans` using their respective project and override. The evidence files are local and Git-ignored. [F01 cleanup](../../tests/artifacts/generation/cleanup-buildgen-f01-test.log) · [Regression cleanup](../../tests/artifacts/generation/cleanup-buildgen-geometry-test.log)

### Acceptance outcomes

| Acceptance | Evidence |
| --- | --- |
| F01-01, F01-02 | The loopback transport captured the complete exact V1 after V2 existed. Session, mutation origin, missing and foreign resources, other plans and sibling projects were checked over HTTP. Denied requests left the provider ledger unchanged. Wrong-scope candidate saves were rejected. |
| F01-03 | Legacy, unsupported, malformed, missing and temporarily unreadable briefs were exercised in domain or PostgreSQL tests. The API stopped before provider work and returned 503 while the disposable role's brief-read privilege was revoked. Chrome verified the legacy and unsupported version actions and offered an explicit retry after a simulated 503. The F02 upgrade preserved the seeded legacy revision. |
| F01-04, F01-05 | Exact odd-mm geometry, winding, repeated room mapping and unresolved intent passed. Invalid JSON, schema versions, coordinates, references and derived corners were rejected. The invalid transport output took the fallback path. |
| F01-06–F01-08 | Retrieved layouts were labelled with the unconfigured, unavailable, unusable and timed-out reasons. The late loopback result left the retrieved source intact. Catalogue tests excluded bad geometry, plot or room mix, bounds and missing hosted-door evidence, and verified stable preference ranking. An incompatible layout produced no candidate or revision row. Chrome retained the dirty draft and presented retry and manual controls. |
| F01-09, F01-10 | Chrome checked draft warnings, pending validation, acknowledgement reset after a zone move, declined dirty-draft replacement and rejection. Review stayed separate from the working draft. |
| F01-11 | Chrome dropped an actual completed PostgreSQL-backed candidate response and retried the exact operation after reload. The same candidate ID was saved. The fixture suite reauthorized edited and adopted recovery and checked that an opener tab inherited no working copy. The real browser switched accounts in the same tab, confirmed that the other account could not open recovery, and recovered the eligible edits when the owner returned. The HTTP suite also denied another account's source read. |
| F01-12, F01-13 | A gated provider call saw a head advance during generation. Real Chrome required comparison before adoption after another head advance, then preserved the adopted geometry through two save conflicts and appended to the expressly reviewed parent with history intact. |
| F01-14 | Both modes ran Studio → F02 confirmation → Saved plans selection → generation → edited review → adoption → save → reopen. Adoption left revision counts unchanged. Reopened sources retained the exact brief, method and original base, and the edited zone was saved at X=99 mm with its original ID. |
| F01-15 | Existing Studio, F02, auth, revision and browser regressions passed. Inspected the actual responsive previews and provenance at mobile and desktop widths. The Chrome fixture used keyboard plan navigation and checked focus on review. [Mobile retrieval](../../tests/artifacts/generation/postgres-retrieved-mobile.png) · [Desktop reopen](../../tests/artifacts/generation/postgres-fixture-desktop.png) · [Desktop side by side](../../tests/artifacts/generation/review-desktop.png) |

The browser storage error was simulated at the response boundary. The separate PostgreSQL check reproduced the underlying exact-brief read failure by temporarily revoking the disposable runtime role's brief SELECT grant. Full F03 and a hosted model trial remain separate.

During acceptance, longer brief option labels exposed a mobile grid overflow. Saved plans now constrains the shell and brief selector to the viewport. The real browser harness also adopted F02's whole-mm input values and an accessible action locator. The database suites now wait for a working session route through the proxy after Compose startup. Both provider modes passed after those corrections.

## Approved diagram paths

The nine approved Markdown contexts were updated from code, migrations and fixtures. [Candidate review](../diagrams/context/states/candidate-review.md), [brief to adopted plan](../diagrams/context/activities/brief-to-adopted-plan.md), [components](../diagrams/context/components/system.md), [ERD](../diagrams/context/erd.md), [class](../diagrams/context/class.md), [plan draft](../diagrams/context/states/plan-draft.md), [save revision](../diagrams/context/sequences/save-revision.md), [request candidate](../diagrams/context/sequences/request-floor-plan-candidate.md) and [index](../diagrams/index.md).

## Core workflow audit

The [live ResPlan core workflow](../../tests/README.md#live-resplan-core-workflow) passed through the structured route with the actual worker and disposable PostgreSQL. The optional chat test also verifies that an unavailable assistant retains the user's message, leaves the direct route available, and issues no project or brief writes before handoff. Live Qwen was outside the audit. The adoption gap found in the audit was resolved by PR #11. See the [validation gate](#validation-gate-for-candidate-adoption) and [candidate-review state chart](../diagrams/context/states/candidate-review.md).
