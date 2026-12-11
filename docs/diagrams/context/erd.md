# ERD · PostgreSQL data model

**Status** · Authentication tables are implemented. Project and plan storage below is planned.  
**Print:** A4 landscape.

## Implemented authentication schema

| Table | Keys and relationships |
| --- | --- |
| `buildgen_auth.accounts` | UUID `id` primary key. Normalized `email` and `username` have separate unique constraints. Username is required for new registration and nullable for legacy rows. Stores the password hash, display name, organization, and creation time. |
| `buildgen_auth.sessions` | 32-byte `token_digest` primary key. Required `account_id` foreign key to accounts with cascade delete. One account has zero or many sessions. `expires_at` controls validity. |
| `buildgen_auth.attempts` | 32-byte `key` primary key for the action/address bucket, plus counter and expiration. Independent of accounts so throttling also covers unknown addresses. |

## Planned project relationships

| Target record | Relationship to verify in the eventual migration |
| --- | --- |
| Account or member | A verified session supplies the account ID. Project ownership and author relationships need their own migrations. |
| Project | May contain multiple confirmed briefs and plans. |
| Confirmed brief version | Belongs to a project. A revision records the brief that guided its plan. |
| Floor plan | Belongs to a project. Has a current revision after the first successful save. |
| Plan revision | Belongs to a plan and may reference a parent from the same plan. Stores the versioned geometry snapshot. |
| Candidate | References the input brief and base revision when relevant. |
| Report or artifact | References the saved revision used for a persistent check, export or estimate. |

Use migrations to fill in actual table names, keys, uniqueness and delete behavior. Show JSON geometry elements in the geometry view unless the migration explicitly stores them as tables.

## Evidence

[Authentication migration](../../../backend/migrations/0001_auth.sql) · [Username migration](../../../backend/migrations/0002_account_usernames.sql) · [Plan decision](../../progress/decisions/0001-plan-revision-contract.md) · [Projects and revisions](../../features/projects-revisions.md) · [Account status](../../features/authentication.md)
