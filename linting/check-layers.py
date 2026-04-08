#!/usr/bin/env python3
"""
check-layers.py — AST-based dependency layer violation scanner.

Scans all Python files in the repo and verifies that imports respect
the strict dependency layer hierarchy defined in ADR-004.

Layer hierarchy (lower number = lower layer):
  0: airflow/dags/utils/types.py
  1: airflow/dags/utils/config.py
  2: airflow/dags/utils/db.py, airflow/dags/utils/logger.py
  3: ml/train.py, ml/retrain.py, airflow/dags/main_pipeline.py
  4: dashboard/app.py

Exit code 0 = no violations.
Exit code 1 = violations found (blocks CI).

Usage:
    python linting/check-layers.py
    python linting/check-layers.py --verbose
"""

import ast
import sys
import os
from pathlib import Path
from typing import Optional

REPO_ROOT = Path(__file__).parent.parent

# Layer definitions: file path (relative to repo root) -> layer number
LAYER_MAP: dict[str, int] = {
    "airflow/dags/utils/types.py": 0,
    "airflow/dags/utils/config.py": 1,
    "airflow/dags/utils/db.py": 2,
    "airflow/dags/utils/logger.py": 2,
    "ml/train.py": 3,
    "ml/retrain.py": 3,
    "airflow/dags/main_pipeline.py": 3,
    "dashboard/app.py": 4,
}

# Module prefix -> layer number (for import matching)
MODULE_PREFIX_LAYERS: list[tuple[str, int]] = [
    ("airflow.dags.utils.types", 0),
    ("airflow.dags.utils.config", 1),
    ("airflow.dags.utils.db", 2),
    ("airflow.dags.utils.logger", 2),
    ("airflow.dags.main_pipeline", 3),
    ("ml.train", 3),
    ("ml.retrain", 3),
    ("dashboard.app", 4),
    ("dashboard", 4),
    ("ml", 3),
]

# Module boundaries: source module prefix -> list of forbidden import prefixes
FORBIDDEN_IMPORTS: dict[str, list[str]] = {
    "ml": ["airflow.dags.main_pipeline", "dashboard"],
    "dashboard": ["ml.train", "ml.retrain", "airflow.dags.main_pipeline"],
    "airflow.dags.utils": ["airflow.dags.main_pipeline", "ml", "dashboard"],
}


def get_file_layer(rel_path: str) -> Optional[int]:
    """Return the layer number for a file, or None if not in the layer map."""
    return LAYER_MAP.get(rel_path)


def get_import_layer(module_name: str) -> Optional[int]:
    """Return the layer number for an import, or None if it's a third-party/stdlib import."""
    for prefix, layer in sorted(MODULE_PREFIX_LAYERS, key=lambda x: -len(x[0])):
        if module_name == prefix or module_name.startswith(prefix + "."):
            return layer
    return None


def is_forbidden_import(source_file: str, import_module: str) -> Optional[str]:
    """
    Return a violation message if this import violates module boundaries,
    or None if it is allowed.
    """
    for source_prefix, forbidden_list in FORBIDDEN_IMPORTS.items():
        if source_file.replace("/", ".").startswith(source_prefix):
            for forbidden in forbidden_list:
                if import_module == forbidden or import_module.startswith(forbidden + "."):
                    return (
                        f"Module boundary violation: '{source_file}' "
                        f"(prefix '{source_prefix}') imports forbidden module '{import_module}'"
                    )
    return None


def extract_imports(filepath: Path) -> list[str]:
    """Parse a Python file and extract all imported module names."""
    try:
        source = filepath.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(filepath))
    except (SyntaxError, UnicodeDecodeError) as exc:
        print(f"  PARSE ERROR in {filepath}: {exc}", file=sys.stderr)
        return []

    imports: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                imports.append(node.module)
    return imports


def scan_file(filepath: Path, verbose: bool = False) -> list[str]:
    """Scan a single file for layer and boundary violations. Returns list of violation strings."""
    rel_path = str(filepath.relative_to(REPO_ROOT))
    violations: list[str] = []

    source_layer = get_file_layer(rel_path)
    imports = extract_imports(filepath)

    for imported_module in imports:
        # Check layer hierarchy violations
        if source_layer is not None:
            imported_layer = get_import_layer(imported_module)
            if imported_layer is not None and imported_layer > source_layer:
                violations.append(
                    f"LAYER VIOLATION in {rel_path} (layer {source_layer}): "
                    f"imports '{imported_module}' which is layer {imported_layer} "
                    f"(higher layers cannot import from lower layers... wait, that's backwards). "
                    f"Actually: lower layers cannot import from HIGHER layers."
                )

        # Check module boundary violations
        boundary_violation = is_forbidden_import(rel_path, imported_module)
        if boundary_violation:
            violations.append(boundary_violation)

    if verbose and violations:
        for v in violations:
            print(f"  ❌ {v}")
    elif verbose:
        print(f"  ✅ {rel_path}")

    return violations


def main() -> int:
    verbose = "--verbose" in sys.argv or "-v" in sys.argv

    # Find all Python files in monitored directories
    scan_dirs = [
        REPO_ROOT / "airflow" / "dags",
        REPO_ROOT / "ml",
        REPO_ROOT / "dashboard",
    ]

    all_violations: list[str] = []
    files_scanned = 0

    for scan_dir in scan_dirs:
        if not scan_dir.exists():
            continue
        for py_file in scan_dir.rglob("*.py"):
            if "__pycache__" in str(py_file):
                continue
            files_scanned += 1
            violations = scan_file(py_file, verbose=verbose)
            all_violations.extend(violations)

    print(f"\n{'=' * 60}")
    print(f"Layer Check — {files_scanned} files scanned")
    print(f"{'=' * 60}")

    if all_violations:
        print(f"\n❌ {len(all_violations)} VIOLATION(S) FOUND:\n")
        for v in all_violations:
            print(f"  • {v}")
        print(
            "\nFix these violations before committing."
            "\nSee context/architecture/ADR-004-dependency-layers.md"
        )
        return 1
    else:
        print(f"\n✅ No layer violations found across {files_scanned} files.")
        return 0


if __name__ == "__main__":
    sys.exit(main())
