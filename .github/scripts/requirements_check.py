"""
requirements_check.py — checks whether a PR's diff covers all requirements
from the linked GitHub issue.

Sources consulted (in order of precedence):
  1. requirements.md  — repo-level requirements / scope document (if it exists)
  2. Issue body       — description of the specific ticket
  3. Issue comments   — clarifications, scope changes, and acceptance criteria
                        added in discussion

Finds the first issue referenced by closing keywords (Closes/Fixes/Resolves #N)
in the PR body, fetches the issue + its comments, combines all three sources,
and asks Claude to identify any requirements that are missing or only partially
implemented in the diff.

Outputs req.json:
  {
    "skipped": true              # when no linked issue found
  }
  -- or --
  {
    "skipped": false,
    "issue_number": 42,
    "issue_title": "...",
    "score": 0-100,
    "summary": "...",
    "gaps": [
      {"requirement": "...", "status": "missing|partial", "detail": "..."}
    ]
  }

Environment variables
---------------------
GITHUB_TOKEN       : GitHub API token
GITHUB_REPOSITORY  : owner/repo
PR_BODY            : full text of the PR description
DIFF               : git diff output (TypeScript files)
GCP_PROJECT        : GCP project ID
GCP_LOCATION       : Vertex AI region (default: us-east5)
CLAUDE_MODEL       : Claude model ID
"""
import json
import os
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "")
REPO = os.environ.get("GITHUB_REPOSITORY", "")
PR_BODY = os.environ.get("PR_BODY", "")
DIFF = os.environ.get("DIFF", "")
GCP_PROJECT = os.environ.get("GCP_PROJECT") or os.environ.get("GOOGLE_CLOUD_PROJECT") or ""
GCP_LOCATION = os.environ.get("GCP_LOCATION") or "us-east5"
CLAUDE_MODEL = os.environ.get("CLAUDE_MODEL") or "claude-sonnet-4-6"

SKIPPED = {"skipped": True, "score": 100}

_BUDGET_REQUIREMENTS_MD = 2000
_BUDGET_ISSUE_BODY = 2000
_BUDGET_COMMENTS = 2000
_BUDGET_DIFF = 5000


def gh_get(path):
    url = f"https://api.github.com{path}"
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {GITHUB_TOKEN}",
            "Accept": "application/vnd.github+json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read())
    except Exception as e:
        print(f"[WARN] GitHub API call failed ({path}): {e}", file=sys.stderr)
        return None


def find_linked_issue(pr_body):
    if not pr_body:
        return None
    pattern = r"(?:closes?|fixes?|resolves?)\s+#(\d+)"
    m = re.search(pattern, pr_body, re.IGNORECASE)
    return int(m.group(1)) if m else None


def load_requirements_md():
    for name in ("requirements.md", "REQUIREMENTS.md", "Requirements.md"):
        p = Path(name)
        if p.exists():
            text = p.read_text(encoding="utf-8", errors="replace").strip()
            print(f"Loaded {name} ({len(text)} chars)")
            return text
    print("No requirements.md found — skipping repo-level requirements.")
    return ""


def fetch_issue_comments(issue_number):
    data = gh_get(f"/repos/{REPO}/issues/{issue_number}/comments?per_page=100")
    if not data:
        return ""
    parts = []
    for comment in data:
        if comment.get("user", {}).get("type") == "Bot":
            continue
        author = comment.get("user", {}).get("login", "unknown")
        body = (comment.get("body") or "").strip()
        if body:
            parts.append(f"@{author}: {body}")
    combined = "\n\n".join(parts)
    print(f"Fetched {len(data)} issue comments ({len(parts)} non-bot, {len(combined)} chars)")
    return combined


def call_claude(prompt):
    payload = {
        "anthropic_version": "vertex-2023-10-16",
        "max_tokens": 1500,
        "messages": [{"role": "user", "content": prompt}],
    }
    with open("req-payload.json", "w") as f:
        json.dump(payload, f)

    result = subprocess.run(
        ["gcloud", "auth", "print-access-token"], capture_output=True, text=True
    )
    if result.returncode != 0:
        print(f"[ERROR] gcloud auth failed: {result.stderr[:200]}", file=sys.stderr)
        return None
    token = result.stdout.strip()

    url = (
        f"https://{GCP_LOCATION}-aiplatform.googleapis.com/v1/projects/{GCP_PROJECT}"
        f"/locations/{GCP_LOCATION}/publishers/anthropic/models/{CLAUDE_MODEL}:rawPredict"
    )
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read())
    except Exception as e:
        print(f"[ERROR] Vertex AI call failed: {e}", file=sys.stderr)
        return None


def extract_json(text):
    depth = 0
    start = None
    for i, ch in enumerate(text):
        if ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0 and start is not None:
                return text[start : i + 1]
    return None


def score_from_gaps(gaps):
    if not gaps:
        return 100
    missing = sum(1 for g in gaps if g.get("status") == "missing")
    partial = sum(1 for g in gaps if g.get("status") == "partial")
    return max(0, 100 - missing * 25 - partial * 10)


