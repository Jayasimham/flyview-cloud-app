"""
bug_slip_detector.py — detects PR Review Slips when a bug is reported or fixed.

Adapted for flyview-cloud-app (React 18/TypeScript/Vite micro-frontend).
Key changes from Flask version:
  - Tracks src/**/*.ts(x) instead of app/**/*.py
  - Claude prompts reference React/TypeScript instead of Flask/Python

A PR Review Slip occurs when:
  - A bug is filed against code that our AI system previously reviewed
  - The prior review either missed it (no findings) or developer bypassed findings

Trigger paths
-------------
Issue-level (EVENT_TYPE = bug_rejected | bug_reopened):
  Fires when a bug issue is closed as not_planned (rejection) or reopened.

PR-level (EVENT_TYPE = bug_fix_pr_opened):
  Fires when a PR that references a bug issue via "Closes/Fixes/Resolves #N"
  is opened. FIX_PR_NUMBER is set to the fix PR number.
  Only PRs merged BEFORE the fix PR are attributed as the source of the slip.

Environment variables
---------------------
GITHUB_TOKEN        : API auth
GITHUB_REPOSITORY   : owner/repo
ISSUE_NUMBER        : the bug issue number
ISSUE_TITLE         : bug issue title
ISSUE_BODY          : bug issue body
FIX_PR_NUMBER       : PR number of the fix PR (0 for issue-level events)
EVENT_TYPE          : bug_filed | bug_rejected | bug_reopened |
                      bug_fix_pr_opened | bug_fix_pr_merged
DATA_DIR            : review-data directory path
GCP_PROJECT         : GCP project ID
GCP_LOCATION        : GCP location
CLAUDE_MODEL        : Claude model ID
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
ISSUE_NUMBER = int(os.environ.get("ISSUE_NUMBER", "0"))
ISSUE_TITLE = os.environ.get("ISSUE_TITLE", "")
ISSUE_BODY = os.environ.get("ISSUE_BODY", "")
FIX_PR_NUMBER = int(os.environ.get("FIX_PR_NUMBER", "0"))
EVENT_TYPE = os.environ.get("EVENT_TYPE", "bug_rejected")
DATA_DIR = os.environ.get("DATA_DIR", "review-data")
GCP_PROJECT = (
    os.environ.get("GCP_PROJECT") or
    os.environ.get("GOOGLE_CLOUD_PROJECT") or
    ""
)
GCP_LOCATION = os.environ.get("GCP_LOCATION") or "us-east5"
CLAUDE_MODEL = os.environ.get("CLAUDE_MODEL") or "claude-sonnet-4-6"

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


def call_claude(prompt):
    if not GCP_PROJECT:
        print("[ERROR] GCP_PROJECT is empty — skipping Claude call.")
        return ""
    if not GCP_LOCATION:
        print("[ERROR] GCP_LOCATION is empty — skipping Claude call.")
        return ""
    try:
        access_token = subprocess.check_output(
            ["gcloud", "auth", "print-access-token"], text=True
        ).strip()
    except Exception as e:
        print(f"[ERROR] gcloud auth failed: {e}")
        return ""
    payload = {
        "anthropic_version": "vertex-2023-10-16",
        "max_tokens": 512,
        "messages": [{"role": "user", "content": prompt}],
    }
    url = (
        f"https://{GCP_LOCATION}-aiplatform.googleapis.com/v1/projects/{GCP_PROJECT}"
        f"/locations/{GCP_LOCATION}/publishers/anthropic/models/{CLAUDE_MODEL}:rawPredict"
    )
    print(f"[DEBUG] Vertex AI project={GCP_PROJECT} location={GCP_LOCATION} model={CLAUDE_MODEL}")
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        method="POST",
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req) as resp:
            result = json.loads(resp.read())
            return result.get("content", [{}])[0].get("text", "")
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        print(f"[ERROR] Vertex AI HTTP {e.code}: {body[:500]}")
        return ""
    except Exception as e:
        print(f"[ERROR] Vertex AI call failed: {e}")
        return ""


def load(name):
    path = os.path.join(DATA_DIR, name)
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return {}


def _extract_functions_from_patches(pr_files_resp):
    """Extract {filename: [function_names]} from GitHub PR files API response."""
    result = {}
    for entry in pr_files_resp:
        fname = entry.get("filename", "")
        patch = entry.get("patch", "") or ""
        fns = set()
        for line in patch.splitlines():
            if line.startswith("@@"):
                m = re.search(r"@@[^@]*@@\s*(.*)", line)
                if m:
                    # Match TypeScript/React function/component names
                    fn_m = re.search(r"(?:function|class|const|=>)\s+(\w+)", m.group(1))
                    if fn_m:
                        fns.add(fn_m.group(1))
        if fns:
            result[fname] = sorted(fns)
    return result


def is_trackable_file(filename):
    """Return True if a file is a trackable TypeScript source file."""
    return (
        filename.startswith("src/")
        and (filename.endswith(".ts") or filename.endswith(".tsx"))
        and ".test." not in filename
        and ".spec." not in filename
    )


def get_reviewed_prs_containing_files(affected_files, affected_functions=None, max_prs=15):
    """Return list of reviewed PR numbers (most-recent first) whose diff touched
    any of the affected files."""
    if not affected_files:
        return []

    af_set = set(affected_files)
    af_clean_set = {af.removeprefix("src/").lstrip("/") for af in af_set}
    fn_set = set(affected_functions or [])

    def _file_matches(filename):
        if filename in af_set:
            return True
        for clean in af_clean_set:
            if filename.endswith(clean) or clean in filename:
                return True
        return False

    def _match_level(entry):
        if not _file_matches(entry.get("file", "")):
            return None
        entry_fns = set(entry.get("changed_functions") or [])
        if fn_set and entry_fns and fn_set & entry_fns:
            return "function"
        return "file"

    history = load("feedback-history.json")
    reviewed_files_index = history.get("reviewed_files", [])
    if reviewed_files_index:
        fn_matched, file_matched, seen = [], [], set()
        for entry in reversed(reviewed_files_index):
            pr_num = entry.get("pr")
            if not pr_num or pr_num in seen:
                continue
            level = _match_level(entry)
            if level == "function":
                fn_matched.append(pr_num)
                seen.add(pr_num)
            elif level == "file":
                file_matched.append(pr_num)
                seen.add(pr_num)
            if len(fn_matched) + len(file_matched) >= max_prs:
                break
        combined = fn_matched + [p for p in file_matched if p not in set(fn_matched)]
        if combined:
            print(f"[review-check] Reviewed PRs (index) — function-match: {fn_matched}, file-match: {file_matched}")
            return combined[:max_prs]
        if reviewed_files_index:
            print(f"[review-check] reviewed_files index present — no match for files={affected_files} fns={list(fn_set)}")
            return []

    print("[review-check] No reviewed_files index — falling back to GitHub API")
    insights_data = load("insights.json")
    pr_scores = insights_data.get("pr_scores", [])
    recent_prs = [p["pr"] for p in reversed(pr_scores) if p.get("pr")][:max_prs]

    matched = []
    for pr_num in recent_prs:
        files_resp, status = gh_api("GET", f"/repos/{OWNER}/{REPO_NAME}/pulls/{pr_num}/files?per_page=100")
        if status != 200 or not isinstance(files_resp, list):
            continue
        if not any(_file_matches(f.get("filename", "")) for f in files_resp):
            continue
        pr_fns = _extract_functions_from_patches(files_resp)
        found_fns = {fn for fns in pr_fns.values() for fn in fns}
        if fn_set and found_fns and fn_set & found_fns:
            print(f"[review-check] PR #{pr_num} — function-level match: {fn_set & found_fns}")
        matched.append(pr_num)
    print(f"[review-check] Reviewed PRs (API fallback): {matched}")
    return matched


def check_reopen_context(issue_number):
    events_resp, status = gh_api(
        "GET", f"/repos/{OWNER}/{REPO_NAME}/issues/{issue_number}/events?per_page=100"
    )
    if status != 200 or not isinstance(events_resp, list):
        print(f"[reopen-check] Could not fetch issue events (status={status})")
        return False, None

    was_reopened = any(e.get("event") == "reopened" for e in events_resp)
    if not was_reopened:
        return False, None

    print(f"[reopen-check] Issue #{issue_number} was previously closed and reopened")

    slip_data = load("slip-tracker.json")
    prev_slips = [
        s for s in slip_data.get("slips", [])
        if s.get("bug_issue") == issue_number
    ]
    if not prev_slips:
        print("[reopen-check] No previous slip record found — treating as first fix")
        return True, None

    last_slip = prev_slips[-1]
    prev_pr = last_slip.get("fix_pr")
    if not prev_pr:
        m = re.search(r"_pr(\d+)$", last_slip.get("id", ""))
        prev_pr = int(m.group(1)) if m else None

    print(f"[reopen-check] Previous fix PR: #{prev_pr}")
    return True, prev_pr


def save(name, data):
    path = os.path.join(DATA_DIR, name)
    dir_ = os.path.dirname(path)
    with tempfile.NamedTemporaryFile("w", dir=dir_, delete=False, suffix=".tmp") as tmp:
        json.dump(data, tmp, indent=2)
        tmp_path = tmp.name
    shutil.move(tmp_path, path)


def now_iso():
    return datetime.now(timezone.utc).isoformat()


# ------------------------------------------------------------------
# Step 1: Identify affected files
# ------------------------------------------------------------------
affected_files = []
affected_functions = []
identify_confidence = "low"
slip_type = None
grade = None
is_reopen = False
prev_fix_pr = None

if FIX_PR_NUMBER:
    print(f"PR-level event — fetching changed files from fix PR #{FIX_PR_NUMBER}...")
    pr_files_resp, pr_files_status = gh_api(
        "GET", f"/repos/{OWNER}/{REPO_NAME}/pulls/{FIX_PR_NUMBER}/files?per_page=100"
    )
    if pr_files_status == 200 and isinstance(pr_files_resp, list):
        affected_files = [
            f["filename"] for f in pr_files_resp
            if is_trackable_file(f.get("filename", ""))
        ]
        pr_fn_map = _extract_functions_from_patches(pr_files_resp)
        affected_functions = sorted({
            fn
            for fname, fns in pr_fn_map.items()
            if fname in affected_files
            for fn in fns
        })
        identify_confidence = "high"
        print(f"Affected files from fix PR diff: {affected_files} (confidence: high)")
        print(f"Affected functions from fix PR diff: {affected_functions}")
    else:
        print(f"[WARN] Could not fetch fix PR #{FIX_PR_NUMBER} files (status={pr_files_status})")
        identify_confidence = "low"

    if not affected_files:
        print("Fix PR had no trackable src/*.ts(x) changes — proceeding with empty affected_files.")
        identify_confidence = "medium"

    is_reopen, prev_fix_pr = check_reopen_context(ISSUE_NUMBER)

    prev_fix_pr_functions = {}
    overlap_functions = []

    if is_reopen and prev_fix_pr:
        _history_tmp = load("feedback-history.json")
        for entry in _history_tmp.get("reviewed_files", []):
            if entry.get("pr") == prev_fix_pr and entry.get("changed_functions"):
                prev_fix_pr_functions[entry["file"]] = entry["changed_functions"]

        if not prev_fix_pr_functions:
            print(f"[reopen] reviewed_files index missing PR #{prev_fix_pr} — fetching from API")
            _prev_resp, _prev_st = gh_api(
                "GET", f"/repos/{OWNER}/{REPO_NAME}/pulls/{prev_fix_pr}/files?per_page=100"
            )
            if _prev_st == 200 and isinstance(_prev_resp, list):
                prev_fix_pr_functions = _extract_functions_from_patches(_prev_resp)

        print(f"[reopen] PR #{prev_fix_pr} changed functions: {prev_fix_pr_functions}")

        af_clean = {af.removeprefix("src/").lstrip("/") for af in affected_files}
        b_fn_set = set(affected_functions)
        for fname, fns in prev_fix_pr_functions.items():
            fname_clean = fname.removeprefix("src/").lstrip("/")
            if fname in affected_files or fname_clean in af_clean:
                overlap_functions.extend(set(fns) & b_fn_set)
        overlap_functions = sorted(set(overlap_functions))

        if overlap_functions:
            print(f"[reopen] Function overlap (PR #{prev_fix_pr} ∩ PR #{FIX_PR_NUMBER}): {overlap_functions}")
        else:
            print(f"[reopen] No function-level overlap — PRs touch different functions in same files")

else:
    fallback_files = list(dict.fromkeys(re.findall(r'src/[\w/]+\.tsx?', ISSUE_BODY or "")))
    if fallback_files:
        print(f"Regex fallback: found explicit file mentions in issue body: {fallback_files}")

    print(f"Issue-level event — asking Claude to identify affected files for issue #{ISSUE_NUMBER}...")
    identify_prompt = f"""A bug was reported for a React 18/TypeScript micro-frontend application (flyview-cloud-app).

