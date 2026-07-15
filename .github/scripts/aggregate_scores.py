import json, os, shutil, tempfile


def load(name):
    for path in [f"scores/{name}", name]:
        try:
            with open(path) as f:
                return json.load(f)
        except Exception:
            pass
    return {}


quality = load("quality.json")
coverage = load("cov.json")
security = load("security.json")
docs = load("docs.json")
perf = load("perf.json")
claude = load("claude.json")

weights = {"lint": 0.20, "coverage": 0.20, "security": 0.25, "docs": 0.10, "perf": 0.10, "claude": 0.15}
scores = {
    "lint": quality.get("score", 0),
    "coverage": coverage.get("score", 0),
    "security": security.get("score", 100),
    "docs": docs.get("score", 100),
    "perf": perf.get("score", 100),
    "claude": claude.get("score", 0),
}

# Optional bug fix validation score (only when PR references a bug issue)
bug_fix = load("bug-fix.json")
if not bug_fix.get("skipped", True):
    scores["bug_fix"] = bug_fix.get("bug_fix_score", 100)
    weights["bug_fix"] = 0.10
    total_weight = sum(weights.values())
    weights = {k: round(v / total_weight, 4) for k, v in weights.items()}

# Optional requirements coverage score (only when PR links an issue)
req = load("req.json")
if not req.get("skipped", True):
    scores["requirements"] = req.get("score", 100)
    weights["requirements"] = 0.10
    total_weight = sum(weights.values())
    weights = {k: round(v / total_weight, 4) for k, v in weights.items()}

final = round(sum(scores[k] * weights[k] for k in scores))
has_critical = security.get("has_critical", False)

bug_fix_has_gaps = (
    not bug_fix.get("skipped", True)
    and (not bug_fix.get("addresses_bug", True) or bool(bug_fix.get("gaps")))
)

if has_critical:
    gate = "INSTANT_BLOCK"
elif bug_fix_has_gaps:
    gate = "BLOCK"
elif final < 60:
    gate = "BLOCK"
elif final < 80:
    gate = "WARN"
else:
    gate = "PASS"

emoji_gate = {"PASS": "✅", "WARN": "⚠️", "BLOCK": "❌", "INSTANT_BLOCK": "🚨"}
bar = lambda s: "█" * (s // 10) + "░" * (10 - s // 10)

lines = [
    f"## {emoji_gate.get(gate, '')} AI Quality Gate Report\n",
    f"**Final Score: {final}/100** — {gate}\n",
    "",
    "| Check | Score | Bar | Key Findings |",
    "|-------|-------|-----|--------------|",
    f"| 🔍 Lint (ESLint)        | {scores['lint']}/100     | `{bar(scores['lint'])}`     | {len(quality.get('findings', []))} issues |",
    f"| 🧪 Coverage             | {scores['coverage']}/100 | `{bar(scores['coverage'])}` | {coverage.get('pct', 0):.1f}% line coverage |",
    f"| 🔒 Security (npm audit) | {scores['security']}/100 | `{bar(scores['security'])}` | {len(security.get('findings', []))} findings |",
    f"| 📝 Docs                 | {scores['docs']}/100     | `{bar(scores['docs'])}`     | {docs.get('routeFilesChanged', 0)} component files checked |",
    f"| ⚡ Performance          | {scores['perf']}/100     | `{bar(scores['perf'])}`     | {len(perf.get('findings', []))} issues |",
    f"| 🤖 Claude Review        | {scores['claude']}/100   | `{bar(scores['claude'])}`   | {claude.get('summary', '')} |",
]

if "requirements" in scores:
    req_gaps = req.get("gaps", [])
    req_detail = f"{len(req_gaps)} gap(s)" if req_gaps else "all requirements met"
    lines.append(
        f"| 📋 Requirements     | {scores['requirements']}/100 | `{bar(scores['requirements'])}` | {req_detail} |"
    )

severity_emoji = {"critical": "🔴", "high": "🟠", "medium": "🟡", "low": "🔵"}
claude_findings = claude.get("findings", [])
if claude_findings:
    lines += [
        "",
        "### 🔍 Top AI Findings",
        "",
        "| Severity | Location | Finding |",
        "|----------|----------|---------|",
    ]
    for f in claude_findings[:5]:
        sev = f.get("severity", "low")
        msg = f.get("message", "")[:80]
        lines.append(
            f"| {severity_emoji.get(sev, '⚪')} {sev} "
            f"| `{f.get('location', '')}` "
            f"| {msg} |"
        )

req_gaps = req.get("gaps", []) if not req.get("skipped", True) else []
if req_gaps:
    lines += [
        "",
        "### 📋 Requirements Gaps",
        "",
        "| Status | Source | Requirement | Detail |",
        "|--------|--------|-------------|--------|",
    ]
    status_emoji = {"missing": "❌", "partial": "⚠️"}
    source_emoji = {"requirements.md": "📄", "issue": "🎫", "comment": "💬"}
    for gap in req_gaps[:5]:
        st = gap.get("status", "missing")
        src = gap.get("source", "issue")
        lines.append(
            f"| {status_emoji.get(st, '❓')} {st} "
            f"| {source_emoji.get(src, '❓')} {src} "
            f"| {gap.get('requirement', '')[:60]} "
            f"| {gap.get('detail', '')[:80]} |"
        )

lines += [
    "",
    "*Powered by Claude via GCP Vertex AI*",
]

scorecard = "\n".join(lines)
with tempfile.NamedTemporaryFile("w", dir=".", delete=False, suffix=".tmp", encoding="utf-8") as tmp:
    tmp.write(scorecard)
    tmp_path = tmp.name
shutil.move(tmp_path, "scorecard.md")

os.makedirs("scores", exist_ok=True)
with tempfile.NamedTemporaryFile("w", dir="scores", delete=False, suffix=".tmp") as tmp:
    json.dump({"final_score": final, "gate_status": gate, "scores": scores}, tmp)
    tmp_path = tmp.name
shutil.move(tmp_path, "scores/quality-report.json")

print(scorecard)
with open(os.environ["GITHUB_OUTPUT"], "a") as f:
    f.write(f"final_score={final}\n")
    f.write(f"gate_status={gate}\n")
