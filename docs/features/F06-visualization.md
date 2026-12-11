# F06 · Real-time 3D visualization

**Milestone:** FYP-I core  
**Status:** Existing SVG presentation. Revision-synced orbitable 3D is planned.

## Current code map

[Studio view](../../frontend/src/features/studio/studio-page.tsx) and [Studio controller](../../frontend/src/features/studio/use-studio.ts) provide live viewport switches and SVG-based 3D presentation. [ThreeDModal](../../frontend/src/features/drafting/components/ThreeDModal.tsx) is a separate simulated renderer. [browser workflows](../../tests/features/browser/workflows.test.mjs) checks existing Studio modes.

## Target user workflow

Render an orbitable model using the planned Three.js/WebGL approach. Update it after applied 2D edits and display whether the source is an unsaved draft or an identified saved revision.

## Contracts and PostgreSQL

Read the active plan through [plan/revision decision](../progress/decisions/0001-plan-revision-contract.md). Derive scene geometry from that data and keep camera state in the viewer. The viewer reuses revision records. Its acceptance criteria do not require a second geometry store.

## Acceptance and follow-up

Test a visible edit in both views, reload of a saved revision, and a fallback or meaningful message when rendering is unavailable. Confirm model coordinates, scale and revision identity match the editor.
