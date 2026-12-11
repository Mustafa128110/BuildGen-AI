# F02 · Custom design requirements

**Milestone:** FYP-I core  
**Status:** Existing local form. Persisted confirmation is planned.

## Current code map

Start at `/requirements`. [Requirements view](../../frontend/src/features/requirements/requirements-page.tsx) uses [useRequirements](../../frontend/src/features/requirements/use-requirements.ts) and [draft defaults](../../frontend/src/features/requirements/model/defaults.ts). Confirmation generates a local identifier and shows a message. [Unit tests](../../tests/requirements/unit/defaults.test.mjs) and [browser workflows](../../tests/features/browser/workflows.test.mjs) cover local edits and fixture isolation.

## Target user workflow

Capture and review plot dimensions, room types/counts and bounds, and adjacency preferences. Confirm through FastAPI and return a persisted immutable version. Make generation consume the confirmed version.

## Contracts and PostgreSQL

Own draft and confirmed brief semantics. A confirmed identifier must be project-scoped and stable for F01 and F03. Define the confirmed brief storage in the standalone PostgreSQL migration and verify existing-data handling and cross-project boundaries.

## Acceptance and follow-up

Verify invalid fields and incompatible bounds, successful confirmation and reload, authorization, and later edits leaving the previously confirmed version intact. Clarify whether unconfirmed drafts need server storage.
