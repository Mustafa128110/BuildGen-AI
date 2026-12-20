# Separate, feature-owned tests

From the repository root, install root and frontend dependencies with `npm ci` and `npm --prefix frontend ci`. Set up the Python backend with its [requirements](../backend/requirements.txt) as shown in the [project README](../README.md). Use Node 24+ and Python 3.11+. Browser suites need Chrome. Set `CHROME_PATH` if it differs from the default Windows location.

| Directory | Coverage |
| --- | --- |
| `auth/unit` | FastAPI configuration and input validation in Python, plus React route and return-path checks in Node. |
| `auth/integration` | Auth request protections, unavailable responses, and legacy cookie expiry through the real frontend proxy. |
| `auth/browser` | Sign-in error feedback and protected-route denial without a configured database. |
| `auth/postgres` | Field feedback, duplicate and concurrent registration, username/email sign-in, attempt limits, cookie rotation and revocation, and a browser register → Studio → logout workflow against PostgreSQL. |
| `projects/unit` | Filtering, sorting and creation without input mutation. |
| `studio/unit` | Proposal rules, priority and independent results. |
| `requirements/unit` | Structured draft rules, exact decimal conversion, stable room identities and recovery isolation. |
| `requirements/postgres` | Confirmation and replay, exact reopening, version and revision links, legacy upgrade, storage recovery and Chrome acceptance. |
| `drafting/unit` | Snapping, distance and area semantics. |
| `plan-revisions/unit` | Geometry validation and cross-runtime fixture use, plus stable wall and opening IDs during edits. |
| `plan-revisions/postgres` | Ownership, brief version isolation, immutable history, concurrent saves, and browser conflict recovery. |
| `shared/unit` | Project identity handoff, immutable catalogue and unknown IDs. |
| `features/browser` | Marketing and login, the expected 404 for the retired About route, projects/studio/requirements interactions, aliases and mobile routes. |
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

The default auth HTTP and browser suites launch FastAPI behind the frontend server with its database connection disabled to verify failure behavior. Feature browser tests use a loopback, test-only session fixture. Run the separate PostgreSQL suite against a disposable Compose stack so fixture accounts stay outside the development database.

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
