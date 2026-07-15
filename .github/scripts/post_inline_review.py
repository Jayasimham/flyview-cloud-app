"""
post_inline_review.py — posts Claude findings as inline PR review comments.

Adapted for flyview-cloud-app (React 18/TypeScript/Vite micro-frontend).
Key differences from the Flask version:
  - Tracks src/**/*.ts(x) files instead of app/**/*.py
  - normalise_type maps React/TS anti-patterns instead of Flask/Python ones
"""
import hashlib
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
PR_NUMBER = os.environ.get("PR_NUMBER", "")
HEAD_SHA = os.environ.get("PR_HEAD_SHA", "")
BASE_REF = os.environ.get("BASE_REF", "main")
DATA_DIR = os.environ.get("DATA_DIR", "review-data")
PR_CREATED_AT = os.environ.get("PR_CREATED_AT", "")

OWNER, REPO_NAME = (REPO.split("/") + ["", ""])[:2]

SEVERITY_EMOJI = {
    "critical": "🔴",
    "high": "🟠",
    "medium": "🟡",
    "low": "🔵",
}
CONFIDENCE_BADGE = {
    "high":   "🎯 High confidence",
    "medium": "🔍 Medium confidence",
    "low":    "❓ Low confidence",
}


def gh_api(method, path, body=None):
    url = f"https://api.github.com{path}"
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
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


def _run_git_diff():
    try:
        result = subprocess.run(
            ["git", "diff", f"origin/{BASE_REF}...HEAD", "--unified=0"],
            capture_output=True, text=True
        )
        return result.stdout
    except Exception:
        return ""


def get_diff_lines(diff_text=None):
    if diff_text is None:
        diff_text = _run_git_diff()
    changed = {}
    current_file = None
    for line in diff_text.splitlines():
        if line.startswith("+++ b/"):
            current_file = line[6:]
            if current_file not in changed:
                changed[current_file] = set()
        elif line.startswith("@@ ") and current_file:
            m = re.search(r"\+(\d+)(?:,(\d+))?", line)
            if m:
                start = int(m.group(1))
                count = int(m.group(2)) if m.group(2) is not None else 1
                for ln in range(start, start + max(count, 1)):
                    changed[current_file].add(ln)
    return changed


def get_changed_functions(diff_text=None):
    if diff_text is None:
        diff_text = _run_git_diff()
    functions: dict[str, set] = {}
    current_file = None
    for line in diff_text.splitlines():
        if line.startswith("+++ b/"):
            current_file = line[6:]
            if current_file not in functions:
                functions[current_file] = set()
        elif line.startswith("@@ ") and current_file:
            m = re.search(r"@@[^@]*@@\s*(.*)", line)
            if m:
                context = m.group(1).strip()
                # Match TypeScript function/class/component declarations
                fn_m = re.search(r"(?:function|class|const|=>\s*\{)\s*(\w+)", context)
                if fn_m:
                    functions[current_file].add(fn_m.group(1))
    return {f: sorted(fns) for f, fns in functions.items()}


def finding_id(location, severity, message):
    raw = f"{location}:{severity}:{message[:80]}"
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def normalise_type(severity, message):
    """Map message keywords to React/TypeScript finding type categories."""
    msg = message.lower()
    for kw, ftype in [
        ("key prop", "missing_key_prop"),
        ("missing key", "missing_key_prop"),
        ("dangerouslysetinnerhtml", "xss_risk"),
        ("eval(", "eval_usage"),
        ("eval (", "eval_usage"),
        ("hardcoded url", "hardcoded_url"),
        ("vite_api_url", "hardcoded_url"),
        ("window.location", "spa_routing_violation"),
        ("navigate(", "spa_routing_violation"),
        ("inline object", "inline_object_prop"),
        ("re-render", "unnecessary_rerender"),
        ("usecallback", "unnecessary_rerender"),
        ("usememo", "unnecessary_rerender"),
        ("useeffect", "useeffect_cleanup"),
        ("cleanup", "useeffect_cleanup"),
        ("memory leak", "useeffect_cleanup"),
        ("hardcoded secret", "hardcoded_secret"),
        ("secret", "hardcoded_secret"),
        ("api key", "hardcoded_secret"),
        ("any type", "excessive_any"),
        (": any", "excessive_any"),
        ("console.log", "console_log_in_code"),
        ("i18n", "missing_i18n"),
        ("hardcoded string", "missing_i18n"),
        ("translation", "missing_i18n"),
        ("zustand", "zustand_mutation"),
        ("module federation", "module_federation_violation"),
        ("missing test coverage", "missing_test_coverage"),
        ("missing test", "missing_test_coverage"),
        ("no test", "missing_test_coverage"),
        ("test coverage", "missing_test_coverage"),
    ]:
        if kw in msg:
            return ftype
    return f"{severity}_finding"


