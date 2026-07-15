"""
lint_score.py — converts ESLint JSON output to a 0-100 score.

Reads eslint-results.json (produced by: eslint --format json --output-file eslint-results.json)
and maps it to a score:
  - 0 errors  + 0 warnings = 100
  - Each error  costs 5 points (max 80 penalty)
  - Each warning costs 1 point (max 20 penalty)

Writes score to GITHUB_OUTPUT as "score=<N>"
"""
import json
import os
import sys

results_path = "eslint-results.json"
if not os.path.exists(results_path):
    print("eslint-results.json not found — returning neutral score 50")
    score = 50
else:
    try:
        with open(results_path) as f:
            data = json.load(f)
    except Exception as e:
        print(f"Failed to parse eslint-results.json: {e} — returning neutral score 50")
        score = 50
    else:
        total_errors = 0
        total_warnings = 0
        for file_result in data:
            for msg in file_result.get("messages", []):
                severity = msg.get("severity", 0)
                if severity == 2:
                    total_errors += 1
                elif severity == 1:
                    total_warnings += 1

        error_penalty = min(80, total_errors * 5)
        warning_penalty = min(20, total_warnings * 1)
        score = max(0, 100 - error_penalty - warning_penalty)
        print(f"ESLint: {total_errors} errors, {total_warnings} warnings → score={score}")

with open("quality.json", "w") as f:
    json.dump({"score": score, "findings": []}, f)

output_file = os.environ.get("GITHUB_OUTPUT")
if output_file:
    with open(output_file, "a") as f:
        f.write(f"score={score}\n")
else:
    print(f"score={score}")
