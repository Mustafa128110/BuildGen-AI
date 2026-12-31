# Separate, feature-owned tests

From the repository root, install root and frontend dependencies with `npm ci` and `npm --prefix frontend ci`. Set up the Python backend with its [requirements](../backend/requirements.txt) as shown in the [project README](../README.md). Use Node 24+ and Python 3.11+. Browser suites need Chrome. Set `CHROME_PATH` if it differs from the default Windows location.

| Directory | Coverage |
| --- | --- |
| `auth/unit` | FastAPI configuration and input validation in Python, plus React route and return-path checks in Node. |
| `auth/integration` | Auth request protections, unavailable responses, and legacy cookie expiry through the real frontend proxy. |
| `auth/browser` | Sign-in error feedback and protected-route denial without a configured database. |
| `auth/postgres` | Field feedback, duplicate and concurrent registration, username/email sign-in, attempt limits, cookie rotation and revocation, and a browser register → Studio → logout workflow against PostgreSQL. |
| `projects/unit` | Filtering, sorting and creation without input mutation. |
| `studio/unit` | Proposal rules, canonical room edits and F06 scene geometry. |
| `requirements/unit` | Structured draft rules, exact decimal conversion, stable room identities and recovery isolation. |
| `requirements/postgres` | Confirmation and replay, exact reopening, version and revision links, legacy upgrade, storage recovery and Chrome acceptance. |
| `drafting/unit` | Snapping, distance and area semantics. |
| `plan-revisions/unit` | Geometry validation and cross-runtime fixture use, plus stable wall and opening IDs during edits. |
| `plan-revisions/postgres` | Ownership, brief version isolation, immutable history, concurrent saves, and 2D and 3D Studio workflows on Chrome. |
| `shared/unit` | Project identity handoff, immutable catalogue and unknown IDs. |
| `features/browser` | Marketing and login, the expected 404 for the retired About route, projects/studio/requirements interactions, aliases and mobile routes. |
| `features/postgres` | One signed-in browser workflow using the real ResPlan worker, exact brief and candidate provenance, the Studio editor, WebGL 2 and immutable revisions. |
| `platform` | Runtime separation, frontend boundaries, dependency cycles, route registry and active UI baselines. |
| `support`, `features/support`, `platform/support` | Test-only loaders, server lifecycle, loopback member-session fixture and analyzers. |
| `artifacts` | Git-ignored generated screenshots. |

```powershell
npm test                       # full sequence, builds before HTTP/browser suites
npm run test:backend           # Python auth configuration and validation
npm run test:auth              # frontend auth unit and platform checks
npm run test:features          # feature/shared domain tests
npm run test:geometry          # Python geometry validation and TypeScript edits
npm run test:boundaries        # source graph + negative cases
npm run build                 # boundary gate + production build
npm run test:auth-flow         # needs frontend build and installed Python dependencies
npm run test:auth-browser      # needs frontend build, Python dependencies and Chrome
npm run test:features-browser  # needs frontend build, Python dependencies and Chrome
npm run lint
```

The default test command also runs F01 and F03 unit coverage, including provider failures and validation report correlation. The default auth HTTP and browser suites launch FastAPI behind the frontend server with its database connection disabled to verify failure behavior. Feature browser tests use a loopback, test-only session fixture. Run the separate PostgreSQL suite against a disposable Compose stack so fixture accounts stay outside the development database.

### Live ResPlan core workflow

