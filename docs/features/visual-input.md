# Structured visual input and calibrated tracing

**Status:** existing Studio canvas interactions and separate drafting components. End-to-end structured input and calibrated trace management are planned.

## Current code map

[Studio view](../../frontend/src/features/studio/studio-page.tsx) and [controller](../../frontend/src/features/studio/use-studio.ts) handle local canvas actions. [KonvaCanvas](../../frontend/src/features/drafting/components/KonvaCanvas.tsx) and [useKonvaCanvas](../../frontend/src/features/drafting/hooks/use-KonvaCanvas.ts) are potential reuse points for plan interaction.

## Target contracts and data

FYP-I captures structured canvas input and hands it to the [canonical plan contract](../progress/decisions/0001-plan-revision-contract.md) and [F05 editor](F05-editor.md). FYP-II adds a manually calibrated reference image with traceable metric scale. Define reference metadata, private file storage, project ownership and the calibration contract when tracing is implemented.

## Acceptance and follow-up

Verify that structured input produces supported, editable geometry and maintains stable IDs and units. For tracing, verify a known scale, persistence across reopen, permission checks and file-handling errors. Confirm file limits and the supported calibration workflow with the SRS.
