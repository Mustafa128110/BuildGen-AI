# F03 · Automatic floor plan validation

**Milestone:** FYP-I core  
**Status:** Planned. Drafting contains sample checks.

## Current code map

[Validation modal](../../frontend/src/features/drafting/components/ValidationModal.tsx) reads [sample checks](../../frontend/src/features/drafting/data/checks.ts). This reusable presentation code and its data do not establish live validation or a registered backend workflow.

## Target user workflow

Run deterministic checks for plan schema validity, polygon validity, rectilinearity, containment, overlap, required rooms, and basic connectivity. Display `pass`, `fail`, or `unknown` with the affected element IDs and the relevant draft or revision. Use those IDs to highlight geometry issues in the editor.

## Contracts and PostgreSQL

F03 owns geometry and brief check semantics. Consumers include F01, F04, F05, and F10. Reuse [plan/revision decision](../progress/decisions/0001-plan-revision-contract.md) and a versioned validator contract so callers agree on tolerance and outcomes. Decide what evidence to persist for saved revisions and how transient candidate/draft reports are represented before introducing storage.

## Acceptance and follow-up

Use named fixtures for each pass/fail condition, boundary cases at tolerance, malformed or unsupported inputs, and the UI mapping from report to affected geometry. Verify saved results match the revision they checked.
