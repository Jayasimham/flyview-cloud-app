"""
process_feedback_command.py — updates feedback status from PR review commands.

Triggered when a maintainer/developer comments on a PR:
  /accept {github_comment_id}
  /reject {github_comment_id}
  /bypass {github_comment_id}

Finds the matching item in feedback-history.json by github_comment_id,
updates its status and resolution timestamp, then adds a reaction to the
command comment and appends a resolution note to the original inline comment.

Environment variables
---------------------
GITHUB_TOKEN      : for API auth
GITHUB_REPOSITORY : owner/repo
COMMENT_BODY      : the full text of the command comment
COMMENT_ID        : the ID of the command comment (for reaction)
PR_NUMBER         : pull request number
DATA_DIR          : path to checked-out review-data directory
"""
import json
import os
import re
import shutil
import tempfile
import urllib.error
import urllib.request
from datetime import datetime, timezone

TOKEN = os.environ.get("GITHUB_TOKEN", "")
REPO = os.environ.get("GITHUB_REPOSITORY", "")
COMMENT_BODY = os.environ.get("COMMENT_BODY", "")
COMMENT_ID = os.environ.get("COMMENT_ID", "")
IN_REPLY_TO_ID = os.environ.get("IN_REPLY_TO_ID", "")
PR_NUMBER = os.environ.get("PR_NUMBER", "")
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


m = re.match(r"^/(accept|reject|bypass)(?:\s+(\d+))?", COMMENT_BODY.strip())
if not m:
    print("No matching command found in comment — nothing to do.")
    raise SystemExit(0)

command = m.group(1)

if m.group(2):
    target_id = int(m.group(2))
elif IN_REPLY_TO_ID:
    target_id = int(IN_REPLY_TO_ID)
else:
    print("No target comment ID — use /accept {comment_id} or reply directly to an inline comment.")
    raise SystemExit(0)

print(f"Command: /{command} {target_id}")

history_path = os.path.join(DATA_DIR, "feedback-history.json")
try:
    with open(history_path) as f:
        history = json.load(f)
except Exception:
    print(f"Could not load {history_path} — aborting.")
    raise SystemExit(1)

items = history.get("items", [])
matched = None
for item in items:
    if item.get("github_comment_id") == target_id:
        matched = item
        break

if not matched:
    print(f"No finding with github_comment_id={target_id} found.")
    gh_api(
        "POST",
        f"/repos/{OWNER}/{REPO_NAME}/issues/comments/{COMMENT_ID}/reactions",
        {"content": "confused"},
    )
    raise SystemExit(0)

old_status = matched.get("status", "pending")
new_status = command + "ed"

if old_status == new_status:
    print(f"Finding {matched['id']} already {new_status} — skipping duplicate command.")
    raise SystemExit(0)

matched["status"] = new_status
matched["timestamp_resolved"] = datetime.now(timezone.utc).isoformat()

tat_resolution_minutes = None
flagged_at = matched.get("timestamp_flagged")
if flagged_at:
    try:
        t_flagged = datetime.fromisoformat(flagged_at.replace("Z", "+00:00"))
        t_resolved = datetime.now(timezone.utc)
        tat_resolution_minutes = round((t_resolved - t_flagged).total_seconds() / 60, 1)
    except Exception:
        pass
matched["tat_resolution_minutes"] = tat_resolution_minutes

dir_ = os.path.dirname(history_path)
with tempfile.NamedTemporaryFile("w", dir=dir_, delete=False, suffix=".tmp") as tmp:
    json.dump(history, tmp, indent=2)
    tmp_path = tmp.name
shutil.move(tmp_path, history_path)

print(f"Updated finding {matched['id']}: {old_status} → {matched['status']}")

reaction_map = {"accept": "+1", "reject": "-1", "bypass": "eyes"}
reaction = reaction_map.get(command, "+1")
_, reaction_status = gh_api(
    "POST",
    f"/repos/{OWNER}/{REPO_NAME}/pulls/comments/{COMMENT_ID}/reactions",
    {"content": reaction},
)
if reaction_status not in (200, 201):
    _, reaction_status = gh_api(
        "POST",
        f"/repos/{OWNER}/{REPO_NAME}/issues/comments/{COMMENT_ID}/reactions",
        {"content": reaction},
    )
print(f"Reaction posted: {reaction} (status={reaction_status})")

resolved_note = {
    "accepted": "✅ **Accepted** — developer acknowledged this finding.",
    "rejected": "❌ **Rejected** — developer marked as not applicable.",
    "bypassed": "⏭️ **Bypassed** — developer chose to defer this finding.",
}
note = resolved_note.get(matched["status"], "")
if note:
    resp, get_status = gh_api(
        "GET",
        f"/repos/{OWNER}/{REPO_NAME}/pulls/comments/{target_id}",
    )
    if get_status == 404:
        resp, get_status = gh_api(
            "GET",
            f"/repos/{OWNER}/{REPO_NAME}/issues/comments/{target_id}",
        )
        patch_url = f"/repos/{OWNER}/{REPO_NAME}/issues/comments/{target_id}"
    else:
        patch_url = f"/repos/{OWNER}/{REPO_NAME}/pulls/comments/{target_id}"
    if get_status == 200:
        existing_body = resp.get("body", "")
        already_resolved = any(
            marker in existing_body
            for marker in ("**Accepted**", "**Rejected**", "**Bypassed**")
        )
        if not already_resolved:
            new_body = existing_body + f"\n\n---\n{note}"
            _, patch_status = gh_api(
                "PATCH",
                patch_url,
                {"body": new_body},
            )
            print(f"Updated original comment {target_id} with resolution note (status={patch_status})")
