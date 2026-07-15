"""
security_score.py — npm audit + secret pattern scan for TypeScript/React.

1. Parses npm-audit.json (produced by: npm audit --json > npm-audit.json)
2. Scans changed .ts/.tsx files for hardcoded secret patterns
3. Combines into a 0-100 score

Scoring:
  - Start at 100
  - Each critical vuln: -25 pts
  - Each high vuln:     -10 pts
  - Each moderate:       -5 pts
  - Each secret pattern: -15 pts
"""
import json
import os
import re
import subprocess

CHANGED_FILES_ENV = os.environ.get("CHANGED_FILES", "")
changed_files = [f for f in CHANGED_FILES_ENV.split() if f.endswith((".ts", ".tsx"))]

SECRET_PATTERNS = [
    (re.compile(r'(?i)(api[_-]?key|apikey)\s*[=:]\s*["\'][A-Za-z0-9_\-]{16,}["\']'), "hardcoded-api-key"),
    (re.compile(r'(?i)(secret|password|passwd|pwd)\s*[=:]\s*["\'][^"\']{8,}["\']'), "hardcoded-secret"),
    (r'(?i)(token)\s*[=:]\s*["\'][A-Za-z0-9_\-\.]{16,}["\']', "hardcoded-token"),
    (re.compile(r'(?i)bearer\s+[A-Za-z0-9_\-\.]{20,}'), "hardcoded-bearer-token"),
    (re.compile(r'(?i)authorization\s*[=:]\s*["\'][^"\']{8,}["\']'), "hardcoded-auth-header"),
    (re.compile(r'http[s]?://[a-z0-9_\-]+:[^@\s]{4,}@'), "credentials-in-url"),
]

secret_findings = []
for fpath in changed_files:
    if not os.path.exists(fpath):
        continue
    try:
        with open(fpath, encoding="utf-8", errors="ignore") as f:
            for lineno, line in enumerate(f, 1):
                if "test" in fpath.lower() or "mock" in fpath.lower() or "fixture" in fpath.lower():
                    continue
                for pat, label in SECRET_PATTERNS:
                    compiled = pat if hasattr(pat, "search") else re.compile(pat)
                    if compiled.search(line):
                        secret_findings.append(f"{fpath}:{lineno} — {label}")
    except Exception:
        continue

audit_path = "npm-audit.json"
critical_count = 0
high_count = 0
moderate_count = 0

if os.path.exists(audit_path):
    try:
        with open(audit_path) as f:
            audit = json.load(f)
        vulns = audit.get("vulnerabilities", {})
        for name, vuln in vulns.items():
            sev = vuln.get("severity", "")
            if sev == "critical":
                critical_count += 1
            elif sev == "high":
                high_count += 1
            elif sev == "moderate":
                moderate_count += 1
        print(f"npm audit: critical={critical_count}, high={high_count}, moderate={moderate_count}")
    except Exception as e:
        print(f"Failed to parse npm-audit.json: {e}")
else:
    print("npm-audit.json not found — running npm audit now…")
    try:
        result = subprocess.run(
            ["npm", "audit", "--json"],
            capture_output=True, text=True
        )
        audit = json.loads(result.stdout or "{}")
        vulns = audit.get("vulnerabilities", {})
        for name, vuln in vulns.items():
            sev = vuln.get("severity", "")
            if sev == "critical":
                critical_count += 1
            elif sev == "high":
                high_count += 1
            elif sev == "moderate":
                moderate_count += 1
        print(f"npm audit: critical={critical_count}, high={high_count}, moderate={moderate_count}")
    except Exception as e:
        print(f"npm audit failed: {e} — continuing with 0 vulns")

penalty = (critical_count * 25) + (high_count * 10) + (moderate_count * 5) + (len(secret_findings) * 15)
score = max(0, 100 - penalty)

if secret_findings:
    print("Secret pattern findings:")
    for finding in secret_findings[:10]:
        print(f"  {finding}")

print(f"Security score: {score}")

with open("security.json", "w") as f:
    json.dump({
        "score": score,
        "has_critical": critical_count > 0,
        "findings": secret_findings[:20],
    }, f)

output_file = os.environ.get("GITHUB_OUTPUT")
if output_file:
    with open(output_file, "a") as f:
        f.write(f"score={score}\n")
        f.write(f"has_critical={'true' if critical_count > 0 else 'false'}\n")
else:
    print(f"score={score}")