def load_review_data(filename, default):
    path = os.path.join(DATA_DIR, filename)
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return default


repeated = {
    p["type"]: p
    for p in load_review_data("repeated-patterns.json", {"patterns": []}).get("patterns", [])
}
confidence_matrix = load_review_data("confidence-matrix.json", {"types": {}}).get("types", {})
history = load_review_data("feedback-history.json", {"items": []})
history_items = history.get("items", [])
already_posted_ids = {
    item["id"] for item in history_items if item.get("github_comment_id")
}

try:
    with open("scores/claude.json") as f:
        claude = json.load(f)
except Exception:
    try:
        with open("claude.json") as f:
            claude = json.load(f)
    except Exception:
        claude = {}

findings = claude.get("findings", [])

_diff_text = _run_git_diff()
diff_lines = get_diff_lines(_diff_text)
changed_functions = get_changed_functions(_diff_text)
print(f"Diff covers {sum(len(v) for v in diff_lines.values())} changed lines across {len(diff_lines)} files")

# Track all reviewed TypeScript source files for the bug slip detector
if PR_NUMBER:
    _trackable = sorted(
        f for f in diff_lines
        if f.startswith("src/") and (f.endswith(".ts") or f.endswith(".tsx"))
        and ".test." not in f
        and ".spec." not in f
    )
    if _trackable:
        reviewed_files = history.get("reviewed_files", [])
        existing_keys = {(r["file"], r["pr"]) for r in reviewed_files}
        now_iso = datetime.now(timezone.utc).isoformat()
        added = 0
        for f in _trackable:
            key = (f, int(PR_NUMBER))
            if key not in existing_keys:
                reviewed_files.append({
                    "file": f,
                    "pr": int(PR_NUMBER),
                    "reviewed_at": now_iso,
                    "finding_count": sum(
                        1 for fi in findings
                        if fi.get("location", "").startswith(f)
                    ),
                    "changed_functions": changed_functions.get(f, []),
                })
                added += 1
        history["reviewed_files"] = reviewed_files
        _rf_path = os.path.join(DATA_DIR, "feedback-history.json")
        with tempfile.NamedTemporaryFile("w", dir=os.path.dirname(_rf_path), delete=False, suffix=".tmp") as _tmp:
            json.dump(history, _tmp, indent=2)
            _tmp_path = _tmp.name
        shutil.move(_tmp_path, _rf_path)
        print(f"Tracked {len(_trackable)} reviewed file(s) for PR #{PR_NUMBER} ({added} new)")

if not findings:
    print("No findings from Claude — nothing to post.")
    raise SystemExit(0)

inline_posted = []
fallback_rows = []

