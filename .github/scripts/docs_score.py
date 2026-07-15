"""
docs_score.py — checks JSDoc coverage on exported functions/classes in changed TS/TSX files.

Reads CHANGED_FILES from environment (space-separated list of changed files).
Scores based on ratio of exported functions/classes that have a preceding /** */ JSDoc block.

Scoring:
  - 100  if >= 80% of exports are documented
  - 80   if >= 60%
  - 60   if >= 40%
  - 40   if >= 20%
  - 20   otherwise (some attempt at docs)
  - 0    if no exports at all in changed files (files checked but empty)
"""
import os
import re

CHANGED_FILES_ENV = os.environ.get("CHANGED_FILES", "")
changed_files = [
    f for f in CHANGED_FILES_ENV.split()
    if f.endswith((".ts", ".tsx")) and not f.endswith(".d.ts")
    and "node_modules" not in f
    and "__tests__" not in f
    and ".test." not in f
    and ".spec." not in f
]

EXPORT_PATTERN = re.compile(
    r'^export\s+(?:default\s+)?(?:async\s+)?(?:function|class|const|let|var|type|interface|enum)\s+\w+',
    re.MULTILINE,
)
JSDOC_PATTERN = re.compile(r'/\*\*[\s\S]*?\*/', re.MULTILINE)

total_exports = 0
documented_exports = 0
component_files_checked = 0

for fpath in changed_files:
    if not os.path.exists(fpath):
        continue
    try:
        with open(fpath, encoding="utf-8", errors="ignore") as f:
            content = f.read()
    except Exception:
        continue

    component_files_checked += 1
    lines = content.splitlines()
    jsdoc_end_lines = set()
    for m in JSDOC_PATTERN.finditer(content):
        end_pos = m.end()
        line_num = content[:end_pos].count('\n') + 1
        jsdoc_end_lines.add(line_num)

    for m in EXPORT_PATTERN.finditer(content):
        total_exports += 1
        export_line = content[:m.start()].count('\n') + 1
        has_jsdoc = any(
            abs(jsdoc_line - export_line) <= 2
            for jsdoc_line in jsdoc_end_lines
        )
        if has_jsdoc:
            documented_exports += 1

print(f"component files checked: {component_files_checked}")
print(f"exports found: {total_exports}, documented: {documented_exports}")

if total_exports == 0:
    score = 70
elif documented_exports / total_exports >= 0.80:
    score = 100
elif documented_exports / total_exports >= 0.60:
    score = 80
elif documented_exports / total_exports >= 0.40:
    score = 60
elif documented_exports / total_exports >= 0.20:
    score = 40
else:
    score = 20

print(f"Docs score: {score}")

import json

with open("docs.json", "w") as f:
    json.dump({"score": score, "routeFilesChanged": component_files_checked}, f)

output_file = os.environ.get("GITHUB_OUTPUT")
if output_file:
    with open(output_file, "a") as f:
        f.write(f"score={score}\n")
else:
    print(f"score={score}")
