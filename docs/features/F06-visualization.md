# F06 · Real-time 3D visualization

**Milestone** FYP-I core

**Status** Implemented on `dev` through PR #7 and verified in the [live ResPlan core workflow](../../tests/README.md#live-resplan-core-workflow).

## Start here and approved scope

Open an owned plan with a saved revision from **Saved plans → Open in Studio**. Studio starts in **2D PLAN**. Choose **3D AXO** to view the same revision or committed working draft. The `/cad?plan=<id>` alias uses the same workflow. The approved F06 feature brief covers the persisted showcase through shared-wall resize, 3D orbit, undo and redo, save, reopen and stale-save recovery. Sample Studio and the drafting modal remain separate. F07 measurements and the F04, F08, F09 and F10 previews are outside this slice.

## Changes delivered and code map

| Path and symbol | Responsibility |
| --- | --- |
| [Saved plans](../../frontend/src/features/plan-revisions/plan-editor.tsx) and [`StudioCanvasInner`](../../frontend/src/features/studio/studio-page.tsx) | Open a plan, select the Studio viewport and show the snapshot label, renderer feedback, zoom, camera reset, history, save and Findings controls. |
| [`CanonicalSheet`](../../frontend/src/features/studio/canonical-sheet.tsx) and [`useSavedStudio`](../../frontend/src/features/studio/use-saved-studio.ts) | F05 owns temporary SVG gesture previews, committed snapshots, history, validation, saved head and conflict recovery. The connection to F06 uses the committed snapshot. |
| [`StudioAxo`](../../frontend/src/features/studio/studio-axo.tsx) and [`createAxoRenderer`](../../frontend/src/features/studio/axo-renderer.ts) | Load the renderer on first 3D entry. The WebGL 2 viewer owns the orthographic orbit camera, sizing, zoom and resource lifetime for the open Studio session. |
| [`buildStudioScene`](../../frontend/src/features/studio/scene-builder.ts) | Derive a plot outline, flat triangulated room zones and individual wall solids with the union of their hosted opening voids. |
| [Revision client](../../frontend/src/features/plan-revisions/client.ts), [Express](../../frontend/serve.mjs), [FastAPI routes](../../backend/buildgen_api/revision_routes.py), [revision store](../../backend/buildgen_api/revision_store.py) | Reuse the owner-scoped v1 open and save workflow through PostgreSQL. |

Drag to orbit and scroll or pinch to zoom. The zoom bar shows the camera zoom relative to fit. Reset Camera refits the current snapshot, restores the initial angle and returns to 100%. Re-entering 3D within the same Studio session keeps the pose. Reloading starts in 2D and fits a fresh camera on first 3D entry. Select and Pan Sheet are disabled in 3D. Returning to 2D restores the sheet tool, pan and zoom.

## Contracts, dependencies and storage

- F05 owns [`StudioPlanSnapshot`](../../frontend/src/features/studio/contracts.ts). F06 consumes its canonical geometry and keeps the matching revision ID or draft token and base revision ID. The viewport label uses the matching head's revision number. Findings shows exact IDs and tokens. The [canonical v1 decision](../progress/decisions/0001-plan-revision-contract.md) defines geometry, identity, units, authorization, brief and candidate provenance, and immutable history.
- The scene boundary maps canonical `(x, y, elevation)` in millimetres to Three.js `(x/1000, elevation/1000, -y/1000)` in metres. Geometry keeps its canonical position. Wall partitions use integer cut coordinates along each directed centreline and height, then generate the exposed faces of the material left after opening subtraction. Sill and height place window voids vertically. Elevation zero is a display reference. Flat room zones render when there are zero walls and the viewer reports that condition.
- The frontend pins `three@0.183.2`, its bundled OrbitControls, and `@types/three@0.183.1` in the owning [manifest](../../frontend/package.json) and [lockfile](../../frontend/package-lock.json). Three.js creates the WebGL 2 context. The viewer draws on scene, camera or viewport changes and disposes geometry, materials, controls and renderer resources when replaced or closed. Missing dimensions use the existing unreadable-revision guard. Studio handles renderer import or initialization failures and context loss by marking 3D unavailable and keeping 2D and Findings usable.
- Open uses `GET /api/v1/plans/{id}`. Save uses `POST /api/v1/plans/{id}/revisions` with the working geometry, exact expected head, brief version and any candidate link. PostgreSQL retains the parent snapshot and stores the new head in the existing owner-scoped plan and revision tables. A stale save returns `409 stale_revision`. Comparison and cancelled discard preserve the local snapshot and camera. Confirmed discard reloads the latest head for manual reapplication in 2D. The derived scene and camera live in browser memory and require no table, migration, stored artifact or new API version.

