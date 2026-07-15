# Requirements — flyview-cloud-app

## Functional Requirements

### Cloud Findings (`/cloud/findings`)
- Display a paginated, searchable table of cloud security findings
- Support filtering by severity (critical, high, medium, low, informational)
- Support filtering by finding type and account
- Each row must be expandable to show finding details and remediation steps
- Support bulk selection and export (CSV or JSON)

### Cloud Accounts (`/cloud/accounts`)
- List all connected cloud accounts (AWS, GCP, Azure)
- Show account status, last-scanned timestamp, and finding counts per severity
- Support adding / removing accounts (delegated to flyview-ms-cloud-gcp API)

### Cloud Identities (`/cloud/identities`) — Placeholder
- Will list IAM users, roles, and service accounts
- Requirements to be defined in a future sprint

### Cloud Audit Log (`/cloud/audit-log`) — Placeholder
- Will display a time-ordered log of user actions within the platform
- Requirements to be defined in a future sprint

## Non-Functional Requirements

### Performance
- Initial page load (LCP) must be < 2.5 s on a 4G connection
- No inline object props or unkeyed list renders that cause unnecessary re-renders
- TanStack Query cache must be configured with appropriate `staleTime` / `gcTime`

### Internationalization
- All user-facing strings must be externalized via i18next
- Supported locales: `en-US` (default), `ar-SA` (RTL), `vi-VN`
- RTL layout must be applied automatically when `ar-SA` is active

### Accessibility
- All interactive elements must be keyboard-navigable
- All images and icons must have descriptive `alt` / `aria-label`
- Color alone must not convey meaning (use icons or text alongside color)
- Target WCAG 2.1 AA compliance

### Security
- No hardcoded secrets, API keys, or base URLs in source code
- All external URLs via `VITE_*` environment variables
- No use of `dangerouslySetInnerHTML` without explicit sanitization
- `npm audit` must pass with no critical/high vulnerabilities

### Module Federation
- flyview-cloud-app must load cleanly as a remote from `flyviewHostApp` (port 9000)
- Shared singletons (react, react-dom, react-router-dom) must not be duplicated
- The remote must handle the case where the host is unavailable (graceful error boundary)

### Testing (future)
- Unit tests via Vitest for utility functions and hooks
- Integration tests for TanStack Query hooks with mocked Axios
- E2E tests via Playwright or Cypress using a docker-compose stack

## API Contract

All API calls target `flyview-ms-cloud-gcp` at `VITE_API_URL` (default `http://localhost:3000`).

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/api/findings` | GET | Paginated findings list |
| `/api/findings/:id` | GET | Single finding detail |
| `/api/accounts` | GET | All connected cloud accounts |
| `/api/accounts/:id` | GET/PATCH/DELETE | Account CRUD |

Authentication is handled by the host app; the micro-frontend inherits session cookies.

## CI/CD Requirements

- Every PR must pass the 10-job Quality Gate (aggregate score ≥ 60/100)
- PR title must follow Conventional Commits
- No merge without at least one approved review
- `main` branch is protected — no direct pushes