for finding in findings:
    severity = finding.get("severity", "low")
    location = finding.get("location", "")
    message = finding.get("message", "")
    ftype = normalise_type(severity, message)
    fid = finding_id(location, severity, message)

    hist_entry = confidence_matrix.get(ftype, {})
    conf = hist_entry.get("confidence", "medium")
    conf_badge = CONFIDENCE_BADGE[conf]
    accept_rate = hist_entry.get("acceptance_rate")
    accept_str = f" ({accept_rate:.0%} historically accepted)" if accept_rate is not None else ""

    repeat_warn = ""
    if ftype in repeated:
        pat = repeated[ftype]
        n = len(pat.get("pr_numbers", []))
        repeat_warn = f"\n\n> ⚠️ **Recurring finding** — flagged across {n} PR(s) without resolution."

    body = (
        f"{SEVERITY_EMOJI.get(severity, '⚪')} **{severity.upper()}** — {message}\n\n"
        f"{conf_badge}{accept_str}{repeat_warn}\n\n"
        f"<!-- ai-finding-id: {fid} -->\n"
        f"<!-- ai-finding-type: {ftype} -->"
    )

    if fid in already_posted_ids:
        print(f"  skipping duplicate finding {fid} (already posted)")
        continue

    file_path, line_num = None, None
    if ":" in location:
        parts = location.rsplit(":", 1)
        if len(parts) == 2:
            try:
                file_path = parts[0].lstrip("/")
                line_num = int(parts[1])
            except ValueError:
                pass

    if (
        conf == "low"
        and accept_rate is not None
        and accept_rate < 0.35
        and severity in ("medium", "low")
    ):
        print(f"  suppressing low-signal finding ({ftype}, {accept_rate:.0%} accepted) — tracking only")
        inline_posted.append({
            "id": fid,
            "pr": int(PR_NUMBER),
            "file": file_path or location,
            "line": line_num,
            "severity": severity,
            "type": ftype,
            "message": message,
            "status": "suppressed",
            "github_comment_id": None,
            "timestamp_flagged": datetime.now(timezone.utc).isoformat(),
            "timestamp_resolved": None,
        })
        continue

    posted_inline = False
    target_line = None
    if file_path and line_num and file_path in diff_lines:
        changed = diff_lines[file_path]
        if line_num in changed:
            target_line = line_num
        elif changed:
            target_line = min(changed, key=lambda x: abs(x - line_num))

    if target_line:
        resp, status = gh_api(
            "POST",
            f"/repos/{OWNER}/{REPO_NAME}/pulls/{PR_NUMBER}/comments",
            {
                "body": body,
                "commit_id": HEAD_SHA,
                "path": file_path,
                "line": target_line,
                "side": "RIGHT",
            },
        )
        if status in (200, 201):
            comment_id = resp.get("id")
            anchor = f"{file_path}:{target_line}"
            if target_line != line_num:
                anchor += f" (finding at :{line_num})"
            print(f"  inline comment posted: {anchor} (id={comment_id})")
            inline_posted.append({
                "id": fid,
                "pr": int(PR_NUMBER),
                "file": file_path,
                "line": target_line,
                "severity": severity,
                "type": ftype,
                "message": message,
                "status": "pending",
                "github_comment_id": comment_id,
                "timestamp_flagged": datetime.now(timezone.utc).isoformat(),
                "timestamp_resolved": None,
            })
            posted_inline = True
        else:
            print(f"  inline comment failed ({status}) for {file_path}:{target_line} — adding to summary")

    if not posted_inline:
        fallback_rows.append(
            f"| {SEVERITY_EMOJI.get(severity, '⚪')} {severity} | `{location}` | {message} | {conf_badge} |"
        )
        inline_posted.append({
            "id": fid,
            "pr": int(PR_NUMBER),
            "file": file_path or location,
            "line": line_num,
            "severity": severity,
            "type": ftype,
            "message": message,
            "status": "pending",
            "github_comment_id": None,
            "timestamp_flagged": datetime.now(timezone.utc).isoformat(),
            "timestamp_resolved": None,
        })

if fallback_rows:
    body_lines = [
        "## 🤖 AI Code Review — Additional Findings\n",
        "The following findings could not be placed inline "
        "(lines not changed in this PR):\n",
        "| Severity | Location | Finding | Confidence |",
        "|----------|----------|---------|------------|",
    ] + fallback_rows + [
        "\n---",
        "*Use `/accept <comment-id>`, `/reject <comment-id>`, or `/bypass <comment-id>` "
        "on any inline comment to record your decision.*",
    ]
    gh_api(
        "POST",
        f"/repos/{OWNER}/{REPO_NAME}/issues/{PR_NUMBER}/comments",
        {"body": "\n".join(body_lines)},
    )
    print(f"  fallback summary posted with {len(fallback_rows)} findings")

tat_review_minutes = None
if PR_CREATED_AT:
    try:
        pr_created = datetime.fromisoformat(PR_CREATED_AT.replace("Z", "+00:00"))
        now = datetime.now(timezone.utc)
        tat_review_minutes = round((now - pr_created).total_seconds() / 60, 1)
    except Exception:
        pass

for item in inline_posted:
    item["tat_review_minutes"] = tat_review_minutes

existing_ids = {item["id"] for item in history_items}
new_items = [item for item in inline_posted if item["id"] not in existing_ids]
history_items.extend(new_items)
history["items"] = history_items

path = os.path.join(DATA_DIR, "feedback-history.json")
dir_ = os.path.dirname(path)
with tempfile.NamedTemporaryFile("w", dir=dir_, delete=False, suffix=".tmp") as tmp:
    json.dump(history, tmp, indent=2)
    tmp_path = tmp.name
shutil.move(tmp_path, path)

print(f"\nSummary: {len(inline_posted)} findings tracked "
      f"({len([x for x in inline_posted if x['github_comment_id']])} inline, "
      f"{len(fallback_rows)} in summary)")
