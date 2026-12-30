# ERD · PostgreSQL data model

**Status** · Authentication, project/revision storage and candidate schema are implemented. F01 database acceptance passed on the disposable PostgreSQL 18.7 stack.

**Print:** A4 landscape.

## Implemented authentication schema

| Table | Keys and relationships |
| --- | --- |
| `buildgen_auth.accounts` | UUID `id` primary key. Normalized `email` and `username` have separate unique constraints. Username is required for new registration and nullable for legacy rows. Stores the password hash, display name, organization, and creation time. |
| `buildgen_auth.sessions` | 32-byte `token_digest` primary key. Required `account_id` foreign key to accounts with cascade delete. One account has zero or many sessions. `expires_at` controls validity. |
| `buildgen_auth.attempts` | 32-byte `key` primary key for the action/address bucket, plus counter and expiration. Independent of accounts so throttling also covers unknown addresses. |

## Implemented project and revision schema

| Table | Keys and relationships |
| --- | --- |
| `buildgen_design.projects` | UUID `id` primary key. `owner_id` references one auth account. One account can own many projects. |
| `buildgen_design.brief_versions` | UUID `id` primary key and composite unique key `(project_id, id)`. Each version belongs to one project and stores confirmed requirements as JSONB. |
| `buildgen_design.plans` | UUID `id` primary key and composite unique key `(project_id, id)`. A project can hold many plans. Nullable `head_revision_id` uses `(id, head_revision_id)` to reference a revision in the same plan. |
| `buildgen_design.plan_revisions` | UUID `id` primary key, unique `(plan_id, id)` and `(plan_id, revision_number)`. Composite keys tie the revision to one plan and one brief in the same project. `(plan_id, parent_revision_id)` references the previous revision and is null only for the first save. `author_id` references one auth account. Geometry is JSONB. |

Show the plan-to-revision history separately from the plan's optional head pointer. Geometry elements are embedded in the snapshot. The runtime role can append revisions and brief versions and update the head pointer. Future full validation report and artifact persistence are planned.

## Evidence

[Authentication migration](../../../backend/migrations/0001_auth.sql) · [Username migration](../../../backend/migrations/0002_account_usernames.sql) · [Project and revision migration](../../../backend/migrations/0003_plan_revisions.sql)

## F01 candidate entities

Migration 0005 defines `floor_plan_candidates`. Each candidate belongs to one project, plan and exact brief through scoped foreign keys. It optionally references the original base revision in that plan. The request UUID is unique per plan. Geometry, room mapping, checks and provenance are JSONB. Candidates are append-only for `buildgen_app`. Migration 0006 expands the candidate method check to `fixture`, `prompted`, `retrieved` and `resplan`. Chat draft recovery is in the browser tab and has no table.

A revision optionally references a source through the composite key `(project_id, plan_id, brief_version_id, candidate_id)`. Multiple saved revisions may cite one immutable source. A candidate can exist without a revision citing it. A plan's head continues to point to a revision.

[Migration 0005](../../../backend/migrations/0005_floor_plan_candidates.sql) · [Migration 0006](../../../backend/migrations/0006_resplan_candidate_method.sql) · [F01 evidence](../../features/F01-generation.md)
