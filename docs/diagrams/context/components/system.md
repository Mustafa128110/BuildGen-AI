# Component diagram · Current BuildGen runtime

**Status** · Current Compose stack with PostgreSQL-backed password authentication.  
**Print:** A4 landscape.

- **Browser SPA, React/Vite.** Renders public and member views and sends same-origin requests to `/api/auth/*`. Studio, catalogue and requirements interactions use browser state.
- **Frontend web server, Express.** Serves assets and HTML, forwards `/api/*` and `/auth/confirm` to FastAPI, and gates member pages through `HEAD /api/auth/session`.
- **FastAPI.** Auth routes validate the request, use the auth service and store, and send or clear the session cookie. The API connects to PostgreSQL as the limited `buildgen_app` role.
- **PostgreSQL.** Stores accounts, session token digests and attempt windows on the named volume. A one-shot migration container applies the schema as the administrator before API startup.

Connect browser → frontend web server → FastAPI → PostgreSQL, plus migration service → PostgreSQL. Show denied member requests redirecting to sign-in.

## Evidence

[React entry](../../../../frontend/src/main.tsx) · [Frontend server](../../../../frontend/serve.mjs) · [FastAPI routes](../../../../backend/buildgen_api/api.py) · [Compose](../../../../compose.yaml)
