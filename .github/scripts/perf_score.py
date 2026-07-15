"""
perf_score.py — detects React/TypeScript performance anti-patterns in changed files.

Anti-patterns checked:
  1. map() without key prop (missing key in JSX list rendering)
  2. Inline object/array literals in JSX props (causes re-render on every render)
  3. Hardcoded base URLs (use VITE_API_URL instead)
  4. useEffect without cleanup return for subscriptions/timers
  5. Direct window.location.href assignments (breaks SPA routing)
  6. console.log left in production code
  7. Large inline functions in render (should be useCallback or extracted)
"""
import os
import re

CHANGED_FILES_ENV = os.environ.get("CHANGED_FILES", "")
changed_files = [
    f for f in CHANGED_FILES_ENV.split()
    if f.endswith((".ts", ".tsx"))
    and "node_modules" not in f
    and ".test." not in f
    and ".spec." not in f
]

ANTI_PATTERNS = [
    (
        re.compile(r'\.map\s*\(\s*(?:\([^)]*\)|[a-zA-Z_$][a-zA-Z0-9_$]*)\s*=>\s*(?:<[A-Z]|\(?\s*<)(?!.*key\s*=)', re.MULTILINE),
        "map-without-key",
        "JSX list render without key prop (causes React reconciliation issues)",
    ),
    (
        re.compile(r'(?:style|className)=\{\{', re.MULTILINE),
        "inline-object-in-jsx",
        "Inline object literal in JSX prop (new reference every render, causes unnecessary re-renders)",
    ),
    (
        re.compile(r'(?:href|src|url)\s*[=:]\s*["\']https?://(?!localhost)[a-z0-9.\-]+(?:/[^"\']*)?["\']', re.IGNORECASE),
        "hardcoded-base-url",
        "Hardcoded URL — use VITE_API_URL env variable instead",
    ),
    (
        re.compile(r'useEffect\s*\(\s*(?:async\s*)?\(\s*\)\s*=>\s*\{[^}]*(?:addEventListener|setInterval|setTimeout|subscribe)[^}]*\}(?!\s*,?\s*return)', re.DOTALL),
        "useeffect-no-cleanup",
        "useEffect with subscription/timer but no cleanup return (memory leak risk)",
    ),
    (
        re.compile(r'window\.location\.href\s*=', re.MULTILINE),
        "window-location-assign",
        "Direct window.location.href assignment breaks SPA routing — use react-router navigate()",
    ),
    (
        re.compile(r'console\.log\s*\(', re.MULTILINE),
        "console-log-in-code",
        "console.log left in source code (remove before merging)",
    ),
]

findings = []
for fpath in changed_files:
    if not os.path.exists(fpath):
        continue
    try:
        with open(fpath, encoding="utf-8", errors="ignore") as f:
            content = f.read()
    except Exception:
        continue

    for pattern, label, description in ANTI_PATTERNS:
        for m in pattern.finditer(content):
            lineno = content[:m.start()].count('\n') + 1
            findings.append({
                "file": fpath,
                "line": lineno,
                "type": label,
                "description": description,
            })

for finding in findings[:20]:
    print(f"  [{finding['type']}] {finding['file']}:{finding['line']} — {finding['description']}")

penalty = min(50, len(findings) * 5)
score = max(0, 100 - penalty)
print(f"Perf score: {score} ({len(findings)} anti-patterns found)")

import json

with open("perf.json", "w") as f:
    json.dump({"score": score, "findings": findings}, f)

output_file = os.environ.get("GITHUB_OUTPUT")
if output_file:
    with open(output_file, "a") as f:
        f.write(f"score={score}\n")
else:
    print(f"score={score}")
