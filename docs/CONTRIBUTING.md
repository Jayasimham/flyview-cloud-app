# Contributing to flyview-cloud-app

## Getting Started

```bash
npm ci
npm run dev   # starts Vite dev server on port 9001
```

> **Note:** The app is a Module Federation remote. For full functionality you also need `flyviewHostApp` (port 9000) and `flyview-ms-cloud-gcp` (port 3000) running.

## Branch Strategy

| Branch | Purpose |
|--------|---------|
| `main` | Production-ready code |
| `develop` | Integration branch |
| `feat/<slug>` | New features |
| `fix/<slug>` | Bug fixes |
| `chore/<slug>` | Maintenance / CI |

## Commit Messages — Conventional Commits

Every commit **must** follow [Conventional Commits](https://www.conventionalcommits.org/):

```
<type>(<scope>): <short summary>
```

### Types
`feat` · `fix` · `docs` · `style` · `refactor` · `perf` · `test` · `ci` · `chore` · `revert`

### Scopes
`components` · `pages` · `utils` · `api` · `router` · `i18n` · `styles` · `config` · `types` · `tests` · `ci` · `deps` · `auth`

### Examples
```
feat(pages): add pagination to Cloud Findings table
fix(api): handle 401 from flyview-ms-cloud-gcp gracefully
chore(deps): bump axios from 1.6.0 to 1.7.0
ci(workflows): add npm cache to PR quality gate
```

## Pull Request Rules

1. **Title** must be a valid Conventional Commits message (the CI checker enforces this).
2. Link a related issue with `Closes #<number>` in the PR body.
3. All CI checks must pass before merging.
4. At least one approval required.

## Code Standards

- **TypeScript strict mode** — no `any` unless unavoidable; document why if you use it.
- **ESLint** — run `npx eslint src/ --fix` before pushing.
- **No hardcoded secrets** — use `VITE_*` environment variables.
- **No `console.log`** in production code — use the app's logger utility.
- **i18n** — all user-facing strings must use `t()` from `i18next`. Add keys to `en-US`, `ar-SA`, and `vi-VN` locale files.
- **Module Federation** — do not import directly from `flyviewHostApp`'s internal paths; use only published remote entry points.

## File Naming

| Location | Convention |
|----------|-----------|
| `src/components/` | `PascalCase.tsx` |
| `src/pages/` | `PascalCase.tsx` |
| `src/utils/` | `camelCase.ts` |
| `src/types/` | `camelCase.ts` |
| `src/utils/api/` | `camelCase.ts` |

## i18n

Locale files live in `src/i18n/locales/`. When adding a new string:
1. Add the key to `en-US.json` first.
2. Add translations for `ar-SA.json` and `vi-VN.json` (use a placeholder if not yet translated: `"[UNTRANSLATED] English text"`).

## Environment Variables

Copy `.env.example` to `.env.local` for local development. Never commit `.env.local`.

All runtime variables must be prefixed with `VITE_` to be available in the browser bundle.

## Reporting Bugs

Use the [Bug Report template](../.github/ISSUE_TEMPLATE/bug_report.md). Include:
- Reproduction steps
- Browser and OS
- Console errors
- Network errors (especially calls to port 3000)
