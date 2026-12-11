# F10 · AI-assisted design alternatives

**Milestone:** FYP-I two-candidate preview / FYP-II completion  
**Status:** Planned.

## Current code map

[Studio copilot](../../frontend/src/features/studio/services/copilot.ts) provides an existing local proposal interaction. It does not produce alternative canonical plans.

## Target user workflow

Generate or retrieve two separately editable candidates against the same confirmed brief. Compare legal geometry checks, area and adjacency using common rules. Keep method/provenance visible and require explicit adoption.

## Contracts and PostgreSQL

F10 owns comparison orchestration and presentation. Reuse F01 candidate creation, F03 checks and F07 measurements. Keep the brief and criterion versions aligned. Reuse candidate records; justify separate comparison storage only if the approved workflow requires it.

## Acceptance and follow-up

Verify that both candidates use the same brief version, metrics are comparable, edits do not leak across candidates, and unavailable or invalid candidates are identified without silently changing the criteria.
