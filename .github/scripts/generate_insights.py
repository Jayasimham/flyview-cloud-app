"""
generate_insights.py — generates INSIGHTS.md dashboard from review-data branch.

Reads insights.json, repeated-patterns.json, slip-tracker.json and produces
a Markdown report committed to the review-data branch.

Environment variables
---------------------
DATA_DIR : path to checked-out review-data directory (default: review-data)
"""
import json
import os
from datetime import datetime, timezone

DATA_DIR = os.environ.get("DATA_DIR", "review-data")


def load(name):
    path = os.path.join(DATA_DIR, name)
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return {}


def fmt_rate(r):
    if r is None:
        return "N/A"
    return f"{r:.1%}"


def fmt_score(s):
    if s is None:
        return "—"
    return str(int(s))


def gate_emoji(gate):
    return {"PASS": "✅", "WARN": "⚠️", "BLOCK": "🔴", "INSTANT_BLOCK": "🚫"}.get(gate, "❓")


insights = load("insights.json")
patterns = load("repeated-patterns.json")
slip_data = load("slip-tracker.json")

now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

lines = [
    "# 📊 AI Review Insights Dashboard",
    "",
    f"> Last updated: {now}",
    "",
    "## Overview",
    "",
    f"| Metric | Value |",
    f"|--------|-------|",
    f"| PRs reviewed | {insights.get('total_prs_reviewed', 0)} |",
    f"| Total findings | {insights.get('total_findings', 0)} |",
    f"| Accepted | {insights.get('total_accepted', 0)} |",
    f"| Rejected | {insights.get('total_rejected', 0)} |",
    f"| Bypassed | {insights.get('total_bypassed', 0)} |",
    f"| Unaddressed | {insights.get('total_unaddressed', 0)} |",
    f"| Pending | {insights.get('total_pending', 0)} |",
    f"| Helpfulness rate | {fmt_rate(insights.get('overall_helpfulness_rate'))} |",
    f"| Repo confidence | {fmt_rate(insights.get('repo_confidence_pct'))} |",
    f"| Avg review TAT | {insights.get('avg_tat_review_minutes', 'N/A')} min |",
    f"| Avg resolution TAT | {insights.get('avg_tat_resolution_minutes', 'N/A')} min |",
    "",
]

pr_scores = insights.get("pr_scores", [])
if pr_scores:
    lines += [
        "## PR Score History (last 20)",
        "",
        "| PR | Title | Score | Gate | Findings | Accepted | Unaddressed |",
        "|----|-------|-------|------|----------|----------|-------------|",
    ]
    for row in list(reversed(pr_scores))[:20]:
        gate = row.get("gate", "?")
        lines.append(
            f"| #{row.get('pr', '?')} | {row.get('title', '')[:40]} | "
            f"{fmt_score(row.get('score'))} | {gate_emoji(gate)} {gate} | "
            f"{row.get('findings', 0)} | {row.get('accepted', 0)} | "
            f"{row.get('unaddressed', 0)} |"
        )
    lines.append("")

ft_stats = insights.get("finding_type_stats", {})
if ft_stats:
    lines += [
        "## Finding Type Breakdown",
        "",
        "| Type | Flagged | Accepted | Rejected | Bypassed | Unaddressed | Rate | Confidence |",
        "|------|---------|----------|----------|----------|-------------|------|------------|",
    ]
    for ftype, entry in sorted(ft_stats.items(), key=lambda x: -x[1].get("flagged", 0)):
        lines.append(
            f"| {ftype} | {entry.get('flagged', 0)} | {entry.get('accepted', 0)} | "
            f"{entry.get('rejected', 0)} | {entry.get('bypassed', 0)} | "
            f"{entry.get('unaddressed', 0)} | {fmt_rate(entry.get('acceptance_rate'))} | "
            f"{entry.get('confidence', '?')} |"
        )
    lines.append("")

pat_list = patterns.get("patterns", []) if patterns else []
active_patterns = [p for p in pat_list if p.get("status") == "unaddressed"]
if active_patterns:
    lines += [
        "## Repeated Unaddressed Patterns",
        "",
        "> These finding types appear unaddressed across multiple PRs.",
        "",
        "| Type | Occurrences | PRs | First seen |",
        "|------|-------------|-----|------------|",
    ]
    for pat in sorted(active_patterns, key=lambda x: -x.get("occurrence_count", 0)):
        pr_nums = ", ".join(f"#{p}" for p in pat.get("pr_numbers", [])[:5])
        if len(pat.get("pr_numbers", [])) > 5:
            pr_nums += f" +{len(pat['pr_numbers'])-5} more"
        lines.append(
            f"| {pat.get('type', '?')} | {pat.get('occurrence_count', 0)} | "
            f"{pr_nums} | {pat.get('first_seen', '?')[:10]} |"
        )
    lines.append("")

slips = slip_data.get("slips", []) if slip_data else []
total_slips = slip_data.get("total_slips", 0) if slip_data else 0
grade_breakdown = slip_data.get("slip_grade_breakdown", {}) if slip_data else {}
if total_slips > 0:
    lines += [
        "## Bug Slip Tracker",
        "",
        f"**Total slips detected: {total_slips}**",
        "",
        f"| Grade | Count |",
        f"|-------|-------|",
    ]
    for grade in ["A", "B", "C"]:
        count = grade_breakdown.get(grade, 0)
        grade_desc = {"A": "AI missed + landed in prod", "B": "AI caught but not fixed", "C": "AI missed, caught later"}.get(grade, "")
        lines.append(f"| {grade} — {grade_desc} | {count} |")
    lines.append("")

    if slips:
        lines += [
            "### Recent Slips",
            "",
            "| Issue | PR | Grade | Type | File |",
            "|-------|----|-------|------|------|",
        ]
        for slip in list(reversed(slips))[:10]:
            lines.append(
                f"| #{slip.get('issue_number', '?')} {slip.get('issue_title', '')[:30]} | "
                f"#{slip.get('pr_number', '?')} | {slip.get('grade', '?')} | "
                f"{slip.get('bug_type', '?')} | {slip.get('file', '?')} |"
            )
        lines.append("")

per_file = insights.get("per_file_counts", {})
if per_file:
    top_files = sorted(per_file.items(), key=lambda x: -x[1])[:10]
    lines += [
        "## Top 10 Most-Flagged Files",
        "",
        "| File | Findings |",
        "|------|----------|",
    ]
    for fname, count in top_files:
        lines.append(f"| `{fname}` | {count} |")
    lines.append("")

lines += [
    "---",
    "",
    "*Generated automatically by the AI review pipeline.*",
]

output_path = os.path.join(DATA_DIR, "INSIGHTS.md")
with open(output_path, "w") as f:
    f.write("\n".join(lines))
print(f"INSIGHTS.md written to {output_path}")
