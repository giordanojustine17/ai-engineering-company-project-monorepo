# Brasaland Backoffice — Supplier Directory

A lightweight internal procurement dashboard built with React, TypeScript, and Next.js App Router. It reads and updates live supplier data through the FastAPI backend; it does not contain mock supplier records. Authentication is provided by the existing FastAPI backend: `/login` and `/register` are public routes, while the supplier dashboard and `/account/profile` require a validated session. Registration creates the account and then signs the user in automatically.

## Requirements

- Node.js 20.9+ and npm (required by the supported Next.js release)
- The Brasaland supplier API running at `http://127.0.0.1:8000`

## Install and run

From this directory:

```bash
npm install
npm run dev
```

Open `http://localhost:5173` (also available through GitHub Codespaces port forwarding). Next.js listens on `0.0.0.0:5173`. Frontend API requests continue to use relative `/api` paths; the Next.js rewrite forwards them to `http://127.0.0.1:8000` and removes the `/api` prefix.

Start the backend in a separate terminal from `services/api`:

```bash
uv run uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

## Production build

```bash
npm run build
npm run start
```

`npm run typecheck` checks TypeScript independently. `npm test` runs the authentication and API utility tests.
