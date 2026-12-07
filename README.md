# BuildGen AI

BuildGen is an architectural design application with two independent Node.js packages.

| Folder | Responsibility |
| --- | --- |
| `frontend/` | React views, browser interactions, styles and assets. Vite builds the browser bundle. A small web server serves pages and forwards API requests. |
| `backend/` | Node.js HTTP API, Supabase authentication, session cookies, profile lookup and database schema. |

## Run locally

Use Node.js 24 or newer. From this repository, run the backend and frontend in separate terminals.

**Backend**

```powershell
cd backend
npm ci
Copy-Item .env.example .env.local
npm run dev
```

For a fresh setup, set valid Supabase credentials in `backend/.env.local` to use authentication. Existing local settings from the combined app live in `backend/.env`. See the [authentication guide](docs/authentication.md).

**Frontend**

```powershell
cd frontend
npm ci
npm run dev
```

Open [http://localhost:3000](http://localhost:3000). The frontend forwards `/api/*` and `/auth/confirm` to the backend on port 4000 by default. Use `BACKEND_URL` in the frontend environment to point to another API instance. Set `APP_ORIGIN` in the backend to the exact browser-facing origin if you change the frontend hostname, protocol or port.

## Build and verify

Both packages support `npm run build` and `npm start`. The frontend serves the built bundle from `frontend/dist`, and the backend runs the compiled server in `backend/dist`. For HTTPS deployments, point the frontend at the backend over your internal network and set the backend's `APP_ORIGIN` to the public HTTPS origin.

To run all checks from the repository root after installing both packages:

```powershell
npm ci
npm test
npm run lint
```

Browser tests require Chrome. Set `CHROME_PATH` if it is installed somewhere other than the default Windows location. See the [test guide](tests/README.md) and [architecture guide](docs/architecture.md).