Bug #{ISSUE_NUMBER}: {ISSUE_TITLE}
{ISSUE_BODY or "(no description)"}

The app has pages in src/pages/, API utilities in src/utils/api/, routing in src/router/, and shared components in src/components/.

Identify the most likely affected source files (src/ paths ending in .ts or .tsx) and function/component names.
Return ONLY valid JSON:
{{"affected_files": ["src/pages/Findings/index.tsx"], "affected_functions": ["FindingsPage", "useFindings"], "confidence": "high|medium|low"}}

Be conservative — only list files you are highly confident are related."""

    identify_text = call_claude(identify_prompt)
    try:
        m = re.search(r"\{[\s\S]*\}", identify_text)
        if m:
            parsed = json.loads(m.group(0))
            affected_files = parsed.get("affected_files", [])
            affected_functions = parsed.get("affected_functions", [])
            identify_confidence = parsed.get("confidence", "low")
    except Exception:
        pass

    if fallback_files:
        merged = list(dict.fromkeys(
            affected_files + [f for f in fallback_files if f not in affected_files]
        ))
        if merged != affected_files:
            print(f"Merged fallback files into Claude result: {merged}")
            affected_files = merged
        if affected_files and identify_confidence == "low":
            identify_confidence = "medium"
            print("Confidence upgraded to medium due to explicit file mention in issue body.")

    print(f"Affected files: {affected_files} (confidence: {identify_confidence})")

    if EVENT_TYPE == "bug_rejected":
        if not affected_files:
            print("Bug rejection with no identified files — recording with empty affected_files.")
            affected_files = fallback_files
    elif not affected_files or identify_confidence == "low":
        print("Low confidence identification — posting informational comment on issue.")
        _, status = gh_api(
            "POST",
            f"/repos/{OWNER}/{REPO_NAME}/issues/{ISSUE_NUMBER}/comments",
            {"body": f"""## 🔍 Bug Slip Detection — Insufficient Confidence

