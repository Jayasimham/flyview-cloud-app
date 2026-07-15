# Security Policy

## Supported Versions

Only the latest version on `main` receives security fixes.

## Reporting a Vulnerability

**Do not open a public issue for security vulnerabilities.**

Please report security issues by emailing the maintainers directly (see the repository's contact info). Include:

1. Description of the vulnerability
2. Steps to reproduce
3. Potential impact
4. Suggested fix (if any)

We aim to acknowledge reports within 48 hours and provide an initial assessment within 5 business days.

## Scope

This policy covers vulnerabilities in:
- `flyview-cloud-app` source code (`src/`)
- CI/CD workflows (`.github/workflows/`)
- Build configuration (`vite.config.ts`, `package.json`)

Out of scope:
- Vulnerabilities in `flyviewHostApp` or `flyview-ms-cloud-gcp` (report to those repos)
- Vulnerabilities in third-party npm packages (report to the package maintainer)

## Security Practices

- All API keys and secrets are stored as GitHub Actions secrets, never in source code.
- `npm audit` runs on every PR via the PR Quality Gate.
- Claude AI scans every PR diff for hardcoded secrets, XSS vectors, and data exfiltration patterns.
- `VITE_*` environment variables are the only way to pass runtime config to the browser bundle.
