# F07 · Architectural measurements and information

**Milestone** FYP-I core

**Status** Implemented on `dev` through PR #8. Authored and imported readings are covered by the feature and [live core tests](../../tests/README.md#live-resplan-core-workflow).

## Start here and approved scope

Open a persisted plan from **Saved plans → Open in Studio** and select a room in **2D PLAN**. The existing inspector shows the room's type and ID, then **Width**, **Depth**, and **Floor area**. On mobile, open **Findings** for the same readings. A room selected in 2D remains measurable in **3D AXO**. The feature covers the selected room in saved-plan Studio, including the `/cad?plan=<id>` alias. Canvas overlays, building totals, IFC quantities, and preview features are outside the approved scope.

## Changes delivered and code map

| Source | Responsibility |
| --- | --- |
| [Saved plans entry](../../frontend/src/features/plan-revisions/plan-editor.tsx) and [StudioCanvasInner](../../frontend/src/features/studio/studio-page.tsx) | Open the current head in Studio and render the shared inspector on desktop and mobile. |
| [CanonicalSheet](../../frontend/src/features/studio/canonical-sheet.tsx) and [useSavedStudio](../../frontend/src/features/studio/use-saved-studio.ts) | Select the room by stable ID and resolve it against the active committed snapshot. The sheet owns previews and the controller owns history, open, save, and conflict recovery. |
| [measureZone](../../frontend/src/features/studio/model/room-measurements.ts) and [geometry guard](../../frontend/src/shared/contracts/geometry-guard.ts) | Measures authored rings and imported footprints from the same active snapshot. The shared geometry guard owns the ring-area calculation. |
| [formatRoomMeasurements](../../frontend/src/features/studio/room-measurement-display.ts) and [SavedInspector](../../frontend/src/features/studio/saved-inspector.tsx) | Convert and format measurements, then render the approved rows below the room label alongside the existing snapshot identity. |
| [Revision client](../../frontend/src/features/plan-revisions/client.ts), [Express](../../frontend/serve.mjs), [FastAPI revision routes](../../backend/buildgen_api/revision_routes.py), and [PostgreSQL revision store](../../backend/buildgen_api/revision_store.py) | Reuse the existing owner-scoped plan read and revision save. |

## Contracts and PostgreSQL

[StudioPlanSnapshot](../../frontend/src/features/studio/contracts.ts) belongs to F05 and carries canonical v1 geometry with either the revision ID or the draft token and base revision ID. F07 uses the room from that snapshot. Pointer previews leave readings on the committed geometry. A commit, undo, or redo recomputes them. Pending, failed, and stale saves keep the active draft readings, including while the latest revision is open for comparison. A successful save adopts the returned revision and resets history. Reopening loads the head. Select a room again to display its readings.

Width is the span along X and depth is the span along Y. For authored rings, the editor shows both dimensions when the polygon area equals the bounding rectangle area. A valid non-rectangular authored ring gets its numeric area and `Rectangular rooms only` for both dimensions. Imported footprints display dimensions marked `(bounding)` and floor area summed across their parts with holes subtracted. An unsupported authored ring yields `Unavailable` for all three rows. An unreadable revision follows the existing Studio load error. A missing selection shows `Select a room to inspect it.`

The domain result retains mm and mm². The display formatter divides lengths by 1,000 and area by 1,000,000 and shows two decimal places in metres and square metres. Halfway values round up. The floor area represents the canonical layout zone before wall-face deductions. For the [two-room fixture](../../frontend/src/features/plan-revisions/data/two-room-plan.json), the living room measures `4.50 m × 6.00 m` and `27.00 m²`. The kitchen measures `3.50 m × 6.00 m` and `21.00 m²`. [Canonical v1 decision](../progress/decisions/0001-plan-revision-contract.md)

Open uses `GET /api/v1/plans/{id}`. Save uses `POST /api/v1/plans/{id}/revisions`. The existing `buildgen_design.plans` head pointer and immutable `buildgen_design.plan_revisions` snapshots remain the persistence contract. The revision store checks ownership and compares the exact expected head before inserting a revision and advancing the head. Prior geometry is read in its existing format. Measurements are browser-local derived values and need no new API, migration, stored fields, or artifact. [Revision handoff](projects-revisions.md)

## Acceptance and evidence

- [F07 unit tests](../../tests/studio/unit/room-measurements.test.mjs) verify rectangular axes and area, a translated rectangle with a redundant vertex, a concave polygon, invalid rings, unit conversion, and display rounding.
- [PostgreSQL browser suite](../../tests/plan-revisions/postgres/browser.test.mjs) enters saved Studio from Saved plans and checks the empty inspector, selected room readings, committed resize, undo and redo, save identity, reopened readings, and mobile Findings. The existing SQL assertion ties the measurements to the saved head's geometry and checks the immutable parent. The stale-save case uses different draft and comparison room widths to check that the inspector continues measuring the active draft.

| Command | Observed result |
| --- | --- |
| `node --import ./tests/support/register-types.mjs --test tests/studio/unit/room-measurements.test.mjs` | All 3 F07 unit tests passed. |
| `npm run test:f06` | All 3 scene-builder tests passed. |
| `npm test` | Passed 15 Python tests and 67 Node tests across the repository suites, including the production build, JSX fingerprint gate, and sample Studio and route alias browser cases. |
| `npm run lint` | Passed. |
| `docker compose -p buildgen-f07-test -f compose.yaml -f .cache/f07-geometry-test.yaml up --build -d --wait` | Built the production images and started the disposable PostgreSQL, FastAPI, and Express stack on port 3101. Vite emitted the existing 555.08 kB lazy 3D bundle size warning. |
| `npm run test:geometry-postgres` | All 8 tests passed, including the extended F07 lifecycle and stale comparison, WebGL 2 and mobile regressions, and PostgreSQL revision tests. |
| `docker compose -p buildgen-f07-test -f compose.yaml -f .cache/f07-geometry-test.yaml down -v` | Removed the disposable containers, network, and dedicated test volume. |
| `git diff --check` | Passed. Relative links in the changed documentation resolve. |

Use the [revision acceptance stack](../../tests/README.md#postgresql-revision-acceptance) with test-only Compose passwords. The local `.cache/f07-geometry-test.yaml` override sets both service origin and web port to 3101 and uses the dedicated `buildgen-f07-test-pgdata` volume. The run used Node 24.15.0 and these test settings.

```powershell
$env:CHROME_NO_SANDBOX = '1'
$env:BUILDGEN_GEOMETRY_TEST_ORIGIN = 'http://localhost:3101'
$env:BUILDGEN_GEOMETRY_TEST_COMPOSE_PROJECT = 'buildgen-f07-test'
$env:BUILDGEN_GEOMETRY_TEST_COMPOSE_OVERRIDE = '.cache/f07-geometry-test.yaml'
```

## Approved diagram scope

The owner approved updating only [`docs/diagrams/context/components/system.md`](../diagrams/context/components/system.md) in the F07 design chat. The update follows the verified browser-local snapshot and selection flow into the measurement model and inspector. The context links to its implementation and evidence.

## Limitations and verification reference

The authored browser acceptance uses synthetic plans, headless Chrome with software WebGL 2, and mobile touch emulation. The live core test verifies the bounding dimensions and area on a ResPlan room. Unsupported measurements are verified at the unit level.
