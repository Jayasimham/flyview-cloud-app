"""
detect_accepted_fixes.py — runs on every push to a PR branch.

For each finding in feedback-history.json with status="accepted" for this PR,
checks if the flagged file:line was modified in the new commits. If yes,
patches the original GitHub inline comment to append:
  ✅ Fix detected in commit {sha} ({date})

Environment variables
---------------------
GITHUB_TOKEN      : API auth
GITHUB_REPOSITORY : owner/repo
PR_NUMBER         : pull request number
PR_HEAD_SHA       : latest commit SHA on the branch
BASE_REF          : base branch (default: main)
DATA_DIR          : review-data directory path
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request
from datetime import datetime, timezone

TOKEN = os.environ.get("GITHUB_TOKEN", "")
REPO = os.environ.get("GITHUB_REPOSITORY", "")
PR_NUMBER = int(os.environ.get("PR_NUMBER", "0"))
HEAD_SHA = os.environ.get("PR_HEAD_SHA", "")
BASE_REF = os.environ.get("BASE_REF", "main")
DATA_DIR = os.environ.get("DATA_DIR", "review-data")

OWNER, REPO_NAME = (REPO.split("/") + ["", ""])[:2]


def gh_api(method, path, body=None):
    url = f"https://api.github.com{path}"
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(
        url, data=data, method=method,
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req) as resp:
            return json.loads(resp.read()), resp.status
    except urllib.error.HTTPError as e:
        return json.loads(e.read() or b"{}"), e.code


def get_diff_lines():
    try:
        result = subprocess.run(
            ["git", "diff", f"origin/{BASE_REF}...HEAD", "--unified=0"],
            capture_output=True, text=True,
        )
        diff_text = result.stdout
    except Exception:
        return {}
    changed = {}
    current_file = None
    for line in diff_text.splitlines():
        if line.startswith("+++ b/"):
            current_file = line[6:]
            changed.setdefault(current_file, set())
        elif line.startswith("@@ ") and current_file:
            m = re.search(r"\+(\d+)(?:,(\d+))?", line)
            if m:
                start = int(m.group(1))
                count = int(m.group(2)) if m.group(2) is not None else 1
                for ln in range(start, start + max(count, 1)):
                    changed[current_file].add(ln)
    return changed


history_path = os.path.join(DATA_DIR, "feedback-history.json")
try:
    with open(history_path) as f:
        history = json.load(f)
except Exception:
    print("No feedback-history.json found — nothing to check.")
    raise SystemExit(0)

items = history.get("items", [])
accepted_items = [
    i for i in items
    if i.get("pr") == PR_NUMBER
    and i.get("status") == "accepted"
    and i.get("github_comment_id")
    and not i.get("fix_commit_sha")
]

if not accepted_items:
    print(f"No accepted findings without fix annotation for PR #{PR_NUMBER}.")
    raise SystemExit(0)

diff_lines = get_diff_lines()
short_sha = HEAD_SHA[:7] if HEAD_SHA else "unknown"
today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

annotated = 0
for item in accepted_items:
    file_path = item.get("file", "")
    line_num = item.get("line")
    comment_id = item.get("github_comment_id")

    if not file_path or line_num is None or not comment_id:
        continue

    changed_in_file = diff_lines.get(file_path, set())
    proximity_range = set(range(max(1, line_num - 5), line_num + 6))
    if not changed_in_file.intersection(proximity_range):
        continue

    resp, get_status = gh_api(
        "GET",
        f"/repos/{OWNER}/{REPO_NAME}/pulls/comments/{comment_id}",
    )
    if get_status == 404:
        resp, get_status = gh_api(
            "GET",
            f"/repos/{OWNER}/{REPO_NAME}/issues/comments/{comment_id}",
        )
        patch_url = f"/repos/{OWNER}/{REPO_NAME}/issues/comments/{comment_id}"
    else:
        patch_url = f"/repos/{OWNER}/{REPO_NAME}/pulls/comments/{comment_id}"
    if get_status != 200:
        continue

    existing_body = resp.get("body", "")
    if "Fix detected in commit" in existing_body:
        continue

    fix_note = f"\n\n---\n🔧 **Fix detected in commit `{short_sha}`** ({today})"
    _, patch_status = gh_api(
        "PATCH",
        patch_url,
        {"body": existing_body + fix_note},
    )
    if patch_status in (200, 201):
        item["fix_commit_sha"] = HEAD_SHA
        item["fix_detected_at"] = datetime.now(timezone.utc).isoformat()
        annotated += 1
        print(f"  Fix annotated: {file_path}:{line_num} → comment {comment_id}")
    else:
        print(f"  Patch failed ({patch_status}) for comment {comment_id}")

if annotated > 0:
    dir_ = os.path.dirname(history_path)
    with tempfile.NamedTemporaryFile("w", dir=dir_, delete=False, suffix=".tmp") as tmp:
        json.dump(history, tmp, indent=2)
        tmp_path = tmp.name
    shutil.move(tmp_path, history_path)
    print(f"Annotated {annotated} finding(s) with fix commit.")
else:
    print("No new fix annotations — no changes to feedback-history.json.")
