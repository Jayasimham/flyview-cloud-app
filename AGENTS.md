# AGENTS.md

This file provides guidance to AI Agents when working with code in this repository.

## Development Commands

```bash
npm ci                    # Install dependencies (requires NPM_TOKEN for @blazeupai packages)
npm run dev               # Start Vite dev server on port 9001
npm run build             # Production build
npx tsc --noEmit          # TypeScript type check
npx eslint src/           # Lint
npx eslint src/ --fix     # Lint with auto-fix
```

> This app is a Module Federation remote. Full functionality requires `flyviewHostApp` (port 9000) and `flyview-ms-cloud-gcp` (port 3000) to be running.

## Architecture Overview

flyview-cloud-app is a React 18/TypeScript micro-frontend using Vite and Module Federation. It exposes `./main-app` as a remote for the host app at port 9000.

### Core Structure

- **src/main.tsx** — Entry point
- **src/App.tsx** — Root component
- **src/router/** — React Router v6 route definitions
- **src/pages/** — Page-level components (`/cloud/findings`, `/cloud/accounts`, `/cloud/identities`, `/cloud/audit-log`)
- **src/components/** — Reusable UI components
- **src/utils/api/** — Axios clients and TanStack Query hooks
- **src/store/** — Zustand state stores
- **src/i18n/** — i18next setup and locale files (en-US, ar-SA, vi-VN)
- **src/types/** — Shared TypeScript type definitions
- **vite.config.ts** — Vite + Module Federation config (port 9001)

### Tech Stack

| Layer | Library |
|-------|---------|
| Framework | React 18 |
| Language | TypeScript ~5.8 |
| Build | Vite ^7 + `@module-federation/vite` |
| Routing | React Router v6 |
| Data fetching | TanStack Query |
| State | Zustand |
| HTTP | Axios |
| i18n | i18next + react-i18next |
| Styling | Tailwind CSS (`fc-` prefix convention) |
| Icons | (see package.json) |
| Private packages | `@blazeupai/*` from GitHub Package Registry |

### Module Federation

- **Port:** 9001
- **Exposes:** `./main-app`
- **Remotes:** `flyviewHostApp` at `http://localhost:9000/remoteEntry.js`
- **Shared singletons:** react, react-dom, react-router-dom

### Routes

| Path | Status |
|------|--------|
| `/cloud/findings` | Active |
| `/cloud/accounts` | Active |
| `/cloud/identities` | Placeholder |
| `/cloud/audit-log` | Placeholder |

### Key Conventions

- All user-facing strings go through `t()` from `i18next` — no hardcoded English in JSX
- Tailwind class prefix: `fc-`
- API base URL via `VITE_API_URL` environment variable
- No `console.log` in production code
- No `any` TypeScript type without a `// eslint-disable` comment explaining why
- Zustand stores must not mutate state directly — use `set()`

### Private Package Setup

```bash
echo "//npm.pkg.github.com/:_authToken=YOUR_TOKEN" > ~/.npmrc
npm ci
```

### Environment Variables

Copy `.env.example` to `.env.local`. All runtime variables must use the `VITE_` prefix.

### Testing

No test framework is currently configured. When adding tests, use Vitest (compatible with Vite). E2E tests require the full three-service stack (see [docs/AGENT_ARCHITECTURE.md](docs/AGENT_ARCHITECTURE.md)).

### CI/CD

21 GitHub Actions workflows. See [docs/AGENT_ARCHITECTURE.md](docs/AGENT_ARCHITECTURE.md) for the full inventory.

Required secrets: `GCP_SA_KEY`, `NPM_TOKEN`
Required variables: `GCP_PROJECT_ID`, `GCP_LOCATION`, `CLAUDE_MODEL`

---

ultrathink
