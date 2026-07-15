"""
apply_ai_fix.py — generates and applies a code fix for an accepted AI finding.

When a developer types /accept on an inline finding comment, this script:
  1. Loads the finding from feedback-history.json by github_comment_id
  2. Reads the target file and extracts ±40 lines of context around the flagged line
  3. Asks Claude (via Vertex AI) for the minimum code change to fix the issue
  4. Splices the replacement back into the file on disk

The calling workflow handles git commit and push.

Environment variables
---------------------
TARGET_COMMENT_ID : github_comment_id of the finding (int)
DATA_DIR          : path to checked-out review-data directory
ACCESS_TOKEN      : GCP Bearer token (from gcloud auth print-access-token)
GCP_PROJECT       : GCP project ID (falls back to GOOGLE_CLOUD_PROJECT)
GCP_LOCATION      : Vertex AI region  (default: us-east5)
CLAUDE_MODEL      : Claude model ID   (default: claude-sonnet-4-6)
GITHUB_OUTPUT     : path to GitHub Actions output file (set by runner)
"""
import json
import os
import re
import shutil
import sys
import tempfile
import urllib.error
import urllib.request

TARGET_COMMENT_ID = int(os.environ.get("TARGET_COMMENT_ID", "0") or "0")
DATA_DIR = os.environ.get("DATA_DIR", "review-data")
ACCESS_TOKEN = os.environ.get("ACCESS_TOKEN", "")
GCP_PROJECT = os.environ.get("GCP_PROJECT", "") or os.environ.get("GOOGLE_CLOUD_PROJECT", "")
GCP_LOCATION = os.environ.get("GCP_LOCATION", "us-east5")
CLAUDE_MODEL = os.environ.get("CLAUDE_MODEL", "claude-sonnet-4-6")
GH_OUTPUT = os.environ.get("GITHUB_OUTPUT", "/dev/null")

MAX_REPLACEMENT_SPAN = 50
CONTEXT_LINES = 40


def write_output(**kwargs):
    with open(GH_OUTPUT, "a") as fh:
        for k, v in kwargs.items():
            fh.write(f"{k}={str(v).replace(chr(10), ' ').strip()}\n")


def skip(reason):
    print(f"Skipping auto-fix: {reason}")
    write_output(fix_applied="false")
    sys.exit(0)


if not TARGET_COMMENT_ID:
    skip("no TARGET_COMMENT_ID provided")

history_path = os.path.join(DATA_DIR, "feedback-history.json")
try:
    with open(history_path) as f:
        history = json.load(f)
except Exception as e:
    skip(f"could not load feedback-history.json: {e}")

matched = None
for item in history.get("items", []):
    if item.get("github_comment_id") == TARGET_COMMENT_ID:
        matched = item
        break

if not matched:
    skip(f"no finding with github_comment_id={TARGET_COMMENT_ID}")

file_path = matched.get("file", "")
line_num = matched.get("line")
severity = matched.get("severity", "medium")
ftype = matched.get("type", "")
message = matched.get("message", "")

print(f"Finding: {severity} | {ftype} | {file_path}:{line_num}")
print(f"Message: {message}")

if not line_num:
    skip("no line number on finding (fallback/summary comment — cannot place fix)")

if not file_path or not os.path.exists(file_path):
    skip(f"file not found on disk: {file_path!r}")

with open(file_path, encoding="utf-8", errors="replace") as f:
    lines = f.readlines()

total_lines = len(lines)
start_ctx = max(0, line_num - CONTEXT_LINES - 1)
end_ctx = min(total_lines, line_num + CONTEXT_LINES)

numbered_context = ""
for i, line in enumerate(lines[start_ctx:end_ctx], start=start_ctx + 1):
    marker = ">>>" if i == line_num else "   "
    numbered_context += f"{marker} {i:4d} | {line}"

# Detect language for code fence
if file_path.endswith(".tsx"):
    lang = "tsx"
elif file_path.endswith(".ts"):
    lang = "typescript"
else:
    lang = "typescript"

prompt = f"""You are an expert TypeScript/React code fixer for a production micro-frontend application (flyview-cloud-app).
The app uses React 18, TypeScript, Vite, Module Federation, TanStack Query, i18next, Zustand, and Axios.

An automated code review tool has flagged a specific issue:

**Finding:**
- File: {file_path}
- Flagged line: {line_num}
- Severity: {severity}
- Type: {ftype}
- Issue: {message}

**File context** (flagged line marked with `>>>`):
```{lang}
{numbered_context}
```

**Task:** Provide the MINIMUM code change to fix this specific issue. Rules:
- Only change what is necessary to resolve the flagged issue
- Do NOT refactor, rename variables, or touch unrelated code
- Preserve the existing indentation and coding style
- The replacement must be syntactically valid TypeScript/TSX

Respond with ONLY valid JSON — no markdown, no explanation outside the JSON:
{{"can_fix": true, "start_line": <first line to replace, 1-indexed>, "end_line": <last line to replace inclusive, 1-indexed>, "replacement": "<replacement code as a string; use \\n for newlines>", "explanation": "<one sentence describing what was changed>"}}

If the fix cannot be safely determined from the available context alone, respond with:
{{"can_fix": false, "reason": "<brief reason>"}}"""

