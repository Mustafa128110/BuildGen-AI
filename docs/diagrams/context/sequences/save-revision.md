# Sequence diagram · Save a plan revision

**Status:** planned F05 and project persistence workflow. Names below identify roles. Use actual routes and symbols when implemented.  
**Print:** A4 landscape.

## Participants

Designer, React Studio editor, FastAPI revision route, revision use case, PostgreSQL.

## Messages and branches

1. Designer requests Save from the editor. The editor submits the draft geometry, schema version and expected base revision via the feature API.
2. FastAPI authenticates the user, enforces project access and validates the request before calling the revision use case.
3. The use case compares the expected base to the stored head. For a matching base, it writes a new immutable revision and updates the head in the same PostgreSQL transaction.
4. On success, the API returns the new saved identity. The editor labels that revision as saved. Reopen retrieves the saved plan through the project/revision interface.
5. If the base is stale, no new head is committed. The API returns a recoverable conflict and the editor offers the approved recovery action.

The exact endpoint, transaction method and response payload are pending the [plan and revision decision](../../../progress/decisions/0001-plan-revision-contract.md).

## Evidence

[Editor feature](../../../features/F05-editor.md) · [Projects and revisions feature](../../../features/projects-revisions.md)
