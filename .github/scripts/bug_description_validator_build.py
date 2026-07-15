"""
bug_description_validator_build.py — builds Claude prompt to validate a bug report.

Reads issue title and body from env, builds a Vertex AI payload to validate
bug description quality, and writes it to /tmp/bug-validator-payload.json.

Environment variables
---------------------
ISSUE_TITLE : GitHub issue title
ISSUE_BODY  : GitHub issue body
ISSUE_NUMBER: GitHub issue number
"""
import json
import os

title = os.environ.get("ISSUE_TITLE", "")
body = os.environ.get("ISSUE_BODY", "")
issue_number = os.environ.get("ISSUE_NUMBER", "?")

prompt = f"""You are a senior QA engineer reviewing a bug report for a React 18/TypeScript micro-frontend application (flyview-cloud-app).
The app uses Vite, Module Federation, TanStack Query, i18next, Zustand, and Axios. It runs on port 9001 as part of the Flyview platform.

Bug Report #{issue_number}:
Title: {title}
Body:
{body or "(no description provided)"}

Evaluate this bug report against these quality criteria:
1. Clear, specific title (not vague like "it doesn't work")
2. Description of what actually happens vs. what was expected
3. Reproduction steps (numbered, or explicit statement that it's not consistently reproducible)
4. Affected component/area of the application (e.g. Findings page, Accounts page, i18n, API integration)
5. Not a duplicate or feature request disguised as a bug

Return ONLY valid JSON in this exact format:
{{
  "quality_score": 0-100,
  "missing": ["list of missing elements from the criteria above"],
  "has_critical_gaps": true/false,
  "suggestion": "one concise sentence on the most important thing to add",
  "verdict": "PASS|NEEDS_WORK|REJECT"
}}

verdict rules:
- PASS: quality_score >= 70 and has_critical_gaps is false
- NEEDS_WORK: quality_score 40-69 or missing items but not critical
- REJECT: quality_score < 40 or no meaningful description at all"""

payload = {
    "anthropic_version": "vertex-2023-10-16",
    "max_tokens": 512,
    "messages": [{"role": "user", "content": prompt}],
}
with open("/tmp/bug-validator-payload.json", "w") as f:
    json.dump(payload, f)

print(f"Bug validator payload written for issue #{issue_number}")
