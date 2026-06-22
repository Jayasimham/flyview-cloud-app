# flyview-cloud-app

> **Draft** — This document is a work in progress and will be updated continuously as development progresses.

FlyView Cloud frontend micro-frontend — CSPM findings, CIEM identities, and Accounts views for GCP (Phase 1). This app is a **Module Federation remote** consumed by `flyview-hostapp`; it does not run standalone in production.

---

## Prerequisites

### 1. Node.js & npm

- **Node.js** v20 or later
- **npm** v10 or later (comes with Node.js)

### 2. Backend running

`flyview-ms-cloud-gcp` must be running before you start this app. See its README for setup steps. By default it runs on `http://localhost:3000`.

### 3. Host app running

`flyview-hostapp` must also be running (on `http://localhost:9000`) — it is the shell that loads this remote. Start the host app alongside this one.

### 4. npm registry access (`@blazeupai` packages)

This project consumes private packages from the GitHub Package Registry. Configure your local npm to authenticate:

```bash
# Add to your ~/.npmrc (global) or the project .npmrc
//npm.pkg.github.com/:_authToken=<YOUR_GITHUB_PAT>
@blazeupai:registry=https://npm.pkg.github.com
```

Generate a GitHub PAT with at least **read:packages** scope at GitHub → Settings → Developer Settings → Personal Access Tokens.

---

## Environment Variables

Copy the example file and fill in the values:

```bash
copy .env.example .env
```

| Variable | Required | Default | Description |
|---|---|---|---|
| `VITE_APP_PORT` | No | `5001` | Dev server port for this remote |
| `VITE_API_URL` | Yes | `http://localhost:3000` | Base URL of `flyview-ms-cloud-gcp` |
| `VITE_MAIN_APP_URL` | No | `http://localhost:9000` | Base URL of `flyview-hostapp` (used for CORS / federation) |

---

## Install & Run

```bash
# 1. Install dependencies
npm install

# 2. Start the dev server
npm run dev
```

The remote entry is served at **http://localhost:5001** (or the port set in `VITE_APP_PORT`).

> Start `flyview-hostapp` and `flyview-ms-cloud-gcp` in separate terminals at the same time.

---

## Other Scripts

| Script | Description |
|---|---|
| `npm run build` | Production build |
| `npm run preview` | Preview the production build locally |
| `npm run lint` | Run ESLint |
| `npm run typecheck` | TypeScript type check without emitting |

---

## What's in this app

| Route | Description |
|---|---|
| `/cloud/accounts` | GCP cloud accounts list |
| `/cloud/findings` | CSPM findings list |
| `/cloud/identities` | CIEM identities (coming soon) |

---

## Notes

- This app has **no login page** — authentication is handled entirely by `flyview-hostapp`.
- All API calls go through `VITE_API_URL` — never hardcode URLs.
- Tailwind classes use the `fv-` prefix (e.g. `fv-flex`, `fv-text-sm`).
