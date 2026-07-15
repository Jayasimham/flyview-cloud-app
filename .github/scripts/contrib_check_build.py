import json, os

contributing = open("/tmp/contributing.md").read()[:3000]
commits      = open("/tmp/commits.txt").read()
changed      = open("/tmp/changed.txt").read()
pr_title  = os.environ.get("PR_TITLE", "(no title)")
pr_body   = os.environ.get("PR_BODY", "(no description)")[:1000]
pr_branch = os.environ.get("PR_BRANCH", "(unknown)")

prompt = "\n".join([
    "You are a contribution guidelines compliance checker for a React 18/TypeScript/Vite micro-frontend application (flyview-cloud-app).",
    "The app uses Module Federation, TanStack Query, i18next, Zustand, Axios, and Tailwind CSS with fc- prefix.",
    "Review this pull request against the CONTRIBUTING.md below.",
    "",
    "## Pull Request",
    f"Title:  {pr_title}",
    f"Branch: {pr_branch}",
    "",
    "## PR Description",
    pr_body,
    "",
    "## Commits",
    commits,
    "",
    "## Changed Files",
    changed,
    "",
    "## CONTRIBUTING.md",
    contributing,
    "",
    "Return a markdown table with columns Check | Status (✅/❌/⚠️) | Notes for:",
    "1. PR title follows <type>(<scope>): <desc> Conventional Commits format",
    "2. Branch naming follows feat/fix/hotfix/<scope>/<desc> convention",
    "3. PR description has Summary, Test Plan, and Breaking Changes sections",
    "4. Commit messages are Conventional Commits format",
    "5. Scope is one of: components, pages, utils, api, router, i18n, styles, config, types, tests, ci, deps, auth",
    "",
    "After the table add one line: Overall: PASS or NEEDS WORK, with a short reason.",
])

payload = {
    "anthropic_version": "vertex-2023-10-16",
    "max_tokens": 1024,
    "messages": [{"role": "user", "content": prompt}]
}
with open("/tmp/payload.json", "w") as f:
    json.dump(payload, f)
print(f"Payload written, prompt length: {len(prompt)}")
