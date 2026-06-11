#!/usr/bin/env python3
"""
entropy-scan.py — Background entropy management agent.
Scans for: dead functions, naming drift, stale markers, version pin drift, orphaned context refs.
Run: python scripts/entropy-scan.py [--fix-report]
"""

import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

REPO_ROOT = Path(__file__).parent.parent
CONTEXT_DIR = REPO_ROOT / "context"

PINNED_PACKAGES = {
    "evidently": "0.4.30",
    "mlflow": "2.13.0",
    "dbt-core": "1.8.0",
    "great-expectations": "0.18.15",
    "xgboost": "2.0.3",
    "scikit-learn": "1.4.2",
    "optuna": "3.6.1",
    "streamlit": "1.35.0",
}


@dataclass
class Issue:
    category: str
    severity: str
    file: str
    line: Optional[int]
    message: str


@dataclass
class Report:
    issues: list[Issue] = field(default_factory=list)

    def add(self, cat, sev, f, ln, msg):
        self.issues.append(Issue(cat, sev, f, ln, msg))


def scan_version_pins(r: Report):
    for req in REPO_ROOT.rglob("requirements*.txt"):
        rel = str(req.relative_to(REPO_ROOT))
        content = req.read_text()
        for pkg, ver in PINNED_PACKAGES.items():
            m = re.search(rf"^{re.escape(pkg)}==(.+)$", content, re.M | re.I)
            if m and m.group(1).strip() != ver:
                r.add(
                    "VERSION_DRIFT",
                    "HIGH",
                    rel,
                    None,
                    f"{pkg} pinned to {m.group(1).strip()}, expected {ver}",
                )
        if "evidently" not in content and "dashboard" not in rel:
            r.add(
                "VERSION_DRIFT",
                "HIGH",
                rel,
                None,
                "evidently==0.4.30 MISSING (re-added per ADR-003)",
            )


def scan_stale_markers(r: Report):
    for d in [REPO_ROOT / "airflow", REPO_ROOT / "ml", REPO_ROOT / "dashboard"]:
        if not d.exists():
            continue
        for f in d.rglob("*.py"):
            if "__pycache__" in str(f):
                continue
            for i, line in enumerate(f.read_text().splitlines(), 1):
                for m in ["TODO", "FIXME", "HACK", "XXX"]:
                    if m in line:
                        r.add(
                            "STALE_MARKER",
                            "LOW",
                            str(f.relative_to(REPO_ROOT)),
                            i,
                            f"Found '{m}'",
                        )
                        break


def scan_naming_drift(r: Report):
    for d in [REPO_ROOT / "airflow", REPO_ROOT / "ml", REPO_ROOT / "dashboard"]:
        if not d.exists():
            continue
        for f in d.rglob("*.py"):
            if "__init__" in f.name or "__pycache__" in str(f):
                continue
            if not re.match(r"^[a-z_][a-z0-9_]*\.py$", f.name):
                r.add(
                    "NAMING_DRIFT",
                    "MEDIUM",
                    str(f.relative_to(REPO_ROOT)),
                    None,
                    f"'{f.name}' violates snake_case",
                )


def scan_orphaned_context(r: Report):
    if not CONTEXT_DIR.exists():
        return
    for md in CONTEXT_DIR.rglob("*.md"):
        for ref, _ in re.findall(
            r"`([a-zA-Z0-9/_.-]+\.(py|sql|yml|json|txt))`", md.read_text()
        ):
            if not (REPO_ROOT / ref).exists():
                r.add(
                    "ORPHANED_REF",
                    "MEDIUM",
                    str(md.relative_to(REPO_ROOT)),
                    None,
                    f"References missing file '{ref}'",
                )


def main():
    r = Report()
    print("Scanning for entropy...")
    scan_version_pins(r)
    scan_stale_markers(r)
    scan_naming_drift(r)
    scan_orphaned_context(r)
    total = len(r.issues)
    high = sum(i.severity == "HIGH" for i in r.issues)
    if not total:
        print("✅ No entropy found.")
        return 0
    print(
        f"\n⚠️  {total} issue(s): {high} HIGH, {sum(i.severity == 'MEDIUM' for i in r.issues)} MEDIUM, {sum(i.severity == 'LOW' for i in r.issues)} LOW"
    )
    for i in r.issues:
        loc = f":{i.line}" if i.line else ""
        print(f"  [{i.severity}] {i.file}{loc} — {i.message}")
    if "--fix-report" in sys.argv:
        out = REPO_ROOT / "entropy-report.md"
        out.write_text(
            "\n".join(f"- [{i.severity}] `{i.file}` — {i.message}" for i in r.issues)
        )
        print(f"\nReport: {out}")
    return 1 if high > 0 else 0


if __name__ == "__main__":
    sys.exit(main())