The AI review slip detection system analyzed this bug but could not identify affected source files with sufficient confidence.

**What this means:** The system could not reliably match this bug to specific files in the codebase, so no slip record has been created.

**To improve future detection:** Include explicit file paths (e.g. `src/pages/Findings/index.tsx`) or component names in the bug description.

---
*Powered by Claude via GCP Vertex AI*"""},
        )
        print(f"Informational comment posted (status={status})")
        raise SystemExit(0)

# ------------------------------------------------------------------
# Step 2: Cross-reference with feedback-history.json
# ------------------------------------------------------------------
history = load("feedback-history.json")
items = history.get("items", [])

from datetime import timedelta
cutoff = datetime.now(timezone.utc) - timedelta(days=90)

related_items = []
for item in items:
    item_file = item.get("file", "")
    if affected_files and not any(
        item_file.endswith(af.removeprefix("src/").lstrip("/")) or af in item_file
        for af in affected_files
    ):
        continue
    flagged_at = item.get("timestamp_flagged", "")
    try:
        t = datetime.fromisoformat(flagged_at.replace("Z", "+00:00"))
        if t < cutoff:
            continue
    except Exception:
        continue
    related_items.append(item)

if is_reopen and prev_fix_pr and related_items:
    prev_pr_items = [i for i in related_items if i.get("pr") == prev_fix_pr]
    if prev_pr_items:
        overlap_fn_set = set(overlap_functions) if overlap_functions else set()
        if overlap_fn_set:
            in_overlap, uncertain = [], []
            for item in prev_pr_items:
                loc = item.get("location") or item.get("file") or ""
                msg = item.get("message", "")
                if any(fn in loc or fn in msg for fn in overlap_fn_set):
                    in_overlap.append(item)
                else:
                    uncertain.append(item)
            if in_overlap:
                print(f"[reopen] Narrowed {len(prev_pr_items)} findings → {len(in_overlap)} in overlap zone {overlap_functions}")
                related_items = in_overlap
            else:
                print(f"[reopen] No findings in overlap zone — keeping all {len(prev_pr_items)} file-level findings")
                related_items = prev_pr_items
        else:
            print(f"[reopen] Scoping to {len(prev_pr_items)} file-level findings from PR #{prev_fix_pr}")
            related_items = prev_pr_items
    else:
        print(f"[reopen] No findings from previous fix PR #{prev_fix_pr} — keeping full 90-day window")

if not related_items:
    print("No related findings in the last 90 days — cannot determine slip grade.")
    if EVENT_TYPE == "bug_rejected":
        slip_type = "bug_rejection"
        grade = "N/A"
        related_prs = []
        bypassed = []
    elif EVENT_TYPE == "bug_fix_pr_opened":
        grade_a_functions = overlap_functions if (is_reopen and overlap_functions) else affected_functions
        reviewed_prs_with_file = get_reviewed_prs_containing_files(affected_files, grade_a_functions)
        if reviewed_prs_with_file:
            print(f"Files were reviewed in PR(s) {reviewed_prs_with_file} but had no findings — Grade A slip.")
            slip_type = "pr_review_slip"
            grade = "A"
            related_prs = []
            bypassed = []
        else:
            print("Affected files have not been reviewed in any recent PR — posting informational comment.")
            files_str = ", ".join(f"`{f}`" for f in affected_files[:3]) if affected_files else "None identified"
            _, status = gh_api(
                "POST",
                f"/repos/{OWNER}/{REPO_NAME}/issues/{ISSUE_NUMBER}/comments",
                {"body": f"""## 🔍 Bug Slip Detection — No Prior Review Context

