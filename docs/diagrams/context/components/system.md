# Component diagram · Current BuildGen runtime

**Status** Current runtime with PostgreSQL-backed authentication, F01–F03, revisions and Studio saved-plan editing.

**Print** A4 landscape.

- **Browser SPA, React/Vite.** Renders public and member views. Saved plans links to the project-scoped requirements editor, the exact selected brief, and Studio for a persisted plan head. Studio and the `/cad` alias open canonical revisions via the project client. The Studio SVG uses the Saved plans drawing projection and keeps committed geometry and edit history in the tab. Both views show F03 validation through the same browser request controller.
- **Frontend web server, Express.** Serves assets and HTML, forwards `/api/*` and `/auth/confirm` to FastAPI, and gates member pages through `HEAD /api/auth/session`.
- **FastAPI.** Auth routes issue and revoke sessions. The revision router resolves the account through the auth service, validates brief and geometry JSON, and calls the revision store. F03 validates exact confirmed briefs and canonical revision or working snapshots using the existing owner-scoped paths. The API connects to PostgreSQL as the limited `buildgen_app` role.
- **PostgreSQL.** Stores authentication, projects, confirmed briefs, immutable candidates and immutable revisions on the named volume. A one-shot migration container applies the schema as the administrator before API startup.

Connect browser → Express → FastAPI → PostgreSQL and migration service → PostgreSQL. Show denied member requests redirecting to sign-in. The brief confirmation and exact read path is detailed in the [confirmation sequence](../sequences/confirm-brief.md).

[React entry](../../../../frontend/src/main.tsx) · [Frontend server](../../../../frontend/serve.mjs) · [FastAPI routes](../../../../backend/buildgen_api/api.py) · [Compose](../../../../compose.yaml) · [Studio evidence](../../../features/F05-editor.md)

## F01 candidate creation

Studio's sample Copilot links to Saved plans. The React review uses the F01 controller and typed client through Express to the authenticated FastAPI candidate routes. F01 resolves the exact F02 brief and authorizes the plan through the revision store. The provider interface has an authored fixture and a gated Qwen transport. The rectangle adapter validates provider output. The fallback catalogue evaluates frozen geometry against the confirmed brief. F01 writes an immutable source through its candidate store. The revision store owns the optional source reference and head transaction. The designer reviews and adopts in Saved plans, then explicitly saves the first candidate-linked revision before editing it in Studio.

[F01 evidence](../../../features/F01-generation.md) · [F03 evidence](../../../features/F03-validation.md)
