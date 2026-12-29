# 0001 · Canonical plan and revision contract

**Status:** implemented for version 1 and verified through the Saved plans workflow.

## Geometry

- The [Python schema](../../../backend/buildgen_api/plan_geometry.py) owns validation. The [TypeScript contract](../../../frontend/src/shared/contracts/plan-geometry.ts) describes the same JSON. The [two-room fixture](../../../frontend/src/features/plan-revisions/data/two-room-plan.json) is used in both runtimes and in the browser's example action.
- Use millimetres in local plot coordinates with positive X right and positive Y up. The plot and authored `rooms[].polygon` use one counterclockwise implicitly closed rectilinear ring at integer coordinates. Walls are directed centrelines with thickness and height. Openings reference a host wall and span offsets, width, height, and sill. Clear floor area depends on a later wall-face convention.
- Model zones use `rooms[].geometry` with GeoJSON Polygon or MultiPolygon coordinates in the same local millimetres. These closed rings support fractional points, angled edges, holes, and multiple parts. Optional `entrances` store placement zones with the same geometry format. Optional `interiorBoundary` stores a distinct model envelope. Candidate review, Studio 2D and 3D, and F03 consume this geometry. Imported room zones support translation. The existing shared-edge resize tool applies to authored rectangles.
- IDs are unique within each snapshot and keep their meaning across edits in the same plan. Move and slide retain identity. Reversing a wall keeps the opening's span by transforming its offset. Splitting generates two IDs and remaps openings that fit wholly on a segment. Splits through openings are rejected. Deleting a wall and its hosted openings requires confirmation in the workspace.
- An empty plan with a valid plot is saveable. Geometry and references that cannot safely reopen are rejected. Saveable room overlap, out-of-plot rooms, and missing required room types return individual warnings. Complete connectivity, checks with tolerances, regulatory applicability, and export eligibility belong to their consuming features.

## Revision

- A project has confirmed brief versions and plans. Confirming a brief creates an immutable snapshot independently of saving geometry. A saved revision references a brief version from the same project. The [F02 payload and legacy handling](../../features/F02-requirements.md#contracts-and-postgresql) define structured room instances, exact bounds and pair relationships, plus compatibility with existing repeated room types.
- A plan begins with a null head. Each save supplies `baseRevisionId` (null only for the first save), `briefVersionId`, and a complete geometry snapshot. Its revision gets an ID, increasing plan-scoped number, parent ID, linked brief, author, and timestamp. PostgreSQL stores the complete geometry as JSONB.
- The store locks the authorized plan row, compares the exact expected and current head IDs, inserts the new immutable snapshot, and updates the head within one transaction. A stale save returns `409 stale_revision` with `currentRevisionId` and creates no row. The client holds the working draft, displays latest and local geometry side by side on request, and asks before discarding and reopening. Recovery in v1 uses manual reapplication.
- A saved view is identified by its revision ID. A changed working copy is an unsaved draft. Future 3D, measurements and exports should carry the identity of the exact snapshot they consume. Candidates and repair proposals should also carry their provenance and require explicit adoption.

See the [handoff](../../features/projects-revisions.md) for routes, migration, tests and diagram contexts.

## Optional F01 source

A save may include `candidateId` with the exact source brief and complete draft geometry. Migration 0005 requires that the source belong to the same project, plan and brief. The store verifies scope and records the source within the revision insert and head transaction. A source captures the original request base while the save uses the expressly reviewed current base. For an adopted F01 draft, comparison enables explicit application of its complete edited geometry against the viewed latest head. The designer chooses Save draft separately and a second race returns another conflict.

[F01 handoff and verification](../../features/F01-generation.md)
