"""
bug_fix_validator_build.py — builds Claude prompt to validate a PR fixes its linked bug.

Reads PR diff and linked issue body, asks Claude whether the PR actually
addresses the bug. Writes payload to /tmp/bug-fix-payload.json.

Environment variables
---------------------
PR_DIFF         : git diff of the PR (truncated to 6000 chars)
ISSUE_TITLE     : linked issue title
ISSUE_BODY      : linked issue body
ISSUE_NUMBER    : linked issue number
PR_TITLE        : PR title
PR_BODY         : PR body/description
"""
import json
import os

pr_diff = os.environ.get("PR_DIFF", "")[:6000]
issue_title = os.environ.get("ISSUE_TITLE", "")
issue_body = os.environ.get("ISSUE_BODY", "")
issue_number = os.environ.get("ISSUE_NUMBER", "?")
pr_title = os.environ.get("PR_TITLE", "")
pr_body = os.environ.get("PR_BODY", "")

if not pr_diff or not issue_body:
    missing = []
    if not pr_diff:
        missing.append("PR_DIFF (no changed files matched the diff filter)")
    if not issue_body:
        missing.append("ISSUE_BODY (issue body is empty or was not passed)")
    reason = "Missing: " + ", ".join(missing)
    with open("/tmp/bug-fix-payload.json", "w") as f:
        json.dump({"skip": True, "reason": reason}, f)
    print(f"Skipping bug fix validation — {reason}")
    raise SystemExit(0)

prompt = f"""You are a senior code reviewer for a React 18/TypeScript micro-frontend application (flyview-cloud-app).
The app uses Vite, Module Federation, TanStack Query, i18next, Zustand, and Axios.
A developer claims this PR fixes bug #{issue_number}.

BUG REPORT #{issue_number}:
Title: {issue_title}
Description:
{issue_body or "(no description)"}

PR TITLE: {pr_title}
PR DESCRIPTION:
{pr_body or "(no description)"}

CODE DIFF (truncated to 6000 chars):
{pr_diff}

Assess whether this PR genuinely addresses the reported bug:
1. Does the changed code relate to the bug's described component/area?
2. Is there a logical fix visible in the diff (not just cosmetic changes)?
3. Are there any gaps — aspects of the bug that appear unaddressed?
4. Are there any conflicts between what the bug describes and what the PR changes?

Return ONLY valid JSON in this exact format:
{{
  "addresses_bug": true/false,
  "confidence": "high|medium|low",
  "gaps": ["list any unaddressed aspects of the bug"],
  "conflicts": ["list any contradictions between bug description and PR changes"],
  "bug_fix_score": 0-100,
  "summary": "one sentence assessment"
}}

bug_fix_score rules:
- 90-100: clearly and completely fixes the described bug
- 70-89: likely fixes it with minor gaps
- 50-69: partial fix or unclear
- 0-49: does not appear to fix the bug or conflicts with the description"""

payload = {
    "anthropic_version": "vertex-2023-10-16",
    "max_tokens": 768,
    "messages": [{"role": "user", "content": prompt}],
}
with open("/tmp/bug-fix-payload.json", "w") as f:
    json.dump(payload, f)

print(f"Bug fix validator payload written for PR fixing issue #{issue_number}")
