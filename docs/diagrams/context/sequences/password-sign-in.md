# Sequence diagram · Password sign-in and sign-out

**Status** · Implemented for the local development stack.  
**Print** · A4 landscape.

## Participants

Member, React sign-in form, Express server, FastAPI auth endpoints, AuthService, PostgreSQL.

## Sign-in and session

1. Member submits a username or email and password. React sends `POST /api/auth/login` to Express, which proxies it to FastAPI.
2. FastAPI checks origin and input. AuthService looks up the normalized identifier in PostgreSQL and reserves an attempt. Username and email share the same attempt bucket for a known account.
3. AuthService verifies Argon2id. A wrong or unknown identity receives the same 401 message. A rate-limited request receives 429. Neither issues a session cookie.
4. On valid credentials, AuthService creates a random token. In one transaction PostgreSQL stores the digest, retires any prior session from this browser, and clears the login attempt bucket. FastAPI returns an HTTP-only cookie and a password-free user summary.
5. React navigates to the requested member page. Express calls `HEAD /api/auth/session` with the cookie. FastAPI validates the stored digest and expiration. Express serves the page on success and redirects anonymous or expired sessions to sign-in.

## Sign-out

React sends `POST /api/auth/logout`. PostgreSQL deletes the session digest and FastAPI expires the cookie. Reusing that token receives 401. Email ownership, email codes, and recovery are outside this workflow.

## Evidence

[Auth handoff](../../../features/authentication.md) · [API endpoints](../../../../backend/buildgen_api/api.py) · [Session checks](../../../../tests/auth/postgres/session.test.mjs)
