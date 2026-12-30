# BuildGen AI

BuildGen is an architectural design application with a React frontend and a FastAPI backend.

| Folder | Responsibility |
| --- | --- |
| `frontend/` | React views, browser interactions, styles and assets. Vite builds the browser bundle. A small web server serves pages and forwards API requests. |
| `backend/` | FastAPI HTTP API, PostgreSQL-backed authentication, and versioned migrations. |
| `docker/` | PostgreSQL initialization used by Compose. |
| `docs/` | Feature specifications, architecture decisions, and operational guides. |
| `tests/` | Unit, browser, and PostgreSQL integration checks. |
| `tooling/` | Development commands and the optional ResPlan model worker. |
| `research/` | Preprocessing, training, evaluation, checkpoints, and the ResPlan release used by the app. |
| `dataset/` | Source dataset information, split files, and instructions for placing the original data locally. |
| `project-docs/` | Original FYP proposal, specifications, diagrams, acceptance catalogue, and planning package. |

## Project context

Start with the [repository instructions](AGENTS.md), [progress overview](docs/progress/README.md), and [feature index](docs/features/index.md). The [architecture](docs/architecture.md) separates current runtime behavior from the target design. The [diagram index](docs/diagrams/index.md) links the standalone context for each diagram.

The [research README](research/README.md) explains model development. The [dataset guide](dataset/README.md) lists the original data and the local paths expected by the preprocessing scripts. The [planning package](project-docs/README.md) contains the original project documents.

## Run with Docker

On a fresh machine, copy [.env.example](.env.example) to `.env` and set distinct passwords for `POSTGRES_PASSWORD` and `BUILDGEN_DB_PASSWORD`. Reuse the existing values if the database volume already contains data. Run from the repository root:

```powershell
docker volume create buildgen_pgdata
docker compose up --build -d --wait
docker compose ps
```

The `db` service initializes PostgreSQL and creates the app login on a fresh volume. The `migrate` service applies the [versioned migrations](backend/migrations/apply.sql) before FastAPI starts. Open [http://localhost:3000/sign-in](http://localhost:3000/sign-in) to register and sign in with a password. The local setup uses loopback HTTP. Configure the browser-facing HTTPS origin and production environment before exposing it to other users.

`docker compose down` preserves the external PostgreSQL volume. Keep `.env` and database backups outside Git.

## Run locally

Use Node.js 24+ for the frontend and Python 3.11+ for the backend. Run the two services in separate terminals.

**Backend**

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env.local
.\.venv\Scripts\python.exe -m buildgen_api --reload
```

To use password authentication outside Compose, point the backend's `PG*` settings at PostgreSQL with the authentication migration already applied. The API declines authentication when `PGHOST` is unset or the database is unavailable. See the [auth handoff](docs/features/authentication.md) for the account and OTP boundaries.

**Frontend**

```powershell
cd frontend
npm ci
npm run dev
```

Open [http://localhost:3000](http://localhost:3000). The frontend forwards `/api/*` and `/auth/confirm` to the backend on port 4000 by default. Use `BACKEND_URL` in the frontend environment to point to another API instance. Set `APP_ORIGIN` in the backend to the exact browser-facing origin if you change the frontend hostname, protocol or port.

## Run the trained ResPlan model

The optional worker has its own Python dependencies. Run it with the checked-in [ResPlan release archive](research/runs/buildgen-resplan-70-30-final-models.zip).

```powershell
python -m venv tooling/.venv
& tooling/.venv/Scripts/python.exe -m pip install -r tooling/resplan-requirements.txt
& tooling/.venv/Scripts/python.exe -B tooling/serve-resplan.py --bundle research/runs/buildgen-resplan-70-30-final-models.zip
```

Connect the API to the worker with the [F01 ResPlan settings](docs/features/F01-generation.md#local-resplan-provider).

Qwen2.5-7B-Instruct prepares briefs in the chat-first Studio. The [local model preview guide](tooling/local-preview/README.md) explains how to install the Qwen weights, run both models locally, and verify the full flow. For a signed-in deployment, configure the Qwen and ResPlan endpoints on the normal API and run the PostgreSQL migrations.

## Build and verify

The frontend serves its production bundle from `frontend/dist` with `npm --prefix frontend start`. Start the backend from `backend/` with `python -m buildgen_api` using the installed Python environment. For HTTPS deployments, point the frontend at the backend over your internal network and set the backend's `APP_ORIGIN` to the public HTTPS origin.

To run all checks from the repository root after installing both services:

```powershell
npm ci
npm test
npm run lint
```

Browser tests require Chrome. Set `CHROME_PATH` if it is installed somewhere other than the default Windows location. The root backend commands pick up `backend/.venv` automatically. Set `BUILDGEN_PYTHON` to use a different interpreter. See the [test guide](tests/README.md).
