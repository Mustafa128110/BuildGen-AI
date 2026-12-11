# F01 · Natural-language floor plan generation

**Milestone:** FYP-I core  
**Status:** Existing simulated UI. Generation and retrieval are planned.

## Current code map

[Studio controller](../../frontend/src/features/studio/use-studio.ts) and [proposeStudioChange](../../frontend/src/features/studio/services/copilot.ts) take text and return local viewport/control changes. [Studio unit tests](../../tests/studio/unit/copilot.test.mjs) verify that simulation.

## Target user workflow

From the confirmed brief, request generation, display the method and validation status, and let the user review and adopt an editable candidate. Through a narrow provider interface, use compatible, visibly labelled retrieval when prompted generation fails or is unavailable. Validate provider output at the plan schema boundary before review.

## Model and candidate format

Use the selected Qwen2.5-7B-Instruct checkpoint for the prompted baseline and planned cloud fine-tuning. Start with a compact candidate format containing labelled room polygons and, if needed, explicit connection intent. Decode coordinates and assign stable application IDs at the adapter boundary. Take the plot and hard requirements from the confirmed brief. Only infer walls or openings where the mapping is supported, and surface unresolved details to the reviewer.

Compare candidate coordinate grids on the approved data release before training. Evaluate retrieval, prompted 7B and fine-tuned 7B on the same held-out briefs, and report raw and repaired candidates separately. The [plan and revision decision](../progress/decisions/0001-plan-revision-contract.md) governs editable and saved geometry.

## Contracts and PostgreSQL

F02 owns the confirmed brief contract. F01 owns candidate creation and provenance, including brief version, provider/method and candidate identity. F03 owns checks, and [projects and revisions](projects-revisions.md) owns adoption into revision history. Define candidate persistence in a standalone PostgreSQL migration when the workflow needs it.

## Acceptance and follow-up

Test valid output, malformed output, unavailable provider, compatible fallback, and approval before adoption. Keep labelled retrieval and mocked provider cases deterministic. Report research model performance separately. Open decisions include provider access, provenance fields, dataset permissions, and timeout behavior.
