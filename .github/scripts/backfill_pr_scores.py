"""
backfill_pr_scores.py — back-fills missing PR scores in insights.json.

For each PR in feedback-history.json whose score is UNKNOWN or 0,
looks up the head SHA via GitHub API, finds the Quality Gate workflow
run for that commit, downloads the quality-report artifact, and updates
pr_scores in insights.json.

Designed to be run manually via workflow_dispatch.

Environment variables
---------------------
GITHUB_TOKEN      : API auth
GITHUB_REPOSITORY : owner/repo
DATA_DIR          : review-data directory (default: review-data)
"""
import json
import os
import sys
import urllib.error
import urllib.request
import zipfile
from io import BytesIO

TOKEN = os.environ.get("GITHUB_TOKEN", "")
REPO = os.environ.get("GITHUB_REPOSITORY", "")
DATA_DIR = os.environ.get("DATA_DIR", "review-data")

OWNER, REPO_NAME = (REPO.split("/") + ["", ""])[:2]
WORKFLOW_NAME = "PR Quality Gate"


def gh_api(path, method="GET", body=None, accept="application/vnd.github+json"):
    url = f"https://api.github.com{path}"
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(
        url, data=data, method=method,
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Accept": accept,
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    try:
        with urllib.request.urlopen(req) as resp:
            raw = resp.read()
            if resp.headers.get("Content-Type", "").startswith("application/json"):
                return json.loads(raw), resp.status
            return raw, resp.status
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read() or b"{}"), e.code
        except Exception:
            return {}, e.code


def load(name):
    path = os.path.join(DATA_DIR, name)
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return {}


def save(name, data):
    import shutil, tempfile
    path = os.path.join(DATA_DIR, name)
    dir_ = os.path.dirname(path)
    with tempfile.NamedTemporaryFile("w", dir=dir_, delete=False, suffix=".tmp") as tmp:
        json.dump(data, tmp, indent=2)
        tmp_path = tmp.name
    shutil.move(tmp_path, path)


insights = load("insights.json")
pr_scores = insights.get("pr_scores", [])

needs_backfill = [
    r for r in pr_scores
    if r.get("gate", "UNKNOWN") in ("UNKNOWN", "") or r.get("score", 0) == 0
]

if not needs_backfill:
    print("No PR scores need backfilling.")
    sys.exit(0)

print(f"Found {len(needs_backfill)} PRs needing backfill: {[r['pr'] for r in needs_backfill]}")

workflows, wf_status = gh_api(f"/repos/{OWNER}/{REPO_NAME}/actions/workflows")
if wf_status != 200:
    print(f"Failed to list workflows: {wf_status}")
    sys.exit(1)

workflow_id = None
for wf in workflows.get("workflows", []):
    if wf.get("name") == WORKFLOW_NAME:
        workflow_id = wf["id"]
        break

if not workflow_id:
    print(f"Workflow '{WORKFLOW_NAME}' not found.")
    sys.exit(1)

updated = 0
for row in needs_backfill:
    pr_num = row["pr"]
    print(f"\nBackfilling PR #{pr_num}…")

    pr_data, pr_status = gh_api(f"/repos/{OWNER}/{REPO_NAME}/pulls/{pr_num}")
    if pr_status != 200:
        print(f"  PR not found: {pr_status}")
        continue

    head_sha = pr_data.get("head", {}).get("sha", "")
    if not head_sha:
        print(f"  No head SHA found for PR #{pr_num}")
        continue

    runs, runs_status = gh_api(
        f"/repos/{OWNER}/{REPO_NAME}/actions/workflows/{workflow_id}/runs"
        f"?head_sha={head_sha}&per_page=5"
    )
    if runs_status != 200 or not runs.get("workflow_runs"):
        print(f"  No workflow runs for SHA {head_sha[:7]}")
        continue

    run = runs["workflow_runs"][0]
    run_id = run["id"]
    conclusion = run.get("conclusion", "")

    print(f"  Found run {run_id} (conclusion={conclusion})")

    artifacts, art_status = gh_api(
        f"/repos/{OWNER}/{REPO_NAME}/actions/runs/{run_id}/artifacts"
    )
    if art_status != 200:
        print(f"  Failed to list artifacts: {art_status}")
        continue

    art_id = None
    for art in artifacts.get("artifacts", []):
        if art.get("name") == "quality-report":
            art_id = art["id"]
            break

    if not art_id:
        print(f"  No quality-report artifact in run {run_id}")
        continue

    zip_bytes, zip_status = gh_api(
        f"/repos/{OWNER}/{REPO_NAME}/actions/artifacts/{art_id}/zip",
        accept="application/octet-stream",
    )
    if zip_status not in (200, 302) or not isinstance(zip_bytes, bytes):
        print(f"  Failed to download artifact: {zip_status}")
        continue

    try:
        with zipfile.ZipFile(BytesIO(zip_bytes)) as zf:
            names = zf.namelist()
            json_name = next((n for n in names if "quality-report.json" in n), None)
            if not json_name:
                print(f"  quality-report.json not found in artifact: {names}")
                continue
            report = json.loads(zf.read(json_name))
    except Exception as e:
        print(f"  Failed to parse artifact: {e}")
        continue

    gate_status = report.get("gate_status", "UNKNOWN")
    final_score = int(report.get("final_score", 0))
    print(f"  Score: {final_score}, Gate: {gate_status}")

    row["score"] = final_score
    row["gate"] = gate_status
    updated += 1

if updated > 0:
    insights["pr_scores"] = pr_scores
    save("insights.json", insights)
    print(f"\nBackfilled {updated} PR score(s).")
else:
    print("\nNo scores updated.")
