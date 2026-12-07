# Application architecture

`frontend` and `backend` are separate npm packages, each with its own lockfile, TypeScript configuration and build output. The repository-root package runs cross-application checks.

## Frontend

`src/main.tsx` mounts React and the authentication context. `src/app.tsx` selects views from the feature registry. The projects, studio and sign-in aliases share their corresponding feature entry. Direct URL navigation, refreshes and query strings work through the frontend web server. See the [Vite static build guide](https://vite.dev/guide/static-deploy.html).

`src/features` contains the marketing, authentication, projects, studio, requirements and drafting features. Each feature owns its view, local state and domain logic. It exposes public entry points such as `page.ts`, `contracts.ts` and the authentication client. Global styles, animation setup and shared project contracts live under `src/styles` and `src/shared`.

`serve.mjs` runs Vite middleware in development and serves built assets in production. It forwards API and email confirmation traffic to the backend over HTTP. Before serving a member document, it asks the backend to validate the session. The React member layout also checks the session before showing a member view.

## Backend

`src/index.ts` exposes the authentication HTTP routes and dispatches them to `src/routes`. The handlers use the `src/auth/server.ts` facade for authentication, cookies and profile lookups. The Supabase client and configuration are backend-only. The SQL schema is at `backend/src/supabase_schema.sql`.

The backend validates write origins against the configured public app origin. Same-origin routing keeps browser session cookies scoped to the app while allowing the two processes to run on different hosts.

Project samples, simulated copilot proposals and drafting fixtures continue to demonstrate the academic workflows. Member data introduced later belongs behind authenticated backend routes.
