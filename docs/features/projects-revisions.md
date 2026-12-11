# Projects and plan revisions

**Milestone:** FYP-I foundation.  
**Status:** existing project catalogue and Studio handoff. PostgreSQL-backed project and revision operations are planned.

## Current code map

- `/dashboard` and `/projects` use [ProjectsPage](../../frontend/src/features/projects/projects-page.tsx) and [useProjects](../../frontend/src/features/projects/use-projects.ts). Project creation updates React state.
- [Project operations](../../frontend/src/features/projects/model/operations.ts) own filtering, sorting and sample creation logic. The [shared project contract](../../frontend/src/shared/contracts/project.ts) resolves sample project identity for Studio.
- The [feature browser suite](../../tests/features/browser/workflows.test.mjs) covers catalogue changes and local handoff. The [FastAPI app](../../backend/buildgen_api/api.py) has auth routes at this baseline.

## Target contracts and data

Own project authorization, plan identity, immutable revision creation, head lookup, and save/reopen. Design project, plan, revision and brief-version storage against the [canonical plan decision](../progress/decisions/0001-plan-revision-contract.md) before creating the migration. A feature adding these write paths must prove that the base check, revision insert and head update are atomic. Capture the response that allows a stale editor to recover.

Adoption and F05 editing should use the same save boundary. F06–F09 and costing use the revision identity and geometry without managing project history.

## Acceptance and follow-up

Prove that authorized users can create and reopen a project, and that unauthorized users cannot access someone else's project. Verify exact geometry on reopen, unchanged previous revisions, and concurrent saves in PostgreSQL. Decide migration lineage, identity mapping and the public revision/conflict representation before declaring the workflow complete.