The AI review slip detection system analyzed this bug. Affected files were identified, but **no AI review activity was found for these files in the last 90 days**.

| Field | Value |
|-------|-------|
| Identified Files | {files_str} |
| Lookback Window | 90 days |

This means these files either haven't been through a PR with AI review recently, or the bug is in code outside the reviewed paths. No slip record has been created.

---
*Powered by Claude via GCP Vertex AI*"""},
            )
            print(f"Informational comment posted (status={status})")
            raise SystemExit(0)
    else:
        print(f"Unhandled EVENT_TYPE '{EVENT_TYPE}' with no related items — skipping.")
        raise SystemExit(0)
else:
    candidate_prs = list(set(i.get("pr") for i in related_items if i.get("pr")))
    merged_pr_data = []
    for pr_num in candidate_prs:
        pr_data, pr_status = gh_api("GET", f"/repos/{OWNER}/{REPO_NAME}/pulls/{pr_num}")
        if pr_status == 200 and pr_data.get("merged_at"):
            merged_pr_data.append((pr_num, pr_data["merged_at"]))
        elif pr_status == 200:
            print(f"PR #{pr_num} not merged — excluding from slip attribution")
        else:
            print(f"PR #{pr_num} API lookup failed (status={pr_status}) — excluding")

    if FIX_PR_NUMBER:
        fix_pr_data, fix_status = gh_api("GET", f"/repos/{OWNER}/{REPO_NAME}/pulls/{FIX_PR_NUMBER}")
        fix_anchor = fix_pr_data.get("merged_at") or fix_pr_data.get("created_at", "")
        before_fix = [
            (num, merged_at) for num, merged_at in merged_pr_data
            if num != FIX_PR_NUMBER and (not fix_anchor or merged_at < fix_anchor)
        ]
        print(f"Fix PR #{FIX_PR_NUMBER} anchor={fix_anchor}. Pre-fix PRs: {[n for n, _ in before_fix]}")
        merged_pr_data = before_fix

    merged_pr_data.sort(key=lambda x: x[1], reverse=True)
    related_prs = [pr_num for pr_num, _ in merged_pr_data]
    bypassed = [i for i in related_items if i.get("status") in ("bypassed", "unaddressed")]
    accepted = [i for i in related_items if i.get("status") == "accepted"]

    if EVENT_TYPE == "bug_rejected":
        slip_type = "bug_rejection"
        grade = "N/A"
    elif not related_prs:
        if related_items:
            print(f"[WARN] {len(related_items)} related items found but none have a valid pr number — grading as A")
        grade = "A"
        slip_type = "pr_review_slip"
    elif bypassed:
        grade = "B"
        slip_type = "pr_review_slip"
    else:
        unaddressed = [i for i in related_items if i.get("status") in ("pending", "unaddressed")]
        if unaddressed:
            grade = "B"
        elif is_reopen:
            grade = "B"
        else:
            grade = "C"
        slip_type = "pr_review_slip"

# ------------------------------------------------------------------
# Step 3: Ask Claude if bypassed findings are topically related
# ------------------------------------------------------------------
related_bypassed_context = ""
prevented_by_bypassed = False
topically_related = []

if bypassed:
    bypass_summary = "\n".join(
        f"- PR #{i['pr']}: [{i['severity']}] {i['message'][:100]} (status: {i['status']})"
        for i in bypassed[:5]
    )
    reopen_extra = ""
    if is_reopen and prev_fix_pr:
        overlap_desc = (
            f"Function overlap zone (changed by BOTH PRs): {overlap_functions}"
            if overlap_functions else
            "Function overlap zone: unknown — the two PRs touch different functions"
        )
        reopen_extra = (
            f"\nContext: this is a REOPEN — the bug persisted after PR #{prev_fix_pr} was merged.\n"
            f"PR #{prev_fix_pr} (previous fix) changed functions: "
            f"{sorted({fn for fns in prev_fix_pr_functions.values() for fn in fns}) or 'unknown'}.\n"
            f"PR #{FIX_PR_NUMBER} (current fix) changes functions: {affected_functions or 'unknown'}.\n"
            f"{overlap_desc}.\n"
            f"Scope your relevance analysis to findings that relate to the overlap zone specifically.\n"
            f"Additional question: would acting on the bypassed findings below have prevented the reopen?\n"
        )

    relate_prompt = f"""Bug #{ISSUE_NUMBER}: {ISSUE_TITLE}
{ISSUE_BODY[:500] or "(no description)"}
{reopen_extra}
The following AI recommendations were bypassed/ignored in PR(s) that touched the same files:
{bypass_summary}

