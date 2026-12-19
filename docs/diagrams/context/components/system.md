# Component diagram · Current BuildGen runtime

**Status** · Current Compose stack with PostgreSQL-backed authentication, F02 and revisions.

**Print:** A4 landscape.

- **Browser SPA, React/Vite.** Renders public and member views and sends same-origin requests to `/api/auth/*`. Studio links to `/requirements` and Saved plans. Saved plans links to the project-scoped requirements editor and the exact selected brief. Both use the public project client under `/api/v1`. React holds unconfirmed brief input in tab storage and renders geometry from the active draft or selected revision.
- **Frontend web server, Express.** Serves assets and HTML, forwards `/api/*` and `/auth/confirm` to FastAPI, and gates member pages through `HEAD /api/auth/session`.
- **FastAPI.** Auth routes issue and revoke sessions. The revision router resolves the account through the auth service, validates brief and geometry JSON with their respective contracts, and calls the revision store. The API connects to PostgreSQL as the limited `buildgen_app` role.
- **PostgreSQL.** Stores authentication, projects, confirmed briefs and immutable revisions on the named volume. A one-shot migration container applies the schema as the administrator before API startup.

The brief confirmation and exact read path is detailed in the [confirmation sequence](../sequences/confirm-brief.md). Connect browser → frontend web server → FastAPI → PostgreSQL, plus migration service → PostgreSQL. Show denied member requests redirecting to sign-in.

## Evidence

[React entry](../../../../frontend/src/main.tsx) · [Frontend server](../../../../frontend/serve.mjs) · [FastAPI routes](../../../../backend/buildgen_api/api.py) · [Compose](../../../../compose.yaml)
