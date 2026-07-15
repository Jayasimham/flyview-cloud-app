"""
Initialize review-data branch with empty JSON files.
Called once when the branch is first created, and on any job
that checks out review-data and needs a guaranteed-valid state.
"""
import json
import os
import shutil
import sys
import tempfile

DATA_DIR = sys.argv[1] if len(sys.argv) > 1 else "review-data"
os.makedirs(DATA_DIR, exist_ok=True)

DEFAULTS = {
    "feedback-history.json": {
        "version": "1.0",
        "items": [],
    },
    "confidence-matrix.json": {
        "version": "1.0",
        "types": {},
    },
    "repeated-patterns.json": {
        "version": "1.0",
        "patterns": [],
    },
    "repo-context.json": {
        "version": "1.0",
        "generated_at": "",
        "routes": [],
        "models": [],
        "high_risk_files": [],
        "top_anti_patterns": [],
        "tech_stack": {},
    },
    "insights.json": {
        "version": "1.0",
        "last_updated": "",
        "total_prs_reviewed": 0,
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
        "repo_confidence_pct": None,
        "avg_tat_review_minutes": None,
        "avg_tat_resolution_minutes": None,
        "total_slips": 0,
        "slip_rate": None,
        "slip_grade_breakdown": {"A": 0, "B": 0, "C": 0},
    },
    "slip-tracker.json": {
        "version": "1.0",
        "slips": [],
        "total_slips": 0,
        "slip_rate": None,
        "slip_grade_breakdown": {"A": 0, "B": 0, "C": 0},
    },
}

for filename, default in DEFAULTS.items():
    path = os.path.join(DATA_DIR, filename)
    if not os.path.exists(path):
        dir_ = os.path.dirname(path)
        with tempfile.NamedTemporaryFile("w", dir=dir_, delete=False, suffix=".tmp") as tmp:
            json.dump(default, tmp, indent=2)
            tmp_path = tmp.name
        shutil.move(tmp_path, path)
        print(f"  created  {path}")
    else:
        with open(path) as f:
            data = json.load(f)
        changed = False
        for key, val in default.items():
            if key not in data:
                data[key] = val
                changed = True
        if changed:
            dir_ = os.path.dirname(path)
            with tempfile.NamedTemporaryFile("w", dir=dir_, delete=False, suffix=".tmp") as tmp:
                json.dump(data, tmp, indent=2)
                tmp_path = tmp.name
            shutil.move(tmp_path, path)
            print(f"  migrated {path}")
        else:
            print(f"  ok       {path}")

print("review-data initialised.")
