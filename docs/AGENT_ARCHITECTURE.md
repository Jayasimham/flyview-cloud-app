# AI Agent Architecture — flyview-cloud-app

## Overview

flyview-cloud-app has a 21-workflow GitHub Actions CI/CD layer powered by Claude (claude-sonnet-4-6) via GCP Vertex AI `rawPredict`. The system self-calibrates over time through a developer feedback loop (`/accept`, `/reject`, `/bypass`).

## Review-Data Branch

All persistent AI state lives in an orphan branch called `review-data`. It contains:

| File | Purpose |
|------|---------|
| `review-data/feedback-history.json` | Every finding Claude has ever posted, with status (`pending`/`accepted`/`rejected`/`bypassed`/`unaddressed`) |
| `review-data/confidence-matrix.json` | Per-type acceptance rate → `high`/`medium`/`low` confidence level |
| `review-data/repeated-patterns.json` | Finding types that appear unaddressed across ≥2 PRs |
| `review-data/repo-context.json` | High-risk files, routes, tech stack snapshot (refreshed on every push) |
| `review-data/insights.json` | Per-PR quality scores and finding type breakdown |
| `review-data/slip-tracker.json` | Bugs that slipped past review (closed as `not_planned` with `bug` label) |

All workflows that write to this branch use the `review-data-write` concurrency group to prevent race conditions.

## Self-Calibration Loop

```
Developer comments /accept, /reject, or /bypass on a PR review comment
    ↓
PR Review Commands workflow fires
    ↓
process_feedback_command.py records the decision in feedback-history.json
    ↓
PR Review Memory workflow fires (after PR closes)
    ↓
update_review_memory.py recomputes confidence-matrix.json
    ↓
Next PR: claude_review_build.py injects confidence matrix into Claude's prompt
    ↓
Claude focuses on high-confidence finding types, is gentler on low-confidence ones
```

## PR Quality Gate (10 jobs)

| Job | Tool | Score Weight |
|-----|------|-------------|
| `lint` | ESLint JSON output → `lint_score.py` | 25% |
| `test-coverage` | Neutral 50 (no test framework yet) | 10% |
| `security-scan` | `npm audit` + secret pattern scan | 20% |
| `docs-check` | JSDoc export coverage | 10% |
| `perf-check` | React anti-pattern scan | 10% |
| `claude-review` | Claude AI diff review | 15% |
| `requirements-check` | PR title / body / linked issue check | 10% |
| `post-inline-comments` | Posts per-file findings as PR review comments | — |
| `aggregate-scores` | Weighted average → `quality-report.json` | — |
| `quality-gate` | Fails if score < threshold (default 60) | — |

## Workflow Inventory

### PR Lifecycle
- `pr-quality-gate-v2.yaml` — 10-job quality pipeline on every PR
- `pr-review-memory.yaml` — records findings + updates memory after PR closes
- `pr-review-commands.yaml` — handles `/accept /reject /bypass` issue comments
- `bug-fix-validator.yaml` — validates that a PR actually fixes its linked bug
- `contribution-guidelines-checker.yaml` — checks PR against CONTRIBUTING.md
- `grumpy-reviewer.yaml` — `/grumpy` command triggers an opinionated review
- `malicious-code-scan.yaml` — scans for hardcoded secrets, XSS, exfiltration

### Issue Lifecycle
- `issue-triage.yaml` — auto-labels and triages new issues
- `bug-description-validator.yaml` — validates bug report quality
- `bug-slip-tracker-v6.yaml` — tracks bugs closed as not_planned + fix PR linking

### Scheduled / Background
- `ci-agent.yaml` — hourly: checks last 3 workflow runs, opens issue on failure
- `ci-doctor.yaml` — fires on Code Quality / E2E / PR Quality Gate failure
- `ci-coach.yaml` — weekly: suggests CI speed improvements
- `deploy-gate.yaml` — fires on Code Quality / E2E completion on main
- `stale-pr-manager.yaml` — daily: nudges stale PRs, closes after 21 days
- `repo-context-updater.yaml` — fires on push to main/develop touching `src/`
- `generate-insights.yaml` — fires after PR Review Memory; regenerates INSIGHTS.md
- `backfill-pr-scores.yaml` — manual: backfills historical PR scores
- `review-data-guard.yaml` — validates review-data branch integrity

### Code Quality
- `code-quality.yaml` — TypeScript type-check + ESLint on push/PR
- `e2e-tests.yaml` — stub (requires flyviewHostApp + backend; not available in CI)

## Key Scripts

All scripts live in `.github/scripts/` and run via Python 3.11.

| Script | Purpose |
|--------|---------|
| `claude_review_build.py` | Builds the Vertex AI payload for PR code review |
| `claude_review_parse.py` | Parses Claude's JSON findings array |
| `post_inline_review.py` | Posts per-finding PR review comments |
| `process_feedback_command.py` | Records /accept /reject /bypass |
| `detect_accepted_fixes.py` | Detects when accepted findings are actually fixed |
| `update_review_memory.py` | Recomputes confidence matrix and repeated patterns |
| `generate_insights.py` | Generates INSIGHTS.md dashboard |
| `lint_score.py` | Scores ESLint output (0–100) |
| `coverage_score.py` | Returns neutral 50 (no test framework) |
| `security_score.py` | Scores npm audit + secret scan (0–100) |
| `docs_score.py` | Scores JSDoc coverage of exports (0–100) |
| `perf_score.py` | Scores React anti-pattern count (0–100) |
| `aggregate_scores.py` | Weighted average → quality-report.json |
| `repo_context_builder.py` | Scans src/ for high-risk patterns → repo-context.json |
| `apply_ai_fix.py` | Applies Claude's suggested fix atomically |
| `bug_slip_detector.py` | Claude analysis of bug slip severity |
| `bug_description_validator_build.py` | Builds payload for bug report validation |
| `bug_fix_validator_build.py` | Builds payload for fix validation |
| `malicious_scan_build.py` | Builds payload for security scan |
| `contrib_check_build.py` | Builds payload for contribution guidelines check |
| `requirements_check.py` | Validates PR meets requirements |
| `init_review_data.py` | Initialises review-data JSON files if missing |
| `backfill_pr_scores.py` | Backfills UNKNOWN scores from artifact history |

## Required Secrets / Variables

| Name | Type | Purpose |
|------|------|---------|
| `GCP_SA_KEY` | Secret | GCP Service Account JSON with Vertex AI access |
| `NPM_TOKEN` | Secret | GitHub Package Registry token for `@blazeupai` packages |
| `GCP_PROJECT_ID` | Variable | GCP project ID |
| `GCP_LOCATION` | Variable | Vertex AI region (default: `us-east5`) |
| `CLAUDE_MODEL` | Variable | Claude model ID (default: `claude-sonnet-4-6`) |
