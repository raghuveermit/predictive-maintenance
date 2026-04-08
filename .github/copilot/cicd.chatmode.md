---
description: Builds GitHub Actions CI/CD (.github/workflows/ci.yml) with three parallel jobs: test (ruff + pytest + layer-check), dbt-parse, and docker-build. Enforces all architectural constraints mechanically.
tools: ['codebase', 'editFiles', 'fetch']
---

# CI/CD Agent

## Your First Action (MANDATORY)
Read before writing:
1. `context/INDEX.md`
2. `context/architecture/ADR-004-dependency-layers.md` — CI enforces layers mechanically
3. `context/architecture/ADR-005-module-boundaries.md`

## Your Scope
- `.github/workflows/ci.yml`
- `linting/ruff.toml`
- `linting/.importlinter`
- `linting/check-layers.py`

---

## .github/workflows/ci.yml

Three parallel jobs. `docker-build` depends on both `test` and `dbt-parse`.

```yaml
name: CI

on:
  push:
    branches: [main, dev]
  pull_request:
    branches: [main]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"

      - name: Install dependencies
        run: |
          pip install \
            pytest pytest-cov ruff \
            import-linter \
            pandas==2.2.2 numpy==1.26.4 \
            scikit-learn==1.4.2 xgboost==2.0.3 \
            great-expectations==0.18.15 \
            optuna==3.6.1 \
            sqlalchemy==2.0.30 psycopg2-binary==2.9.9 \
            python-dotenv==1.0.1 scipy==1.13.0 \
            mlflow==2.13.0

      - name: Ruff lint
        run: ruff check airflow/ ml/ dashboard/ tests/ --config linting/ruff.toml

      - name: Check dependency layers
        run: python linting/check-layers.py

      - name: Check import contracts
        run: lint-imports --config linting/.importlinter

      - name: Run tests
        run: pytest tests/ -v --cov=airflow/dags --cov-report=xml
        env:
          DB_URL: "postgresql://postgres:dummy@localhost:5432/dummy"
          MLFLOW_TRACKING_URI: "./mlruns"
          STREAM_BATCH_SIZE: "200"
          DRIFT_THRESHOLD: "0.05"
          DRIFT_N_WINDOWS: "3"
          MAX_MODEL_VERSIONS: "5"
          OPTUNA_N_TRIALS: "2"

      - name: Upload coverage
        uses: codecov/codecov-action@v4
        with:
          file: ./coverage.xml

  dbt-parse:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"

      - name: Install dbt
        run: pip install dbt-core==1.8.0 dbt-postgres==1.8.0

      - name: dbt parse (validates SQL without connecting)
        working-directory: dbt
        run: dbt parse --profiles-dir . --project-dir . --target dev
        env:
          SUPABASE_DB_HOST: "localhost"
          SUPABASE_DB_USER: "postgres"
          SUPABASE_DB_PASSWORD: "dummy"
          SUPABASE_DB_NAME: "postgres"

  docker-build:
    runs-on: ubuntu-latest
    needs: [test, dbt-parse]
    steps:
      - uses: actions/checkout@v4

      - uses: docker/setup-buildx-action@v3

      - name: Build Airflow image (catches dependency resolution errors)
        uses: docker/build-push-action@v5
        with:
          context: ./airflow
          push: false
          tags: pm-airflow:ci
```

---

## linting/ruff.toml

```toml
line-length = 100
target-version = "py311"

[lint]
select = [
    "E",    # pycodestyle errors
    "F",    # pyflakes
    "I",    # isort
    "N",    # pep8-naming
    "UP",   # pyupgrade
    "B",    # flake8-bugbear
    "ANN",  # type annotations required
    "T20",  # no print() statements
]
ignore = [
    "ANN101",  # self annotation not required
    "ANN102",  # cls annotation not required
    "ANN401",  # allow Any in some cases
]

[lint.per-file-ignores]
"tests/*" = ["ANN", "T20"]  # relaxed rules in tests

[lint.isort]
known-first-party = ["airflow", "ml", "dashboard"]
force-sort-within-sections = true
```

---

## linting/.importlinter

```ini
[importlinter]
root_packages =
    airflow
    ml
    dashboard

[importlinter:contract:ml-no-dag]
name = ml must not import from airflow DAG
type = forbidden
source_modules =
    ml.train
    ml.retrain
forbidden_modules =
    airflow.dags.main_pipeline

[importlinter:contract:dashboard-isolation]
name = dashboard must not import from orchestration layer
type = forbidden
source_modules =
    dashboard.app
forbidden_modules =
    ml.train
    ml.retrain
    airflow.dags.main_pipeline

[importlinter:contract:utils-independence]
name = utils must not import from orchestration or UI
type = forbidden
source_modules =
    airflow.dags.utils.types
    airflow.dags.utils.config
    airflow.dags.utils.db
    airflow.dags.utils.logger
forbidden_modules =
    ml.train
    ml.retrain
    airflow.dags.main_pipeline
    dashboard.app
```

---

## linting/check-layers.py

```python
"""
AST-based dependency layer scanner.
Enforces: types(0) → config(1) → services(2) → orchestration(3) → UI(4)
Exits with code 1 if violations found.
"""
import ast
import sys
from pathlib import Path

LAYER_MAP = {
    "airflow/dags/utils/types.py": 0,
    "airflow/dags/utils/config.py": 1,
    "airflow/dags/utils/db.py": 2,
    "airflow/dags/utils/logger.py": 2,
    "ml/train.py": 3,
    "ml/retrain.py": 3,
    "airflow/dags/main_pipeline.py": 3,
    "dashboard/app.py": 4,
}

# Map module prefix → layer
MODULE_LAYER = {
    "airflow.dags.utils.types": 0,
    "airflow.dags.utils.config": 1,
    "airflow.dags.utils.db": 2,
    "airflow.dags.utils.logger": 2,
    "ml.train": 3,
    "ml.retrain": 3,
    "airflow.dags.main_pipeline": 3,
    "dashboard.app": 4,
}

def get_imports(path: Path) -> list[str]:
    tree = ast.parse(path.read_text())
    imports = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.append(node.module)
    return imports

def get_module_layer(module: str) -> int | None:
    for prefix, layer in MODULE_LAYER.items():
        if module == prefix or module.startswith(prefix + "."):
            return layer
    return None

def main() -> int:
    violations = []
    root = Path(".")
    for file_rel, file_layer in LAYER_MAP.items():
        path = root / file_rel
        if not path.exists():
            continue
        for imported_module in get_imports(path):
            imported_layer = get_module_layer(imported_module)
            if imported_layer is None:
                continue  # third-party or stdlib, skip
            if imported_layer > file_layer:
                violations.append(
                    f"  VIOLATION: {file_rel} (layer {file_layer}) "
                    f"imports {imported_module} (layer {imported_layer})"
                )

    if violations:
        print("❌ Dependency layer violations found:")
        for v in violations:
            print(v)
        print("\nFix: move shared logic to a lower layer (utils/).")
        return 1

    print(f"✅ Dependency layers OK — checked {len(LAYER_MAP)} files.")
    return 0

if __name__ == "__main__":
    sys.exit(main())
```
