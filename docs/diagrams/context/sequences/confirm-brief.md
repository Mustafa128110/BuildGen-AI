# Sequence diagram · Confirm and reopen a brief

**Scope:** Implemented F02 workflow. See the [feature handoff](../../../features/F02-requirements.md) for verification evidence.

**Print:** A4 landscape.

Use Designer, React, FastAPI, and PostgreSQL lifelines. The web server forwards same-origin API traffic and checks the member session on navigation.

1. The designer opens an owned project through Studio or Saved plans. React requests the project and its confirmed versions. FastAPI resolves the session and reads only the owner's project.
2. React keeps raw draft fields in memory and optionally recovers them from account-and-project scoped tab storage. **Review brief** validates and renders the canonical payload locally. The designer may return to editing without an API write.
3. **Confirm version** sends `POST /api/v1/projects/{projectId}/brief-versions` with `schemaVersion: 1` and a UUID `confirmationId`. React preserves the reviewed input and disables repeat clicks while the request is pending.
4. FastAPI checks session, mutation origin, canonical fields and ownership. PostgreSQL appends one immutable JSONB row with its own ID and timestamp. The confirmation UUID is unique within the project. The response is `201` with the assigned version.
5. Use alternate branches for invalid fields, unauthorized access and unavailable storage. React retains the draft. If the first success response was lost, a retry with the same confirmation UUID and payload returns the same row with `200`. Reusing the UUID for a different payload yields `409 confirmation_conflict`.
6. React clears its recovery record after a verified success and displays the returned ID and timestamp. Reopening reads `GET /api/v1/projects/{projectId}/brief-versions/{versionId}` under the same owner check. Revising creates a working copy. A new explicit confirmation uses a new operation.
7. Geometry and revision writes are separate. Each later plan save names one confirmed brief from that same project and sends its own revision payload.

[Contract](../../../../backend/buildgen_api/brief_contracts.py) · [Routes](../../../../backend/buildgen_api/revision_routes.py) · [Store](../../../../backend/buildgen_api/revision_store.py) · [Retry migration](../../../../backend/migrations/0004_brief_confirmation.sql) · [Fixture](../../../../tests/requirements/fixtures/canonical.json)
