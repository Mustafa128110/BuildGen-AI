# F05 · Interactive 2D floor plan editor

**Milestone** FYP-I core

**Status** Implemented on `dev`. PR #6 introduced saved-plan editing. The live ResPlan workflow now also verifies translation of an imported room.

## Workflow and UI

1. Open a plan in **Saved plans**. Complete F01 review, acknowledgement and adoption there when using generated geometry. Select **Save draft** to create the first immutable revision, then select **Open in Studio**. Both `/studio?plan=<id>` and `/cad?plan=<id>` open the plan's current head.
2. Use **Select / Inspect** to select a room and see its type and stable ID. Drag a supported room or a labeled edge handle. The existing sheet, pan, zoom and reset controls stay in place. The sheet shows the actual project, plan, brief and cursor coordinates in local millimetres. Studio shows an explicit loading, retry, unavailable-plan or no-saved-revision state when applicable.
3. Use **Undo** and **Redo** on committed edits. Read current advisory F03 results in the inspector or the mobile **Findings** drawer. Findings show the current subject and exact brief with the report totals and messages. Failed requests can be retried.
4. Select **Save draft**. A successful save opens the returned head in place. The **Saved plans** link returns to the same plan. Reopen either workspace URL to see the saved head. Leaving a dirty page or reloading prompts before the tab draft is lost.
5. On a stale save the local drawing and history stay available. **Review latest revision** opens a read-only comparison in the inspector with independently keyed findings. **Discard draft and reopen latest** asks for confirmation and reloads the current head. Reapply edits on that head and save again.

Saved-plan mode opens in **2D PLAN** and can switch to the [F06 3D AXO](F06-visualization.md) view. The unscoped Studio and CAD routes retain the sample drawing, tools and Copilot.

## Code map

| Path | Responsibility |
| --- | --- |
| [Studio page](../../frontend/src/features/studio/studio-page.tsx) and [camera controller](../../frontend/src/features/studio/use-studio.ts) | Select saved mode from the plan query, reuse the main sheet and drawers, and apply the existing pan and zoom transform. |
| [Canonical sheet](../../frontend/src/features/studio/canonical-sheet.tsx) | Capture pointer and transform, draw the gesture preview, and commit a valid pointer-up. |
| [Room edits](../../frontend/src/features/studio/model/room-edits.ts) | Pure room move and resize rules. Shares the [geometry guard](../../frontend/src/shared/contracts/geometry-guard.ts) and [wall primitives](../../frontend/src/shared/contracts/wall-geometry.ts). |
| [Saved Studio controller](../../frontend/src/features/studio/use-saved-studio.ts) and [snapshot contract](../../frontend/src/features/studio/contracts.ts) | Load the owned plan and project, hold committed snapshots, manage history and save/conflict state, and provide the active geometry and identity. |
| [Studio-facing revision entry](../../frontend/src/features/plan-revisions/studio-api.ts), [canonical SVG](../../frontend/src/features/plan-revisions/plan-preview.tsx), and [validation request controller](../../frontend/src/features/plan-revisions/validation-request.ts) | Share projection, identifiers, opening drawing, report rendering and request correlation with Saved plans. Only Studio may import the view entry across features. |
| [Saved plans editor](../../frontend/src/features/plan-revisions/plan-editor.tsx) and [Studio inspector](../../frontend/src/features/studio/saved-inspector.tsx) | Enter Studio from a saved head and display the scoped findings, including the separate latest comparison. Both editors use the [dirty-page warning](../../frontend/src/shared/hooks/use-dirty-page-warning.ts). |

## Geometry and history

The canonical draft uses local millimetres with X right and Y up. Authored coordinates are integers, and imported footprints may have fractional coordinates. The SVG flips Y for display. A primary-pointer gesture captures the initial SVG screen transform and inverts it, including the sheet pan, zoom and fitted scale. The editor snaps total displacement to the nearest 10 mm, ties away from zero, so existing odd or fractional coordinates retain their offsets. The fitted SVG bounds are held across previews and draft history and recalculated for a newly loaded or saved head.

All canonical polygons render and can be inspected. Authored axis-aligned rectangles support translation and edge resize subject to modeled wall contacts. A free resize moves one edge and fixes its opposite. A supported shared resize requires two rectangles on opposite sides of the same full edge with one coincident, unjoined wall. It moves both room edges and the directed wall together. Hosted opening IDs, wall reference, dimensions, sill and offset are carried unchanged. Imported footprints support translation where it does not affect a modeled wall contact. They have no edge-resize handles.