Are any of these bypassed recommendations topically related to this bug?{' Would acting on them have prevented the reopen?' if is_reopen else ''}
Return ONLY valid JSON: {{"related_bypassed": [0-based indexes of related items], "prevented_by_bypassed": true_or_false, "explanation": "brief explanation"}}"""

    relate_text = call_claude(relate_prompt)
    try:
        m = re.search(r"\{[\s\S]*\}", relate_text)
        if m:
            relate_parsed = json.loads(m.group(0))
            related_indexes = relate_parsed.get("related_bypassed", [])
            related_explanation = relate_parsed.get("explanation", "")
            prevented_by_bypassed = relate_parsed.get("prevented_by_bypassed", False)
            topically_related = [bypassed[i] for i in related_indexes if i < len(bypassed)]
            if topically_related:
                related_bypassed_context = "\n\n**⚠️ Related bypassed recommendations:**\n"
                for rb in topically_related:
                    related_bypassed_context += f"- PR #{rb['pr']}: [{rb['severity']}] {rb['message'][:100]}\n"
                related_bypassed_context += f"\n_{related_explanation}_"
    except Exception:
        pass

# ------------------------------------------------------------------
# Step 4: Record in slip-tracker.json
# ------------------------------------------------------------------
if slip_type is None or grade is None:
    print("[ERROR] slip_type or grade not determined — skipping record write.")
    raise SystemExit(1)

slip_data = load("slip-tracker.json")
if not slip_data:
    slip_data = {"version": "1.0", "slips": [], "total_slips": 0, "slip_rate": None, "slip_grade_breakdown": {"A": 0, "B": 0, "C": 0}}

slip_id = f"slip_{ISSUE_NUMBER}_pr{FIX_PR_NUMBER}" if FIX_PR_NUMBER else f"slip_{ISSUE_NUMBER}_{EVENT_TYPE[:3]}"
existing_slip_ids = {s.get("id") for s in slip_data.get("slips", [])}
if slip_id not in existing_slip_ids:
    slip_entry = {
        "id": slip_id,
        "type": slip_type,
        "grade": grade,
        "bug_issue": ISSUE_NUMBER,
        "fix_pr": FIX_PR_NUMBER or None,
        "is_reopen": is_reopen,
        "affected_files": affected_files,
        "affected_functions": affected_functions,
        "related_prs": related_prs,
        "bypassed_findings": [{"id": i["id"], "message": i["message"], "pr": i.get("pr")} for i in bypassed[:5]],
        "detected_at": now_iso(),
    }
    slip_data.setdefault("slips", []).append(slip_entry)

all_slips = slip_data["slips"]
slip_data["total_slips"] = len(all_slips)
grade_counts = {"A": 0, "B": 0, "C": 0}
for s in all_slips:
    g = s.get("grade", "")
    if g in grade_counts:
        grade_counts[g] += 1
slip_data["slip_grade_breakdown"] = grade_counts
save("slip-tracker.json", slip_data)

insights_data = load("insights.json")
if insights_data:
    insights_data["total_slips"] = len(all_slips)
    insights_data["slip_grade_breakdown"] = grade_counts
    _ai_slip_count = grade_counts.get("A", 0) + grade_counts.get("C", 0)
    insights_data["slip_rate"] = round(_ai_slip_count / insights_data["total_prs_reviewed"], 3) if insights_data.get("total_prs_reviewed", 0) > 0 else None
    save("insights.json", insights_data)

# ------------------------------------------------------------------
# Step 5: Post comment on the bug issue / fix PR
# ------------------------------------------------------------------
grade_emoji = {"A": "🔴", "B": "🟠", "C": "🟡", "N/A": "⚪"}
type_label = {"pr_review_slip": "PR Review Slip", "bug_rejection": "Bug Rejection"}

files_str   = ', '.join(f'`{f}`' for f in affected_files[:3])
fns_str     = ', '.join(f'`{f}`' for f in affected_functions[:5]) if affected_functions else 'N/A'
overlap_str = ', '.join(f'`{f}`' for f in overlap_functions[:5]) if overlap_functions else 'N/A (different functions touched)'
prs_str     = ', '.join(f'[#{p}](https://github.com/{REPO}/pull/{p})' for p in related_prs[:5])
prev_pr_str = f'[#{prev_fix_pr}](https://github.com/{REPO}/pull/{prev_fix_pr})' if prev_fix_pr else 'unknown'

if is_reopen:
    bypassed_table = ""
    findings_to_show = topically_related or bypassed
    if findings_to_show:
        bypassed_table = "\n**AI findings on previous fix PR that were bypassed:**\n\n"
        bypassed_table += "| PR | Severity | Finding | Status |\n"
        bypassed_table += "|-----|----------|---------|--------|\n"
        for rb in findings_to_show[:5]:
            bypassed_table += (
                f"| [#{rb.get('pr')}](https://github.com/{REPO}/pull/{rb.get('pr')}) "
                f"| {rb.get('severity','?')} "
                f"| {rb.get('message','')[:90]} "
                f"| {rb.get('status','?')} |\n"
            )

    if grade == "B" and not accepted:
        prevented_note = (
            "\n> ⚠️ **Analysis:** Acting on the bypassed AI findings above would likely have prevented this reopen."
            if prevented_by_bypassed else ""
        )
        comment_body = f"""## 🔄 Reopen Slip Detected — 🟠 Grade B (Review Slip)

