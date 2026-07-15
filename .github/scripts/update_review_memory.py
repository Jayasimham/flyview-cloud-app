"""
update_review_memory.py — called after a PR closes (merged or closed).

Responsibilities
----------------
1. Load the quality-report.json artifact from this PR run.
2. Mark all "pending" feedback-history items for this PR as "unaddressed".
3. Recompute the confidence-matrix from all resolved items.
4. Detect/update repeated-patterns.json (same finding type flagged as
   "unaddressed" across >=2 different PRs).
5. Append a row to insights.json for the closed PR.

Environment variables expected
-------------------------------
PR_NUMBER   : pull request number
PR_TITLE    : pull request title
GATE_STATUS : PASS|WARN|BLOCK|INSTANT_BLOCK
FINAL_SCORE : integer 0-100
DATA_DIR    : path to checked-out review-data directory  (default: review-data)
"""
import json
import os
import shutil
import tempfile
from datetime import datetime, timezone

PR_NUMBER = int(os.environ.get("PR_NUMBER", "0"))
PR_TITLE = os.environ.get("PR_TITLE", "")
DATA_DIR = os.environ.get("DATA_DIR", "review-data")


def load(name):
    path = os.path.join(DATA_DIR, name)
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return {}


def save(name, data):
    path = os.path.join(DATA_DIR, name)
    dir_ = os.path.dirname(path)
    with tempfile.NamedTemporaryFile("w", dir=dir_, delete=False, suffix=".tmp") as tmp:
        json.dump(data, tmp, indent=2)
        tmp_path = tmp.name
    shutil.move(tmp_path, path)


def now_iso():
    return datetime.now(timezone.utc).isoformat()


gate_status = os.environ.get("GATE_STATUS", "UNKNOWN")
final_score = int(os.environ.get("FINAL_SCORE", "0"))

try:
    with open("scores/quality-report.json") as f:
        report = json.load(f)
    gate_status = report.get("gate_status", gate_status)
    final_score = int(report.get("final_score", final_score))
except Exception:
    pass

history = load("feedback-history.json")
items = history.get("items", [])

unaddressed_types = set()
for item in items:
    if item.get("pr") == PR_NUMBER and item.get("status") == "pending":
        item["status"] = "unaddressed"
        item["timestamp_resolved"] = now_iso()
        unaddressed_types.add(item.get("type", "unknown"))

history["items"] = items
save("feedback-history.json", history)
print(f"Marked {len(unaddressed_types)} finding types as unaddressed for PR #{PR_NUMBER}")

matrix = load("confidence-matrix.json")
types_data = {}

for item in items:
    ftype = item.get("type", "unknown")
    if ftype not in types_data:
        types_data[ftype] = {
            "flagged": 0,
            "accepted": 0,
            "rejected": 0,
            "bypassed": 0,
            "pending": 0,
            "unaddressed": 0,
            "last_seen_pr": 0,
        }
    entry = types_data[ftype]
    entry["flagged"] += 1
    status = item.get("status", "pending")
    if status in entry:
        entry[status] += 1
    pr_num = item.get("pr", 0)
    if pr_num > entry["last_seen_pr"]:
        entry["last_seen_pr"] = pr_num

for ftype, entry in types_data.items():
    resolved = entry["accepted"] + entry["rejected"] + entry["bypassed"]
    rate = round(entry["accepted"] / resolved, 3) if resolved > 0 else None
    if resolved < 3:
        confidence = "low"
    elif rate is not None and rate >= 0.70:
        confidence = "high"
    elif rate is not None and rate >= 0.40:
        confidence = "medium"
    else:
        confidence = "low"
    entry["acceptance_rate"] = rate
    entry["confidence"] = confidence

matrix["types"] = types_data

total_accepted_all = sum(e["accepted"] for e in types_data.values())
total_resolved_all = sum(e["accepted"] + e["rejected"] + e["bypassed"] for e in types_data.values())
matrix["overall_acceptance_rate"] = (
    round(total_accepted_all / total_resolved_all, 3) if total_resolved_all > 0 else None
)

