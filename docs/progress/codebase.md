# Current code map

## Runtime

| Entry point | Connections |
| --- | --- |
| [Compose](../../compose.yaml) | Builds the [frontend image](../../frontend/Dockerfile) and [backend image](../../backend/Dockerfile). Starts PostgreSQL with a named volume and [first-start role setup](../../docker/postgres/01-app-role.sql), then runs [versioned migrations](../../backend/migrations/apply.sql) before the API starts. |
| [React startup](../../frontend/src/main.tsx) | Mounts [App](../../frontend/src/app.tsx). The [route registry](../../frontend/src/lib/feature-registry.ts) identifies the page and its public or member status. |
| [Frontend server](../../frontend/serve.mjs) | Serves built React and proxies API requests to FastAPI. Member page requests check the session API before HTML is served. |
| [Python launcher](../../backend/buildgen_api/__main__.py) | Loads runtime configuration and starts the [FastAPI app](../../backend/buildgen_api/api.py). |
| [Auth UI and API](../features/authentication.md) | Maps the sign-in form, browser client, member guard, API endpoints, service and database store. Other features use the verified account at the API boundary. |
| [Custom design requirements](../features/F02-requirements.md) | Studio and Saved plans link to the member route `/requirements`. It reviews local drafts and uses the project client for explicit confirmation and exact reopen. |
| [Saved plans and revisions](../features/projects-revisions.md) | Studio links to the member-only `/plans` workspace. It opens the shared requirements workflow and selects a confirmed brief for each plan save. It edits canonical geometry drafts and saves or reads immutable revisions through `/api/v1` and PostgreSQL. The handoff maps each layer and the branch's verification. |
| [Studio saved-plan editor](../features/F05-editor.md) | `/studio?plan=<id>` and `/cad?plan=<id>` open the current canonical head. The sheet consumes the existing revision client, SVG projection, and F03 controller. Studio owns gesture, active snapshot and history. |
| [Studio 3D AXO](../features/F06-visualization.md) | The saved editor sends its committed active snapshot to the lazy-loaded scene builder and WebGL 2 viewer. Camera and scene data live in the browser. Open and save use the saved-plan editor's revision client. |
| [Studio room measurements](../features/F07-measurements.md) | The saved editor resolves the selected room from its committed active snapshot. The F07 model and display formatter supply the inspector and mobile Findings drawer. |

Frontend package changes belong in [package.json](../../frontend/package.json) and its lockfile. Python packages belong in [requirements.txt](../../backend/requirements.txt). Deployment and feature documentation can link these sources rather than duplicating dependency lists.

Use the [feature index](../features/index.md) for paths and symbols inside each feature, the [test guide](../../tests/README.md) for verification commands, and the [diagram index](../diagrams/index.md) for separately scoped diagram inputs.

## F01 generation

[Studio](../../frontend/src/features/studio/studio-page.tsx) links directly to Saved plans from **Generate floor plan**. **Draft with chat** opens the [optional design assistant](../../frontend/src/features/studio/design-studio.tsx). It uses the [Qwen design chat API](../../backend/buildgen_api/design_chat.py) and passes the unconfirmed suggestion through the [F02 draft handoff](../../frontend/src/features/requirements/draft-handoff.ts). Both routes use Requirements to confirm and Saved plans to generate, validate, adopt and save.

Studio's Copilot links to the [Saved plans entry](../../frontend/src/features/plan-revisions/page.tsx). [The F01 controller](../../frontend/src/features/plan-revisions/generation/use-generation.ts) and [client](../../frontend/src/features/plan-revisions/generation/client.ts) connect review and adoption to the versioned API via Express. [FastAPI candidate routes](../../backend/buildgen_api/revision_routes.py) dispatch to the [F01 use case](../../backend/buildgen_api/generation.py), provider and catalogue. [Migration 0005](../../backend/migrations/0005_floor_plan_candidates.sql) adds source storage and optional revision links. [F01 handoff](../features/F01-generation.md) records verification coverage.

The optional [ResPlan worker](../../tooling/serve-resplan.py) serves the trained model archive over HTTP. The [ResPlan adapter](../../backend/buildgen_api/resplan_layout.py) translates confirmed briefs and validates metric polygon returns. [Migration 0006](../../backend/migrations/0006_resplan_candidate_method.sql) registers the provider's candidate method. [ResPlan run commands](../features/F01-generation.md#local-resplan-provider)

## F03 floor plan validation

[Saved plans](../../frontend/src/features/plan-revisions/plan-editor.tsx) validates independent candidate, working/saved and comparison previews. The [browser controller](../../frontend/src/features/plan-revisions/validation-request.ts) keeps requests scoped to the captured subject. The [plan router](../../backend/buildgen_api/revision_routes.py) resolves stored subjects or validates drafts through [F03](../../backend/buildgen_api/floor_plan_validation.py). F01 eligibility and revision compatibility warnings reuse its predicates. [F03 handoff and API](../features/F03-validation.md)
