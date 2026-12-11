# F05 · Interactive 2D floor plan editor

**Milestone:** FYP-I core  
**Status:** Existing Studio canvas with local interactions. The Saved plans workspace verifies wall/opening edits and revision save/reopen. Full canvas integration is planned.

## Current code map

Start at `/studio` or `/cad` for the sample canvas. Its **Saved plans** link opens the [revision workspace](projects-revisions.md). The [Studio controller](../../frontend/src/features/studio/use-studio.ts), [Konva canvas](../../frontend/src/features/drafting/components/KonvaCanvas.tsx), and [canvas hook](../../frontend/src/features/drafting/hooks/use-KonvaCanvas.ts) are reuse candidates for full canonical canvas editing.

## Target user workflow

Edit supported rooms, show flagged issues, and undo or redo changes. Save the active draft through the revision service and reopen it through the normal project route. Show a recoverable conflict when the base is stale.

## Contracts and PostgreSQL

F05 owns draft interaction state and edit commands. Use [plan/revision decision](../progress/decisions/0001-plan-revision-contract.md) for metric geometry and stable IDs, F03 for validation, and [projects and revisions](projects-revisions.md) for persistence. F06 and F07 consume the resulting draft or revision identity.

## Acceptance and follow-up

Verify move/resize, undo/redo, issue selection, save/reopen, and conflict recovery. Check the saved geometry and previous revision in PostgreSQL as well as the browser. Preserve shared IDs across edits.
