# F04 · Automatic floor plan repair

**Milestone:** FYP-I preview / FYP-II completion  
**Status:** Planned.

## Current code map

[Studio controller](../../frontend/src/features/studio/use-studio.ts) manages a simulated diff. [proposeStudioChange](../../frontend/src/features/studio/services/copilot.ts) handles preset control changes. It is a UI reference for review behavior.

## Target user workflow

Start with one supported defect and a bounded repair. Show what changed, revalidate the proposal, and require approval before adoption. Unsupported defects, infeasible models and timeouts remain unresolved. Consider OR-Tools CP-SAT after confirming the first supported repair.

## Contracts and PostgreSQL

Use F03 checks and the [plan/revision decision](../progress/decisions/0001-plan-revision-contract.md). Preserve the source revision, proposed differences, solver/version and before/after check results. Define any repair-run and candidate storage in the feature migration. Reuse the revision save contract to apply approved geometry.

## Acceptance and follow-up

Test one repaired fixture, no unrelated geometry changes, and rejected or timed-out proposals leaving the base unchanged. Test approval against the expected base and record solver settings and limitations.