issue_number = find_linked_issue(PR_BODY)
if not issue_number:
    print("No linked issue found in PR body — skipping requirements check.")
    with open("req.json", "w") as f:
        json.dump(SKIPPED, f)
    sys.exit(0)

issue = gh_get(f"/repos/{REPO}/issues/{issue_number}")
if not issue:
    print(f"Could not fetch issue #{issue_number} — skipping.")
    with open("req.json", "w") as f:
        json.dump(SKIPPED, f)
    sys.exit(0)

issue_title = issue.get("title", "")
issue_body = (issue.get("body") or "").strip()

requirements_md = load_requirements_md()
issue_comments = fetch_issue_comments(issue_number)

if not issue_body and not requirements_md and not issue_comments:
    print(f"Issue #{issue_number} has no body, no comments, and no requirements.md — skipping.")
    with open("req.json", "w") as f:
        json.dump(SKIPPED, f)
    sys.exit(0)

sections = []

if requirements_md:
    sections.append(
        "## Repo-level requirements (requirements.md)\n"
        + requirements_md[:_BUDGET_REQUIREMENTS_MD]
    )

if issue_body:
    sections.append(
        f"## Issue #{issue_number}: {issue_title}\n"
        + issue_body[:_BUDGET_ISSUE_BODY]
    )
else:
    sections.append(f"## Issue #{issue_number}: {issue_title}\n(no description provided)")

if issue_comments:
    sections.append(
        "## Issue comments (clarifications / scope changes)\n"
        + issue_comments[:_BUDGET_COMMENTS]
    )

requirements_block = "\n\n".join(sections)

prompt = "\n".join([
    "You are a senior engineering lead performing a requirements coverage review for a React 18/TypeScript micro-frontend (flyview-cloud-app).",
    "Your job: determine whether the PR diff fully implements ALL requirements from the sources below.",
    "",
    "Sources to check (in priority order):",
    "  1. requirements.md — repo-level requirements and scope constraints",
    "  2. Issue description — the specific feature/bug being addressed",
    "  3. Issue comments — clarifications and scope changes agreed in discussion",
    "",
    "Return ONLY a JSON object with this exact shape (no markdown, no explanation):",
    '{"summary": "<1 sentence overall assessment>", "gaps": [{"requirement": "<brief description>", "source": "requirements.md|issue|comment", "status": "missing|partial", "detail": "<what is missing or incomplete>"}]}',
    "",
    "Rules:",
    "- Only include items in 'gaps' if a requirement is clearly missing or only partially done.",
    "- If all requirements are met, return an empty gaps array: []",
    "- Focus on functional requirements (features, behaviours, constraints).",
    "- Scope changes or clarifications in comments override the original issue description.",
    "- A requirement is 'missing' if there is no code in the diff that addresses it.",
    "- A requirement is 'partial' if the diff addresses it but incompletely.",
    "- 'source' must be one of: requirements.md, issue, comment",
    "",
    "=== REQUIREMENTS ===",
    requirements_block,
    "",
    "=== PR DIFF (TypeScript files) ===",
    DIFF[:_BUDGET_DIFF],
])

print(f"Checking requirements coverage for linked issue #{issue_number}: {issue_title}")
print(f"  Sources: requirements.md={'yes' if requirements_md else 'no'}, "
      f"issue body={'yes' if issue_body else 'no'}, "
      f"comments={'yes' if issue_comments else 'no'}")

response = call_claude(prompt)
if not response:
    print("[WARN] Claude call failed — skipping requirements check.")
    with open("req.json", "w") as f:
        json.dump(SKIPPED, f)
    sys.exit(0)

raw_text = ""
try:
    raw_text = response["content"][0]["text"]
except Exception:
    try:
        raw_text = response.get("content", [{}])[0].get("text", "")
    except Exception:
        pass

json_str = extract_json(raw_text)
if not json_str:
    print(f"[WARN] Could not extract JSON from Claude response: {raw_text[:200]}")
    with open("req.json", "w") as f:
        json.dump(SKIPPED, f)
    sys.exit(0)

try:
    parsed = json.loads(json_str)
except json.JSONDecodeError as e:
    print(f"[WARN] JSON parse error: {e} — raw: {json_str[:200]}")
    with open("req.json", "w") as f:
        json.dump(SKIPPED, f)
    sys.exit(0)

gaps = parsed.get("gaps", [])
summary = parsed.get("summary", "")
score = score_from_gaps(gaps)

result = {
    "skipped": False,
    "issue_number": issue_number,
    "issue_title": issue_title,
    "score": score,
    "summary": summary,
    "gaps": gaps,
}

with open("req.json", "w") as f:
    json.dump(result, f, indent=2)

print(f"Requirements check complete: score={score}, gaps={len(gaps)}, summary={summary}")
for gap in gaps:
    src = gap.get("source", "?")
    print(f"  [{gap.get('status','?').upper()}][{src}] {gap.get('requirement','?')}: {gap.get('detail','')}")