## Acceptance and evidence

- [F06 scene fixture](../../tests/studio/unit/scene-builder.test.mjs) covers scale, orientation, negative and odd coordinates, concave triangulation and upward winding, wall axes, reversed door offsets, raised windows, overlapping cutouts, a wall-free plan and the unreadable geometry guard.
- [PostgreSQL browser acceptance](../../tests/plan-revisions/postgres/browser.test.mjs) enters through Saved plans and verifies WebGL 2 pixels and orbit, shared-wall and hosted-opening edits, history and camera retention, exact draft and saved identities, immutable PostgreSQL snapshots, stale-save recovery, the saved `/cad` alias, renderer failures and subsequent 2D saves. [Platform browser coverage](../../tests/features/browser/workflows.test.mjs) exercises the sample Studio and route aliases.
- See the [F06 test procedure](../../tests/README.md#f06-visualization-acceptance) for commands and generated screenshots.

| Command | Observed result |
| --- | --- |
| `npm test` | Passed the repository suites, including the production build, JSX fingerprint gate and sample Studio/browser alias cases. Only the Studio JSX baseline entry changed. |
| `npm run lint` | Passed. |
| `npm run test:f06` | Passed all 3 authored scene-builder tests. |
| `docker compose -p buildgen-geometry-test -f compose.yaml -f .cache/geometry-test.yaml up --build -d --wait` | Built the production frontend image and started the disposable stack on localhost:3101. Vite reported its size warning for the lazy 3D chunk, 555.08 kB minified and 140.46 kB gzipped. |
| `npm run test:geometry-postgres` | Passed all 8 tests with `BUILDGEN_GEOMETRY_TEST_ORIGIN=http://localhost:3101`. Chrome reported WebGL 2 and rendered nonempty geometry. The browser cases exercised wheel, touch orbit and pinch, reset, 2D state restoration, shared-wall resize, Escape, save and reopen, a losing 409 with no extra PostgreSQL row, desktop and mobile Findings, initialization failure and context loss. The child geometry and unchanged parent were checked directly in PostgreSQL. |
| `docker compose -p buildgen-geometry-test -f compose.yaml -f .cache/geometry-test.yaml down -v` | Removed the disposable containers, network and dedicated test volume. |
| `git diff --check` | Passed. Checked relative links in the handoff and diagram context. |

## Approved diagram scope and delivery

The approved F06 brief authorizes updating [`docs/diagrams/context/components/system.md`](../diagrams/context/components/system.md) to show the browser-local active snapshot, scene builder, WebGL renderer and camera, and how open and save reach PostgreSQL through the existing routes. The component context follows the implemented code map above. PlantUML and SVG generation belong to the separate diagram workflow.

## Limitations and follow-up

The renderer displays canonical plot, room, wall and opening dimensions. The model omits inferred perimeter walls, slabs, roofs, door leaves, frames and glazing. WebGL 2 is required for 3D. Reloading after a context loss provides a fresh viewer attempt. Chrome acceptance uses software WebGL 2 and mobile touch emulation. Physical touch devices and hardware GPU drivers were not tested.

### Pan-position test timing

The [Studio browser test](../../tests/plan-revisions/postgres/browser.test.mjs) could sample the sheet while the entrance animation still scaled its parent to 96%. The measured screen point moved as the entrance animation settled, while the stage's pan transform stayed identical through the 2D → 3D → 2D switch. The test now waits for the entrance transform to settle before measuring. It checks the expected drag displacement on both axes within one CSS pixel and still asserts exact position restoration after switching back.

Verified on `feature/studio-pan-test-timing` from dev at `b8f9275`. The focused `saved Studio orbits` Chrome case passed twice, then `npm run test:geometry-postgres` passed all eight cases on disposable PostgreSQL.