This bug was **reopened** after PR {prev_pr_str} was merged as a fix. The AI review system had flagged relevant findings in that PR, but the reviewer merged without addressing them.

| Field | Value |
|-------|-------|
| Verdict | 🟠 **Review Slip** — AI warnings were bypassed by the reviewer |
| Previous Fix PR | {prev_pr_str} |
| Current Fix PR | [#{FIX_PR_NUMBER}](https://github.com/{REPO}/pull/{FIX_PR_NUMBER}) |
| Affected Files | {files_str} |
| Affected Functions | {fns_str} |
{bypassed_table}{prevented_note}

**What this means:** The reviewer saw the AI's warnings on {prev_pr_str} and merged without acting on them. Use `/accept`, `/reject`, or `/bypass` on inline AI comments so decisions are explicit and traceable.

---
*This slip has been recorded in the AI review memory system for model improvement.*
*Powered by Claude via GCP Vertex AI*"""

    elif grade == "B" and accepted:
        comment_body = f"""## 🔄 Reopen Slip Detected — 🟠 Grade B (Developer Accountability)

This bug was **reopened** after PR {prev_pr_str} was merged as a fix. The AI review system **correctly flagged** findings in that PR which the developer accepted — but the implemented fix was incomplete.

| Field | Value |
|-------|-------|
| Verdict | 🟠 **Developer Accountability** — AI flagged the issue, but the fix was incomplete |
| Previous Fix PR | {prev_pr_str} |
| Current Fix PR | [#{FIX_PR_NUMBER}](https://github.com/{REPO}/pull/{FIX_PR_NUMBER}) |
| Affected Files | {files_str} |
| Affected Functions | {fns_str} |
| Function Overlap Zone | {overlap_str} |
{bypassed_table}

---
*This slip has been recorded in the AI review memory system for model improvement.*
*Powered by Claude via GCP Vertex AI*"""

    else:
        comment_body = f"""## 🔄 Reopen Slip Detected — 🔴 Grade A (AI Coverage Gap)

This bug was **reopened** after PR {prev_pr_str} was merged as a fix. The AI review system assessed the same files and functions during that PR but produced no findings.

| Field | Value |
|-------|-------|
| Verdict | 🔴 **AI Coverage Gap** — AI reviewed the same code area and missed the root cause |
| Previous Fix PR | {prev_pr_str} |
| Current Fix PR | [#{FIX_PR_NUMBER}](https://github.com/{REPO}/pull/{FIX_PR_NUMBER}) |
| Affected Files | {files_str} |
| Affected Functions | {fns_str} |
| Function Overlap Zone | {overlap_str} |

---
*This slip has been recorded in the AI review memory system for model improvement.*
*Powered by Claude via GCP Vertex AI*"""

elif slip_type == "pr_review_slip":
    grade_desc = {
        "A": "Code was reviewed but no findings were flagged — complete miss",
        "B": "Findings existed in this area but were bypassed/unaddressed by the developer",
        "C": "All findings were accepted and fixed, but a new bug appeared — model missed something",
    }.get(grade, "")

    comment_body = f"""## 🔍 PR Review Slip Detected — Grade {grade} {grade_emoji.get(grade, '')}

This bug was filed in code that our AI review system previously assessed.

| Field | Value |
|-------|-------|
| Slip Type | {type_label.get(slip_type, slip_type)} |
| Grade | {grade_emoji.get(grade, '')} **{grade}** |
| Affected Files | {files_str} |
| Related PRs | {prs_str} |

**Grade {grade} explanation:** {grade_desc}
{related_bypassed_context}

---
*This slip has been recorded in the AI review memory system for model improvement.*
*Powered by Claude via GCP Vertex AI*"""
else:
    comment_body = f"""## 📊 Bug Rejection Recorded

This bug report was closed as not planned/invalid and has been recorded as a **bug rejection** in the AI review tracking system.

| Field | Value |
|-------|-------|
| Type | Bug Rejection |
| Affected Files | {files_str} |

Bug rejections help calibrate issue triage accuracy over time.

---
*Powered by Claude via GCP Vertex AI*"""

comment_target_number = FIX_PR_NUMBER if FIX_PR_NUMBER else ISSUE_NUMBER

if FIX_PR_NUMBER:
    reopen_note = " (reopen)" if is_reopen else ""
    xref_body = (
        f"## 🔍 Bug Slip Detection Triggered\n\n"
        f"PR [#{FIX_PR_NUMBER}](https://github.com/{REPO}/pull/{FIX_PR_NUMBER}) was opened for this issue{reopen_note}. "
        f"Slip analysis (Grade **{grade}**) has been posted on the fix PR.\n\n"
        f"---\n*Powered by Claude via GCP Vertex AI*"
    )
    gh_api("POST", f"/repos/{OWNER}/{REPO_NAME}/issues/{ISSUE_NUMBER}/comments", {"body": xref_body})

_, status = gh_api(
    "POST",
    f"/repos/{OWNER}/{REPO_NAME}/issues/{comment_target_number}/comments",
    {"body": comment_body},
)
print(f"Slip/rejection comment posted on #{comment_target_number} (status={status})")
print(f"Slip recorded: type={slip_type}, grade={grade}, issue=#{ISSUE_NUMBER}, fix_pr=#{FIX_PR_NUMBER or 'N/A'}")

if slip_type == "pr_review_slip" and related_prs and EVENT_TYPE != "bug_fix_pr_opened":
    grade_desc = {
        "A": "Code was reviewed but no findings were flagged — complete miss",
        "B": "Findings existed in this area but were bypassed/unaddressed by the developer",
        "C": "All findings were accepted and fixed, but a new bug appeared — model missed something",
    }.get(grade, "")
    pr_comment = f"""## ⚠️ Bug Slip Traced to This PR — Grade {grade} {grade_emoji.get(grade, '')}

A bug filed as [#{ISSUE_NUMBER}](https://github.com/{REPO}/issues/{ISSUE_NUMBER}) has been traced back to code reviewed in this PR.

| Field | Value |
|-------|-------|
| Issue | [#{ISSUE_NUMBER}](https://github.com/{REPO}/issues/{ISSUE_NUMBER}): {ISSUE_TITLE[:60]} |
| Grade | {grade_emoji.get(grade, '')} **{grade}** — {grade_desc} |
| Affected Files | {files_str} |

---
*Powered by Claude via GCP Vertex AI*"""
    for pr_num in related_prs[:3]:
        _, pr_comment_status = gh_api(
            "POST",
            f"/repos/{OWNER}/{REPO_NAME}/issues/{pr_num}/comments",
            {"body": pr_comment},
        )
        print(f"Retroactive slip comment posted on PR #{pr_num} (status={pr_comment_status})")
