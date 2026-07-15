import json, os, sys

diff = os.environ.get("DIFF", "")
stat = os.environ.get("STAT", "")
data_dir = os.environ.get("DATA_DIR", "")

context_section = ""
if data_dir:
    try:
        with open(os.path.join(data_dir, "repo-context.json")) as f:
            ctx = json.load(f)
        high_risk = [f.get("file", "") for f in ctx.get("high_risk_files", [])[:5] if f.get("file")]
        anti_patterns = [p["type"] for p in ctx.get("top_anti_patterns", [])[:3]]
        parts = []
        if high_risk:
            parts.append(f"High-risk files (scrutinise carefully): {', '.join(high_risk)}")
        if anti_patterns:
            parts.append(f"Recurring unaddressed patterns in this repo: {', '.join(anti_patterns)}")
        if parts:
            context_section = "\nRepo context:\n" + "\n".join(parts) + "\n"
    except Exception as e:
        print(f"[WARN] Failed to load context: {e}", file=sys.stderr)

    try:
        with open(os.path.join(data_dir, "confidence-matrix.json")) as f:
            matrix = json.load(f)
        types = matrix.get("types", {})
        overall = matrix.get("overall_acceptance_rate")
        if types:
            lines = []
            for ftype, entry in sorted(types.items(), key=lambda x: -(x[1].get("flagged", 0))):
                rate = entry.get("acceptance_rate")
                conf = entry.get("confidence", "medium")
                flagged = entry.get("flagged", 0)
                if rate is None or flagged < 2:
                    continue
                pct = f"{rate:.0%}"
                if rate >= 0.60:
                    guidance = "flag these"
                elif rate >= 0.35:
                    guidance = "flag only when clearly present"
                else:
                    guidance = "avoid unless critical/high severity"
                lines.append(
                    f"  - {ftype}: {pct} accepted ({conf} confidence, {flagged} resolved) — {guidance}"
                )
            if lines:
                overall_str = f" | Overall repo acceptance rate: {overall:.0%}" if overall is not None else ""
                context_section += (
                    "\nHistorical acceptance rates for this repo"
                    f" (calibrate your findings accordingly{overall_str}):\n"
                    + "\n".join(lines) + "\n"
                )
    except Exception as e:
        print(f"[WARN] Failed to load context: {e}", file=sys.stderr)

test_context = ""
try:
    import subprocess
    result = subprocess.run(
        ["git", "diff", "--name-only", f"origin/{os.environ.get('BASE_REF', 'main')}...HEAD"],
        capture_output=True, text=True
    )
    changed_app_files = [
        f for f in result.stdout.strip().splitlines()
        if f.startswith("src/") and (f.endswith(".ts") or f.endswith(".tsx")) and "test" not in f
    ]
    if changed_app_files:
        import glob as _glob
        test_files = (
            _glob.glob("src/**/*.test.ts", recursive=True)
            + _glob.glob("src/**/*.test.tsx", recursive=True)
            + _glob.glob("src/**/*.spec.ts", recursive=True)
            + _glob.glob("src/**/*.spec.tsx", recursive=True)
        )
        test_context = (
            "\nTest coverage context:"
            f"\n  Changed source files: {', '.join(changed_app_files)}"
            f"\n  Existing test files: {', '.join(test_files) or 'none found'}"
            "\n  Tests live alongside source files as *.test.ts(x) or *.spec.ts(x)."
        )
except Exception:
    pass

prompt = "\n".join(
    [
        "You are a senior code reviewer for a React 18/TypeScript/Vite micro-frontend application (flyview-cloud-app).",
        "The app uses Module Federation, TanStack Query, i18next, Zustand, and Axios.",
        "It runs on port 9001 and integrates with flyviewHostApp (port 9000) and flyview-ms-cloud-gcp (port 3000).",
        "Return ONLY a JSON object (no markdown, no explanation) with this exact shape:",
        '{"score": <0-100>, "summary": "<1 sentence>", "findings": [{"severity": "critical|high|medium|low", "location": "<file:line or file>", "message": "<issue>"}]}',
        "",
        "Scoring: start 100, deduct: critical -25, high -15, medium -8, low -3. Floor 0.",
        "Instant 0 if: hardcoded credentials in source, eval() with user input, dangerouslySetInnerHTML with unsanitized content.",
        "",
        "IMPORTANT: Only flag issues in lines starting with '+' in the diff (newly added code).",
        "Do NOT report issues on context lines (starting with ' ') or removed lines ('-').",
        "Every finding's location must point to a '+' line introduced by this PR.",
        "",
        "Check for React/TypeScript-specific issues:",
        "  - Missing key prop in .map() JSX renders",
        "  - Inline object/array literals in JSX props (unnecessary re-renders)",
        "  - Hardcoded base URLs (must use VITE_API_URL from env)",
        "  - useEffect without cleanup for subscriptions/timers",
        "  - Direct window.location.href assignments (use react-router navigate())",
        "  - TypeScript 'any' type used where a proper type exists",
        "  - Missing error boundaries around async data fetches",
        "  - Module Federation boundary violations (accessing host-app internals directly)",
        "  - i18n: hardcoded UI strings instead of t('key') translation calls",
        "  - Zustand store mutations outside actions",
        "",
        "Test coverage check: for every new React component, hook, or utility function added,",
        "check whether a corresponding test file exists. If a new testable unit has no test,",
        "flag it as severity 'low' with message starting 'Missing test coverage:'.",
        "Skip test coverage findings for: CI scripts, config files, type definitions.",
        context_section,
        test_context,
        "Diff stats:",
        stat,
        "",
        "Diff:",
        diff,
    ]
)

payload = {
    "anthropic_version": "vertex-2023-10-16",
    "max_tokens": 2048,
    "messages": [{"role": "user", "content": prompt}],
}
with open("vertex-payload.json", "w") as f:
    json.dump(payload, f)