The editor rejects changed wall attachments, ambiguous modeled shared edges, joined or crossing shared walls, destination wall junctions, invalid openings, out-of-range geometry, and collapsed or inverted rectangles. Unmodeled relationships such as room overlap or containment are reported by F03 when the geometry remains structurally valid. A valid nonzero gesture adds one history entry. Cancellation, rejection and zero displacement preserve the previous snapshot. Undo and redo restore whole snapshots, a new commit drops redo, and geometry equal to the saved head is clean. Tab history contains geometry only. A successful save resets it.

## API and PostgreSQL

A clean `StudioPlanSnapshot` carries project, plan, revision and exact brief IDs, plus full geometry and candidate ID when present. A dirty snapshot carries a draft token and base revision ID in place of the saved revision ID. This is the committed snapshot available to future consumers. Gesture preview stays within the sheet.

- `GET /api/v1/plans/{id}` loads the owner-scoped current head. `GET /api/v1/plans/{id}/revisions/{revisionId}/validation` loads saved findings. A comparison uses the same GET contract with its own ID and exact brief.
- `POST /api/v1/plans/{id}/validation` sends full geometry, exact `briefVersionId`, `draftToken`, `baseRevisionId` and candidate linkage. History restores the same token for a previously committed snapshot. The controller hides prior reports when the subject changes and accepts only responses for the active request and matching identities.
- `POST /api/v1/plans/{id}/revisions` sends the full committed geometry, expected base, exact brief and applicable candidate. Studio captures the submitted snapshot and blocks geometry edits until completion. A `201` returns the new immutable revision. `409 stale_revision` leaves local state intact and blocks another save on that base.

The existing [revision routes](../../backend/buildgen_api/revision_routes.py), [validation snapshot resolver](../../backend/buildgen_api/validation_snapshots.py) and [revision store](../../backend/buildgen_api/revision_store.py) enforce authorization, exact brief scope and source scope. The save transaction row-locks the owned plan, checks the base, inserts the immutable child and advances the head together. [Migration 0003](../../backend/migrations/0003_plan_revisions.sql) owns revisions and the head link. [Migration 0005](../../backend/migrations/0005_floor_plan_candidates.sql) owns the candidate source and scoped revision reference. F05 uses those tables, keys and runtime grants. Draft history and computed validation reports require no new persistence.

## Acceptance and evidence

The browser cases use Chrome, test-only accounts and server-issued IDs on the disposable Docker Compose FastAPI and PostgreSQL 18.7 stack. The F03 Compose override starts fixture generation and exposes Express at `http://localhost:3101`.

| Case and setup | Action and expected result | Level and observed evidence |
| --- | --- | --- |
| Persisted two-room plan with a separate odd-coordinate room | Follow **Open in Studio**, zoom and pan, move the separate room, resize the shared wall, and reopen via the mobile CAD alias. | Chrome + PostgreSQL. The SVG changed in local coordinates after zoom and pan, then both adjacent polygons and the door moved with the wall. Touch editing and the Findings drawer worked at 390 × 844. [Browser cases](../../tests/plan-revisions/postgres/browser.test.mjs) |
| Canonical history and attachments | Move from odd coordinates, undo, redo and branch after undo. Try invalid walls and forbidden displacement. | Unit plus Chrome. Tests assert signed snapping and atomic rejection, exact restored polygons, one undo per drag, redo cleared after branching, an Escape-cancelled preview, and stable room, directed wall and door identities. [Units](../../tests/studio/unit/room-edits.test.mjs) |
| V1 revision with V2 also present | Delay a real success and FastAPI 422 across undo or another edit. Retry the identical captured draft. | Chrome + PostgreSQL and controller unit. The earlier success and error could not replace current findings. The retry used the same body, token, V1 brief and base. [Browser cases](../../tests/validation/postgres/browser.test.mjs) · [Controller tests](../../tests/validation/unit/controller.test.mjs) |
| Save and reopen | Save the changed shared geometry and reopen in Studio and Saved plans. | Chrome + SQL. The save stayed locked while its response was held. The new head contained the exact full geometry and brief, with the prior head as parent. PostgreSQL returned the original parent geometry unchanged. [Browser cases](../../tests/plan-revisions/postgres/browser.test.mjs) |
| Concurrent save | Open the same base in two browser contexts. Save from each, dismiss leave and discard prompts, compare, confirm discard, reapply and save. | Chrome + SQL. The second request returned `409 stale_revision` and the row count stayed at two. Comparison, cancelled prompts and undo/redo retained the losing work. Reapplying created revision 3. [Browser cases](../../tests/plan-revisions/postgres/browser.test.mjs) |
| F01 candidate adoption and mapped IDs | Edit candidate review, acknowledge, adopt, explicitly save, then edit and save the persisted head in Studio. | Chrome + SQL. Adoption kept the earlier revision count. The reopened Studio child kept the exact source brief, candidate link, parent geometry and mapped room IDs. [Candidate lifecycle](../../tests/validation/postgres/browser.test.mjs) |