if not ACCESS_TOKEN or not GCP_PROJECT:
    skip("missing ACCESS_TOKEN or GCP_PROJECT")

payload = {
    "anthropic_version": "vertex-2023-10-16",
    "max_tokens": 1024,
    "messages": [{"role": "user", "content": prompt}],
}

endpoint = (
    f"https://{GCP_LOCATION}-aiplatform.googleapis.com/v1/projects/{GCP_PROJECT}"
    f"/locations/{GCP_LOCATION}/publishers/anthropic/models/{CLAUDE_MODEL}:rawPredict"
)

req = urllib.request.Request(
    endpoint,
    data=json.dumps(payload).encode(),
    method="POST",
    headers={
        "Authorization": f"Bearer {ACCESS_TOKEN}",
        "Content-Type": "application/json",
    },
)

try:
    with urllib.request.urlopen(req) as resp:
        response = json.loads(resp.read())
    text = response.get("content", [{}])[0].get("text", "")
except Exception as e:
    skip(f"Claude API call failed: {e}")

print(f"Claude response (first 300 chars): {text[:300]}")

fix = None
try:
    candidates = [m.group(0) for m in re.finditer(r'\{[\s\S]*?\}', text)]
    for candidate in reversed(candidates):
        try:
            parsed = json.loads(candidate)
            if isinstance(parsed, dict) and 'can_fix' in parsed:
                fix = parsed
                break
        except Exception:
            continue
    if fix is None:
        for m in re.finditer(r'\{', text):
            start = m.start()
            depth = 0
            for i, ch in enumerate(text[start:]):
                if ch == '{':
                    depth += 1
                elif ch == '}':
                    depth -= 1
                if depth == 0:
                    candidate = text[start:start + i + 1]
                    try:
                        parsed = json.loads(candidate)
                        if isinstance(parsed, dict) and 'can_fix' in parsed:
                            fix = parsed
                        break
                    except Exception:
                        break
            if fix is not None:
                break
except Exception as e:
    skip(f"failed to parse Claude response as JSON: {e}")

if not fix:
    skip("Claude returned no parseable JSON")

if not fix.get("can_fix"):
    skip(f"Claude cannot fix: {fix.get('reason', 'unknown')}")

try:
    start_line = int(fix["start_line"])
    end_line = int(fix["end_line"])
    replacement = str(fix["replacement"])
    explanation = str(fix.get("explanation", "Auto-fix applied")).replace("\n", " ").strip()
except (KeyError, ValueError) as e:
    skip(f"invalid fix structure from Claude: {e}")

if start_line < 1 or end_line > total_lines or start_line > end_line:
    skip(f"line range {start_line}-{end_line} out of bounds (file has {total_lines} lines)")

if end_line - start_line >= MAX_REPLACEMENT_SPAN:
    skip(f"replacement span {end_line - start_line} lines exceeds safety limit of {MAX_REPLACEMENT_SPAN}")

if start_line < max(1, line_num - MAX_REPLACEMENT_SPAN) or end_line > min(total_lines, line_num + MAX_REPLACEMENT_SPAN):
    skip(f"replacement range {start_line}-{end_line} is too far from flagged line {line_num}")

replacement_lines = replacement.splitlines()
replacement_lines = [ln if ln.endswith("\n") else ln + "\n" for ln in replacement_lines]

if not replacement_lines:
    skip("Claude returned an empty replacement")

new_lines = lines[: start_line - 1] + replacement_lines + lines[end_line:]
new_content = "".join(new_lines)

# Atomic write — no Python AST validation for TypeScript files
file_dir = os.path.dirname(os.path.abspath(file_path))
with tempfile.NamedTemporaryFile("w", dir=file_dir, delete=False, suffix=".tmp", encoding="utf-8") as tmp:
    tmp_path = tmp.name
    tmp.write(new_content)

shutil.move(tmp_path, file_path)

print(f"Applied fix to {file_path} lines {start_line}-{end_line}")
print(f"Explanation: {explanation}")

write_output(
    fix_applied="true",
    fix_file=file_path,
    fix_explanation=explanation,
    fix_start=start_line,
    fix_end=end_line,
)
