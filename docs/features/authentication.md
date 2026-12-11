# Authentication and account access

**Status** · PostgreSQL-backed password registration, sign-in, session checks and sign-out are implemented for local development. Email ownership and OTP remain a separate owner-led feature.

## Current code map

| Path and entry | Responsibility |
| --- | --- |
| [Auth page](../../frontend/src/features/auth/auth-page.tsx) and [useAuthPage](../../frontend/src/features/auth/use-auth.ts) | Username or email sign-in and registration. The form presents a red alert and marks the field returned by the API. |
| [AuthProvider](../../frontend/src/features/auth/client/provider.tsx) and [authRequest](../../frontend/src/features/auth/client/request.ts) | Browser session state and same-origin requests. |
| [serve.mjs](../../frontend/serve.mjs) and [MemberLayout](../../frontend/src/features/auth/member-layout.tsx) | Member-route guards. |
| [create_app](../../backend/buildgen_api/api.py) | Owns request origin and input checks, response statuses and session cookies. |
| [AuthService](../../backend/buildgen_api/auth.py) | Owns password hashing, session identity and expiration, and attempt limits. |
| [Auth store](../../backend/buildgen_api/auth_store.py) and [connection](../../backend/buildgen_api/database.py) | Own parameterized PostgreSQL queries and transaction boundaries. |
| [Migration 0001](../../backend/migrations/0001_auth.sql) and [migration 0002](../../backend/migrations/0002_account_usernames.sql) | Create accounts, sessions and attempt limits. Add a case-normalized unique username while preserving existing email-only accounts. |

## Changes delivered

Registration now has one validation policy in [validation.py](../../backend/buildgen_api/validation.py). The API sends short messages with a field name for invalid inputs (400) or a duplicate username or email (409). PostgreSQL unique constraints make the result safe when requests race. A failed signup never updates the existing account. Existing accounts with no username can still sign in by email, and their existing passwords remain valid.

- Usernames use 3–30 ASCII letters, numbers or underscores and start with a letter. Normalize for comparison and storage. Display names support ordinary names with spaces, accents and punctuation, require a letter, and reject markup and control characters.
- New email addresses need a single `@`, a valid dot-separated local part, and a dotted domain with valid labels. Normalize case for login and uniqueness. This check covers syntax. Email delivery and ownership are OTP work.
- New passwords retain the 15-character minimum and must contain eight letters, an ASCII digit and an ASCII punctuation symbol. Keep the existing 128-unit bound used by the browser and preserve whitespace in the password. Apply the composition rule during registration; login verifies stored password hashes.

## Contracts and PostgreSQL

The browser uses the existing `/api/auth/register`, `login`, `session` and `logout` paths. Registration requires a username and email. Login accepts either in `identifier` and still understands the earlier email field. Incorrect credentials return a generic response. Duplicate registration responses intentionally identify the conflicting field.

Passwords use Argon2id because its time and memory costs make offline guessing expensive. bcrypt is a mature alternative with a tunable work factor and a common 72-byte input limit. Argon2id fits the project's long Unicode passphrases. [OWASP password storage](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html)

PostgreSQL stores only a SHA-256 digest of each random 256-bit session token. The browser keeps the raw token in an HTTP-only, SameSite=Lax cookie, with Secure in HTTPS or production mode. FastAPI hashes the cookie and looks up an unexpired row. The random token has enough entropy for a fast digest. Sign-in rotates the presented session and logout revokes it. Sessions expire after 12 hours, or 30 days with “Keep me signed in.” Rate limits allow 10 login or five registration attempts per 15-minute window; a known account's username and email share the login bucket. [OWASP session token storage](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html)

The [migration runner](../../backend/migrations/apply.sql) applies versioned changes transactionally and skips recorded versions. Compose runs it as the administrator before starting the API. The runtime role cannot migrate tables.

## Acceptance and follow-up

[Unit and no-database tests](../../tests/auth) cover field validation, readable error contracts and fail-closed behavior. The [PostgreSQL and browser tests](../../tests/auth/postgres) exercise field highlighting, simultaneous username claims, case-insensitive duplicates, alias throttling, login, route protection, rotation, and logout. Follow the [test guide](../../tests/README.md) for exact commands.

`npm test`, `npm run lint`, and all five cases in `npm run test:auth-postgres` passed. The PostgreSQL/browser suite used a disposable Compose volume and verified the red alert and field border. Migration 2 is applied on the local BuildGen stack.


The owner-led OTP feature should define enrollment and recovery rules, wire delivery, and add verification before email ownership is used for access or account recovery. The reserved OTP and confirmation paths create no session. Future project data routes need ownership checks using the server-verified account ID.
