# ERD · PostgreSQL data model

**Status** · Authentication and project/revision storage are implemented.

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

Show the plan-to-revision history separately from the plan's optional head pointer. Geometry elements are embedded in the snapshot. The runtime role can append revisions and brief versions and update the head pointer. Candidate, report, and artifact persistence is planned.

## Evidence

[Authentication migration](../../../backend/migrations/0001_auth.sql) · [Username migration](../../../backend/migrations/0002_account_usernames.sql) · [Project and revision migration](../../../backend/migrations/0003_plan_revisions.sql)
