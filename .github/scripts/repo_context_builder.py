"""
repo_context_builder.py — scans src/ and builds repo-context.json for flyview-cloud-app.

Produces a structured snapshot fed to Claude during code review so it has
project-specific context (high-risk files, recurring patterns, tech stack).

Environment variables
---------------------
DATA_DIR  : path to checked-out review-data directory  (default: review-data)
REPO_ROOT : path to repository root                    (default: current directory)
"""
import json
import os
import re
import shutil
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

DATA_DIR = os.environ.get("DATA_DIR", "review-data")
REPO_ROOT = Path(os.environ.get("REPO_ROOT", "."))
SRC_DIR = REPO_ROOT / "src"


def scan_pages():
    """Scan src/pages/ and src/apps/ for React components (exported default or named)."""
    pages = []
    for search_dir in [SRC_DIR / "pages", SRC_DIR / "apps"]:
        if not search_dir.exists():
            continue
        for tsx_file in sorted(search_dir.rglob("*.tsx")) + sorted(search_dir.rglob("*.ts")):
            if "node_modules" in str(tsx_file):
                continue
            try:
                source = tsx_file.read_text(encoding="utf-8", errors="replace")
            except Exception:
                continue
            exports = re.findall(r'^export\s+(?:default\s+)?(?:function|const|class)\s+(\w+)', source, re.MULTILINE)
            uses_tanstack = "useQuery" in source or "useMutation" in source
            uses_i18n = "useTranslation" in source or "t(" in source
            uses_zustand = "useStore" in source or "create(" in source
            rel_path = str(tsx_file.relative_to(REPO_ROOT)).replace("\\", "/")
            pages.append({
                "file": rel_path,
                "exports": exports[:5],
                "uses_tanstack_query": uses_tanstack,
                "uses_i18n": uses_i18n,
                "uses_zustand": uses_zustand,
                "line_count": source.count("\n"),
            })
    return pages


def scan_routes():
    """Scan src/router/ for route definitions."""
    routes = []
    router_dir = SRC_DIR / "router"
    if not router_dir.exists():
        return routes
    for ts_file in sorted(router_dir.rglob("*.tsx")) + sorted(router_dir.rglob("*.ts")):
        try:
            source = ts_file.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        paths = re.findall(r'path:\s*["\']([^"\']+)["\']', source)
        rel_path = str(ts_file.relative_to(REPO_ROOT)).replace("\\", "/")
        if paths:
            routes.append({"file": rel_path, "paths": paths})
    return routes


def scan_high_risk_files():
    """Identify TypeScript files with high-risk patterns."""
    high_risk = []
    if not SRC_DIR.exists():
        return high_risk
    for ts_file in SRC_DIR.rglob("*.ts*"):
        if "node_modules" in str(ts_file) or ".test." in ts_file.name or ".spec." in ts_file.name:
            continue
        try:
            source = ts_file.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        risk_score = 0
        reasons = []
        if "dangerouslySetInnerHTML" in source:
            risk_score += 3
            reasons.append("dangerouslySetInnerHTML")
        if re.search(r'\beval\s*\(', source):
            risk_score += 3
            reasons.append("eval() usage")
        if re.search(r'window\.location\.href\s*=', source):
            risk_score += 1
            reasons.append("window.location mutation")
        if re.search(r'https?://(?!localhost)[a-z0-9.\-]+', source):
            risk_score += 1
            reasons.append("hardcoded external URL")
        if "localStorage.setItem" in source or "sessionStorage.setItem" in source:
            risk_score += 1
            reasons.append("browser storage writes")
        if "process.env" in source and "VITE_" not in source:
            risk_score += 1
            reasons.append("process.env (use import.meta.env)")
        if re.search(r': any\b', source) and source.count(": any") > 3:
            risk_score += 1
            reasons.append("excessive any types")
        if risk_score >= 3:
            rel_path = str(ts_file.relative_to(REPO_ROOT)).replace("\\", "/")
            high_risk.append({
                "file": rel_path,
                "risk_score": risk_score,
                "reasons": reasons,
            })
    return sorted(high_risk, key=lambda x: -x["risk_score"])[:10]


def detect_tech_stack():
    """Read package.json for tech stack info."""
    stack = {}
    pkg_path = REPO_ROOT / "package.json"
    if not pkg_path.exists():
        return stack
    try:
        with open(pkg_path) as f:
            pkg = json.load(f)
        all_deps = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}
        for dep in [
            "react", "react-dom", "react-router-dom", "@tanstack/react-query",
            "i18next", "react-i18next", "zustand", "axios", "vite",
            "typescript", "@module-federation/vite", "tailwindcss",
        ]:
            if dep in all_deps:
                stack[dep] = all_deps[dep]
    except Exception:
        pass
    return stack


def load_anti_patterns():
    """Load recurring unaddressed finding types from feedback history."""
    history_path = os.path.join(DATA_DIR, "feedback-history.json")
    try:
        with open(history_path) as f:
            history = json.load(f)
    except Exception:
        return []
    items = history.get("items", [])
    type_counts = Counter(
        item["type"] for item in items
        if item.get("status") in ("unaddressed", "pending")
    )
    return [{"type": t, "count": c} for t, c in type_counts.most_common(5)]


context = {
    "version": "1.0",
    "generated_at": datetime.now(timezone.utc).isoformat(),
    "pages": scan_pages(),
    "routes": scan_routes(),
    "high_risk_files": scan_high_risk_files(),
    "top_anti_patterns": load_anti_patterns(),
    "tech_stack": detect_tech_stack(),
}

path = os.path.join(DATA_DIR, "repo-context.json")
dir_ = os.path.dirname(path)
with tempfile.NamedTemporaryFile("w", dir=dir_, delete=False, suffix=".tmp") as tmp:
    json.dump(context, tmp, indent=2)
    tmp_path = tmp.name
shutil.move(tmp_path, path)

print(f"repo-context.json written:")
print(f"  {len(context['pages'])} page/app components")
print(f"  {len(context['routes'])} route files")
print(f"  {len(context['high_risk_files'])} high-risk files")
print(f"  {len(context['top_anti_patterns'])} top anti-patterns")
print(f"  {len(context['tech_stack'])} tech stack entries")
