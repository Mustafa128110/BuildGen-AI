
# Sequence · Validate a plan snapshot

**Status** Implemented. API coverage uses real FastAPI and disposable PostgreSQL. Chrome exercises automatic checks, captured drafts, late delivery, retry and independent comparison reports.

**Print** A4 landscape.

Participants are the designer, the Saved plans preview and validation controller, the Express proxy, FastAPI, PostgreSQL, and the deterministic F03 validator.

1. The designer opens a candidate or revision, edits a working copy, or changes its effective confirmed brief. The preview immediately clears findings from the superseded subject.
2. A saved subject requests `GET /api/v1/plans/{planId}/revisions/{revisionId}/validation`. An unedited candidate requests `GET /api/v1/plans/{planId}/candidates/{candidateId}/validation`. An edited candidate or working draft sends `POST /api/v1/plans/{planId}/validation` after a short debounce, with complete geometry, an exact brief version ID, its draft token, and applicable base and source pointers.
3. FastAPI checks the session and plan owner. POST also checks origin, request size and structure. Resolve immutable subjects and pointers within the plan and read the exact brief from that project. A stale base is allowed for draft validation. Foreign or absent resources return the scoped 404.
4. The canonical parser rejects unusable geometry with a readable structural issue and no completed design report. For usable geometry, F03 evaluates geometry and the linked brief. Use authoritative source mapping only with its exact brief. Unsupported brief content leaves geometry checks available and produces an unknown brief status.
5. Return a private, no-store report with validator version, exact subject, canonical fingerprint, brief identity and pass/fail/unknown findings. The preview accepts a response only for its current account, project, plan, snapshot, exact brief and request generation. Superseded work is canceled when possible. Late successes and errors are ignored.
6. On a request failure, the preview offers **Retry validation** for the same captured snapshot. Validation reads existing records and makes no revision or head changes. The revision save path remains a separate transaction.

Fixture A has a 10,000 × 8,000 mm plot. Under V1 the shared wall `wall-partition` and hosted zero-sill `door-kitchen` prove the required pair. V2 raises the kitchen width minimum by 1 mm. Historical reads continue to show their own stored version.

[Feature and verification](../../../features/F03-validation.md) · [Snapshot resolver](../../../../backend/buildgen_api/validation_snapshots.py) · [Acceptance tests](../../../../tests/validation/postgres/reports.test.mjs)
