# F07 · Architectural measurements and information

**Milestone:** FYP-I core  
**Status:** Existing sample measurements. Canonical plan derivation is planned.

## Current code map

[Drafting geometry](../../frontend/src/features/drafting/model/geometry.ts) computes rectangular area and distance using a fixed pixel scale. [Studio sample entities](../../frontend/src/features/studio/data/sample-studio.ts) supply inspector fields. [Unit tests](../../tests/drafting/unit/geometry.test.mjs) check current behavior.

## Target user workflow

Display room labels, metric lengths and polygon areas for the active geometry. Recalculate following edits and show the matching draft or revision identity.

## Contracts and PostgreSQL

Use the [plan/revision decision](../progress/decisions/0001-plan-revision-contract.md) for units and precision. Own reusable measurement semantics here or in their shared metric-geometry owner, with renderer formatting at the edges. Reuse plan records and avoid duplicating stored geometry.

## Acceptance and follow-up

Verify known areas and dimensions, a change after editing, agreement with the corresponding 2D plan, and a defined behavior for unsupported or invalid geometry.