save("confidence-matrix.json", matrix)
print(f"Confidence matrix updated: {len(types_data)} finding types tracked")

conf_weights = {"high": 1.0, "medium": 0.6, "low": 0.3}
weighted_sum = sum(
    entry["flagged"] * conf_weights.get(entry["confidence"], 0.3)
    for entry in types_data.values()
)
total_flagged_all = sum(entry["flagged"] for entry in types_data.values())

patterns_data = load("repeated-patterns.json")
existing = {p["type"]: p for p in patterns_data.get("patterns", [])}

from collections import defaultdict
type_to_prs = defaultdict(set)
for item in items:
    if item.get("status") in ("unaddressed", "pending"):
        type_to_prs[item.get("type", "unknown")].add(item.get("pr", 0))

new_patterns = []
for ftype, pr_set in type_to_prs.items():
    pr_list = sorted(pr_set)
    if len(pr_list) >= 2:
        pat = existing.get(ftype, {
            "type": ftype,
            "pr_numbers": [],
            "first_seen": now_iso(),
        })
        merged = sorted(set(pat.get("pr_numbers", [])) | set(pr_list))
        pat["pr_numbers"] = merged
        pat["occurrence_count"] = len(merged)
        pat["last_seen"] = now_iso()
        pat["status"] = "unaddressed"
        new_patterns.append(pat)
    elif ftype in existing:
        pat = existing[ftype]
        new_patterns.append(pat)

patterns_data["patterns"] = new_patterns
save("repeated-patterns.json", patterns_data)
print(f"Repeated patterns: {len(new_patterns)} tracked")

insights = load("insights.json")
if not insights:
    insights = {
        "version": "1.0",
        "total_prs_reviewed": 0,
        "all_reviewed_pr_numbers": [],
        "total_findings": 0,
        "total_accepted": 0,
        "total_rejected": 0,
        "total_bypassed": 0,
        "total_pending": 0,
        "total_unaddressed": 0,
        "overall_helpfulness_rate": 0.0,
        "pr_scores": [],
        "finding_type_stats": {},
        "per_file_counts": {},
    }

pr_items = [i for i in items if i.get("pr") == PR_NUMBER]
pr_accepted = sum(1 for i in pr_items if i.get("status") == "accepted")
pr_rejected = sum(1 for i in pr_items if i.get("status") == "rejected")
pr_bypassed = sum(1 for i in pr_items if i.get("status") == "bypassed")
pr_unaddressed = sum(1 for i in pr_items if i.get("status") == "unaddressed")

insights["total_findings"] = len(items)
insights["total_accepted"] = sum(1 for i in items if i.get("status") == "accepted")
insights["total_rejected"] = sum(1 for i in items if i.get("status") == "rejected")
insights["total_bypassed"] = sum(1 for i in items if i.get("status") == "bypassed")
insights["total_unaddressed"] = sum(1 for i in items if i.get("status") == "unaddressed")
insights["total_pending"] = sum(1 for i in items if i.get("status") == "pending")
insights["total_suppressed"] = sum(1 for i in items if i.get("status") == "suppressed")

all_reviewed = set(insights.get("all_reviewed_pr_numbers", []))
for r in insights.get("pr_scores", []):
    if r.get("pr"):
        all_reviewed.add(r["pr"])
for i in items:
    if i.get("pr"):
        all_reviewed.add(i["pr"])
all_reviewed.add(PR_NUMBER)
insights["all_reviewed_pr_numbers"] = sorted(all_reviewed)
insights["total_prs_reviewed"] = len(all_reviewed)

total_resolved = insights["total_accepted"] + insights["total_rejected"] + insights["total_bypassed"]
if total_resolved > 0:
    insights["overall_helpfulness_rate"] = round(
        insights["total_accepted"] / total_resolved, 3
    )