Use the [trained worker setup](../docs/features/F01-generation.md#local-resplan-provider). Start the worker on a bind address reachable by Docker, using the same temporary `BUILDGEN_RESPLAN_TOKEN` as the API. Start the disposable F03 Compose stack on port 3101 in ResPlan mode. The port and test volume must be free before starting.

```powershell
$env:POSTGRES_PASSWORD = 'core-live-test-postgres'
$env:BUILDGEN_DB_PASSWORD = 'core-live-test-app'
$env:BUILDGEN_GEOMETRY_TEST_ORIGIN = 'http://localhost:3101'
$env:BUILDGEN_F03_GENERATION_MODE = 'resplan'
$env:BUILDGEN_RESPLAN_ENDPOINT = 'http://host.docker.internal:8765/v1/layouts'
$env:BUILDGEN_RESPLAN_SERVING_RELEASE = 'resplan-70-30-native-ranked'
docker compose -p buildgen-f03-test -f compose.yaml -f tests/validation/postgres/compose.test.yaml up --build -d --wait
npm run test:core-live
docker compose -p buildgen-f03-test -f compose.yaml -f tests/validation/postgres/compose.test.yaml down -v
```

The test requires a real `resplan` candidate. It checks the confirmed entrance target, validation, explicit adoption before save, stable brief and candidate links, a translated room with undo and redo, bounding measurements, rendered orbit, and exact reopening with the parent snapshot intact. The separate auth suite verifies browser registration, login and logout.

### PostgreSQL auth acceptance

Save the following override as `.cache/auth-test.yaml` and keep that directory out of Git. Use an unused loopback port if 3100 is busy, changing all three port references below.

```yaml
services:
  api:
    environment:
      APP_ORIGIN: http://localhost:3100
  web:
    ports: !override
      - "127.0.0.1:3100:3000"
volumes:
  pgdata:
    external: false
    name: buildgen-auth-test-pgdata
```

```powershell
docker compose -p buildgen-auth-test -f compose.yaml -f .cache/auth-test.yaml up --build -d --wait
$env:BUILDGEN_AUTH_TEST_ORIGIN = 'http://localhost:3100'
npm run test:auth-postgres
docker compose -p buildgen-auth-test -f compose.yaml -f .cache/auth-test.yaml down -v
```

The cleanup command removes the disposable project's test volume. Keep the test override in both commands so the test stack uses its own volume. The tests leave no accounts in the normal BuildGen volume.

If a restricted test runner prevents Chrome from initializing its sandbox, set `CHROME_NO_SANDBOX=1` for the local browser suites.

### PostgreSQL revision acceptance

Copy the auth override above to `.cache/geometry-test.yaml`. In that copy, use port `3101` in both service settings and the volume name `buildgen-geometry-test-pgdata`. Use an unused Compose project name and a separate test volume. Keep both Compose files in the cleanup command.

```powershell
docker compose -p buildgen-geometry-test -f compose.yaml -f .cache/geometry-test.yaml up --build -d --wait
$env:BUILDGEN_GEOMETRY_TEST_ORIGIN = 'http://localhost:3101'
npm run test:geometry-postgres
docker compose -p buildgen-geometry-test -f compose.yaml -f .cache/geometry-test.yaml down -v
```

The suite writes disposable accounts, projects, brief versions, and revisions. The shared two-room fixture is also available through the browser's example action.

### F06 visualization acceptance

Use the [revision acceptance stack](#postgresql-revision-acceptance) and test-only Compose passwords. Run from the repository root.

```powershell
npm test
npm run lint
npm run test:f06

$env:POSTGRES_PASSWORD = 'f06-disposable-postgres'
$env:BUILDGEN_DB_PASSWORD = 'f06-disposable-app'
$env:BUILDGEN_GEOMETRY_TEST_ORIGIN = 'http://localhost:3101'
docker compose -p buildgen-geometry-test -f compose.yaml -f .cache/geometry-test.yaml up --build -d --wait
npm run test:geometry-postgres
docker compose -p buildgen-geometry-test -f compose.yaml -f .cache/geometry-test.yaml down -v
```

The Compose build verifies the production frontend image. The [authored scene fixture](studio/unit/scene-builder.test.mjs) runs without a browser. The [browser suite](plan-revisions/postgres/browser.test.mjs) reads WebGL 2 pixels, captures `tests/artifacts/studio/saved-plan-3d.png`, and checks exact revision data and counts through disposable PostgreSQL. Positive 3D tests use Chrome's SwiftShader with an explicit WebGL 2 assertion. On runners that need `CHROME_NO_SANDBOX=1`, the WebGL 2 launch omits `--disable-gpu`. Failure cases block WebGL 2 initialization or explicitly lose a working context.

The direct PostgreSQL checks default to Compose project `buildgen-geometry-test` with `.cache/geometry-test.yaml`. When reusing another disposable stack, set `BUILDGEN_GEOMETRY_TEST_COMPOSE_PROJECT` and `BUILDGEN_GEOMETRY_TEST_COMPOSE_OVERRIDE` to its Compose project and override. [F06 handoff](../docs/features/F06-visualization.md)

`platform/fixtures/ui-baseline.json` keeps original static-file hashes. `ui-markup-baseline.json` keeps original JSX fingerprints and their destination files, normalizing line endings and trailing formatting whitespace. Imports, controllers and locations can change without hiding markup regressions. Static hashes are from before the split. JSX fingerprints account for native links and React loading wrappers.

### F02 brief acceptance

Use the geometry override above and start with a fresh disposable volume. These commands apply the migration runner through version 3 from the F02 branch point, seed the authored legacy brief and linked geometry revision, and then start the current Compose stack so migration 0004 upgrades that data. Run from the repository root.

```powershell
npm test
npm run lint
npm run test:f02
docker compose -p buildgen-geometry-test -f compose.yaml -f .cache/geometry-test.yaml up -d --wait db
git show b4a1a2b:backend/migrations/apply.sql | docker compose -p buildgen-geometry-test -f compose.yaml -f .cache/geometry-test.yaml run --rm --no-deps -T -w /migrations migrate psql -X -w -f -
node tests/requirements/postgres/seed-legacy.mjs
docker compose -p buildgen-geometry-test -f compose.yaml -f .cache/geometry-test.yaml up --build -d --wait
$env:BUILDGEN_GEOMETRY_TEST_ORIGIN = 'http://localhost:3101'
npm run test:geometry-postgres
npm run test:f02-postgres
npm run test:f02-browser
node tests/requirements/postgres/storage.mjs
docker compose -p buildgen-geometry-test -f compose.yaml -f .cache/geometry-test.yaml down -v
```

The storage check verifies runtime-role update/delete denial and briefly stops only the disposable database to verify the 503 response and successful retry. Run it after the browser and HTTP suites. The pre-migration seed captures PostgreSQL-generated IDs and a short-lived fixture session in ignored `.cache/f02-legacy-upgrade.json`. The browser suite uses disposable accounts and generates 1440×1000 and 390×844 screenshots under `tests/artifacts/requirements`. Tests share the [authored brief fixtures](requirements/fixtures) and the [two-room geometry fixture](../frontend/src/features/plan-revisions/data/two-room-plan.json). See the [F02 handoff](../docs/features/F02-requirements.md) for observed results.

### F01 generation acceptance

Use Node 24+, the backend virtual environment, Chrome and a working Linux Docker Compose engine. Install both Node dependency sets. `npm run test:f01` includes a local HTTP stub for the real provider transport. No model, credentials or external layout sources are needed. After `npm run build`, `npm run test:f01-ui` runs the focused Chrome review and recovery checks with the member/API fixture.

`npm run test:f01-browser` checks the direct structured route and an optional chat route with a stubbed assistant reply. Both use the running API and PostgreSQL for confirmation, candidate review, adoption and revision save.

The F01 database and browser suites wait for the session endpoint through the proxy after Compose starts. For PostgreSQL and Chrome acceptance, copy the [revision override](#postgresql-revision-acceptance) to `.cache/f01-test.yaml`. Keep port 3101 and set the volume name to `buildgen-f01-test-pgdata`. Set `BUILDGEN_GENERATION_MODE: fixture` under the override's `api.environment`. Use test-only Compose passwords in the environment.

```powershell
docker compose -p buildgen-f01-test -f compose.yaml -f .cache/f01-test.yaml up --build -d --wait
$env:BUILDGEN_GEOMETRY_TEST_ORIGIN = 'http://localhost:3101'
npm run test:f01-postgres
npm run test:f01-browser
```

Repeat both suites with `BUILDGEN_GENERATION_MODE: off` in the override, adding `$env:BUILDGEN_F01_EXPECT_METHOD = 'retrieved'` before running the tests. Recreate the API with the same Compose up command after changing the override. The authored catalogue can satisfy the odd-mm courtyard brief and supplies actual wall and door evidence. The browser fixture uses the same room mix and plot. Run the F02 pre-migration seed using the separate [F02 stack procedure](#f02-brief-acceptance) after freeing port 3101, or give one stack a distinct port. Clean up the F01 stack with `docker compose -p buildgen-f01-test -f compose.yaml -f .cache/f01-test.yaml down -v`.

Run `npm run test:f01-storage` after the PostgreSQL and Chrome suites on the **same test volume** to confirm migration 0005, runtime grants and persisted source links. The transport tests alone do not seed a candidate-linked revision. Run it with other database suites idle. It uses its own brief fixtures and briefly revokes the disposable runtime role's brief-read privilege, which it restores in a finally block. With the loopback overlay active, it also checks the provider call ledger and candidate row count.

For the live transport mapping without sending any data outside the test machine, add the loopback-provider Compose overlay. It shares the API's network namespace, exposes stub controls only on host loopback, and starts from an empty call ledger each time it is recreated. Port 3102 must be free.

```powershell
docker compose -p buildgen-f01-test -f compose.yaml -f .cache/f01-test.yaml -f tests/generation/postgres/compose.loopback.yaml up --build -d --wait
$env:BUILDGEN_GEOMETRY_TEST_ORIGIN = 'http://localhost:3101'
$env:BUILDGEN_F01_STUB_ORIGIN = 'http://127.0.0.1:3102'
npm run test:f01-transport-postgres
npm run test:f01-storage
docker compose -p buildgen-f01-test -f compose.yaml -f .cache/f01-test.yaml -f tests/generation/postgres/compose.loopback.yaml down -v
```

The stub suite captures V1 after V2 exists, holds one exact request while a competing revision is saved, checks preflight and idempotence, and exercises malformed, unavailable, and late provider responses. The fallback and browser fixture commands still run without the overlay.

The live-provider mode is distinct. The loopback test uses the OpenAI-compatible chat endpoint with an authored reply. Live configuration requires `BUILDGEN_GENERATION_MODE=qwen`, `BUILDGEN_QWEN_LIVE_APPROVED=true`, an HTTPS `BUILDGEN_QWEN_ENDPOINT` ending in `/v1/chat/completions`, recorded `BUILDGEN_QWEN_SERVING_RELEASE` and `BUILDGEN_QWEN_QUANTIZATION`, and `BUILDGEN_QWEN_TOKEN` if required by the approved endpoint. The default provider budget is 4 seconds and the configured range is 0.1–8 seconds. [F01 verification record](../docs/features/F01-generation.md)

### F03 validation acceptance

Use Node 24+, the backend virtual environment, Chrome and the Linux Docker engine. Unit tests use the checked-in two-room geometry and the authored [F03 V1 brief](validation/fixtures/v1.json). API and browser cases use test-only accounts and server-issued IDs. The Compose override sets fixture generation and loopback port 3101. Free that port before running the stack. The PostgreSQL assertions use the exact Compose project and override below.

```powershell
$env:CHROME_NO_SANDBOX = '1'  # Only if required by the local Chrome runner
npm run test:f03
npm test
npm run lint
npm run test:f01
npm run test:f01-ui          # Uses the build from npm test

$env:POSTGRES_PASSWORD = 'f03-isolated-postgres'
$env:BUILDGEN_DB_PASSWORD = 'f03-isolated-app'
$env:BUILDGEN_GEOMETRY_TEST_ORIGIN = 'http://localhost:3101'
docker compose -p buildgen-f03-test -f compose.yaml -f tests/validation/postgres/compose.test.yaml up --build -d --wait
npm run test:f03-postgres
npm run test:f03-browser
$env:BUILDGEN_GEOMETRY_TEST_COMPOSE_PROJECT = 'buildgen-f03-test'
$env:BUILDGEN_GEOMETRY_TEST_COMPOSE_OVERRIDE = 'tests/validation/postgres/compose.test.yaml'
npm run test:geometry-postgres
Remove-Item Env:BUILDGEN_GEOMETRY_TEST_COMPOSE_PROJECT, Env:BUILDGEN_GEOMETRY_TEST_COMPOSE_OVERRIDE
npm run test:f01-postgres
npm run test:f01-browser
npm run test:f02-browser

$env:BUILDGEN_F03_GENERATION_MODE = 'off'
$env:BUILDGEN_F01_EXPECT_METHOD = 'retrieved'
docker compose -p buildgen-f03-test -f compose.yaml -f tests/validation/postgres/compose.test.yaml up -d --wait
npm run test:f01-postgres
npm run test:f01-browser
Remove-Item Env:BUILDGEN_F03_GENERATION_MODE, Env:BUILDGEN_F01_EXPECT_METHOD
docker compose -p buildgen-f03-test -f compose.yaml -f tests/validation/postgres/compose.test.yaml down -v
```

The disposal step removes the F03-only volume. Chrome captures desktop and mobile screenshots in `tests/artifacts/validation`. The browser tests use real report responses, deliberately delay delivery and inject a 503 for recovery, and inspect PostgreSQL after an edited candidate save. The [F03 handoff](../docs/features/F03-validation.md#acceptance-and-verification) records the exact results. Use the separate [F01 retrieval](#f01-generation-acceptance) and [F02 legacy-upgrade](#f02-brief-acceptance) procedures for their dedicated fixture modes.