### Commands and results

Use Node 24.15.0, Chrome and a backend Python environment with the repository requirements. For this Windows checkout, `BUILDGEN_PYTHON` pointed to the pre-existing BuildGen virtual environment and `CHROME_NO_SANDBOX=1` enabled the local headless runner. Docker required access to the host Linux engine.

| Command | Observed result |
| --- | --- |
| `npm test` | Passed 15 Python tests and 61 Node tests, including the build and isolated browser checks. All four feature browser workflows passed, including `tests/features/browser/workflows.test.mjs` for unscoped Studio, Copilot and route aliases. |
| `npm run lint` | Passed. |
| `node --import ./tests/support/register-types.mjs --test tests/studio/unit/*.test.mjs` | 8 passed, including 5 F05 room geometry cases. |
| `npm run test:f03` | 8 Python and 3 frontend tests passed. |
| `npm run test:f01` and `npm run test:f01-ui` | 7 Python tests and 1 isolated Chrome case passed. |
| `npm run test:geometry-postgres` | 6 passed, including the existing Saved plans browser regression, the Studio edit/save/reopen and stale recovery browser cases, and the revision API tests. |
| `npm run test:f03-postgres` and `npm run test:f03-browser` | 3 API and 3 Chrome cases passed. |
| `npm run test:f01-postgres` and `npm run test:f01-browser` | 1 API and 1 Chrome case passed in each of fixture and authored-retrieval modes. |
| `npm run test:f02-browser` | 3 Chrome cases passed. |
| `node .cache/f05-load-check.mjs` | Chrome smoke check passed. It held the first request to observe loading, returned a synthetic 503, retried against the real empty plan, and opened a missing plan through CAD. |
| `git diff --check` | Passed. |

```powershell
$env:BUILDGEN_PYTHON = 'D:/FYP/BuildGen-AI/backend/.venv/Scripts/python.exe'
$env:CHROME_NO_SANDBOX = '1'
$env:POSTGRES_PASSWORD = 'f03-isolated-postgres'
$env:BUILDGEN_DB_PASSWORD = 'f03-isolated-app'
$env:BUILDGEN_GEOMETRY_TEST_ORIGIN = 'http://localhost:3101'
docker compose -p buildgen-f03-test -f compose.yaml -f tests/validation/postgres/compose.test.yaml up --build -d --wait
```

The F01 retrieval rerun used the same stack and these commands.

```powershell
$env:BUILDGEN_F03_GENERATION_MODE = 'off'
$env:BUILDGEN_F01_EXPECT_METHOD = 'retrieved'
docker compose -p buildgen-f03-test -f compose.yaml -f tests/validation/postgres/compose.test.yaml up -d --wait
npm run test:f01-postgres
npm run test:f01-browser
```

The disposable containers and volume were removed successfully with `docker compose -p buildgen-f03-test -f compose.yaml -f tests/validation/postgres/compose.test.yaml down -v`.

Verification used synthetic floor plans, Chrome desktop and mobile touch emulation. Physical touch hardware and live Qwen inference were outside this run.

Desktop and mobile captures are written to `tests/artifacts/studio/`, including the attached geometry and the findings drawer.

## Approved diagram scope

The F05 task approved updates to exactly these context records.

- [Plan draft state chart](../diagrams/context/states/plan-draft.md) records gesture preview, committed history, save reset and stale recovery.
- [Runtime components](../diagrams/context/components/system.md) connects Studio through the existing browser, Express, FastAPI and PostgreSQL path.
- [Save revision sequence](../diagrams/context/sequences/save-revision.md) adds Studio as a caller with carried candidate provenance and conflict recovery.

## Limitations

History lasts in the active tab until save, confirmed exit or reload. Conflict recovery uses comparison followed by manual reapplication. Findings are informational. Konva integration and finding-to-canvas highlighting remain deferred. See the [live core workflow test](../../tests/README.md#live-resplan-core-workflow) for imported-room translation and the [F06](F06-visualization.md) and [F07](F07-measurements.md) handoffs for their Studio views.