else:
    insights["overall_helpfulness_rate"] = None

pr_scores = insights.get("pr_scores", [])
existing_idx = next((i for i, r in enumerate(pr_scores) if r.get("pr") == PR_NUMBER), None)

_use_score = final_score
_use_gate = gate_status
if gate_status == "UNKNOWN" and final_score == 0 and existing_idx is not None:
    _use_score = pr_scores[existing_idx].get("score", 0)
    _use_gate = pr_scores[existing_idx].get("gate", "UNKNOWN")

new_row = {
    "pr": PR_NUMBER,
    "title": PR_TITLE[:60],
    "score": _use_score,
    "gate": _use_gate,
    "findings": len(pr_items),
    "accepted": pr_accepted,
    "rejected": pr_rejected,
    "bypassed": pr_bypassed,
    "unaddressed": pr_unaddressed,
    "date": now_iso(),
}
if existing_idx is not None:
    pr_scores[existing_idx] = new_row
else:
    pr_scores.append(new_row)
insights["pr_scores"] = pr_scores[-50:]

per_file = insights.get("per_file_counts", {})
for item in pr_items:
    fname = item.get("file", "unknown")
    per_file[fname] = per_file.get(fname, 0) + 1
insights["per_file_counts"] = per_file

ft_stats = insights.get("finding_type_stats", {})
for ftype, entry in types_data.items():
    ft_stats[ftype] = {
        "flagged": entry["flagged"],
        "accepted": entry["accepted"],
        "rejected": entry["rejected"],
        "bypassed": entry["bypassed"],
        "unaddressed": entry["unaddressed"],
        "acceptance_rate": entry["acceptance_rate"],
        "confidence": entry["confidence"],
    }
insights["finding_type_stats"] = ft_stats
insights["last_updated"] = now_iso()

repo_confidence_pct = round(weighted_sum / total_flagged_all, 3) if total_flagged_all > 0 else None
insights["repo_confidence_pct"] = repo_confidence_pct

_pr_tat_review: dict = {}
for i in items:
    if i.get("tat_review_minutes") is not None:
        pr = i.get("pr")
        if pr not in _pr_tat_review or i["tat_review_minutes"] < _pr_tat_review[pr]:
            _pr_tat_review[pr] = i["tat_review_minutes"]
tat_review_vals = list(_pr_tat_review.values())
tat_resolution_vals = [i["tat_resolution_minutes"] for i in items if i.get("tat_resolution_minutes") is not None]
insights["avg_tat_review_minutes"] = round(sum(tat_review_vals) / len(tat_review_vals), 1) if tat_review_vals else None
insights["avg_tat_resolution_minutes"] = round(sum(tat_resolution_vals) / len(tat_resolution_vals), 1) if tat_resolution_vals else None

slip_tracker = load("slip-tracker.json")
total_slips = slip_tracker.get("total_slips", 0) if slip_tracker else 0
insights["total_slips"] = total_slips
insights["slip_grade_breakdown"] = slip_tracker.get("slip_grade_breakdown", {"A": 0, "B": 0, "C": 0})
_grade = insights["slip_grade_breakdown"]
_ai_slips = _grade.get("A", 0) + _grade.get("C", 0)
insights["slip_rate"] = round(_ai_slips / insights["total_prs_reviewed"], 3) if insights["total_prs_reviewed"] > 0 else None

if len(per_file) > 200:
    per_file = dict(sorted(per_file.items(), key=lambda x: -x[1])[:200])
    insights["per_file_counts"] = per_file

save("insights.json", insights)
_hr = insights.get('overall_helpfulness_rate')
_hr_str = f"{_hr:.1%}" if _hr is not None else "N/A"
print(f"Insights updated: {insights['total_prs_reviewed']} PRs, "
      f"{insights['total_findings']} total findings, "
      f"{_hr_str} helpfulness")
