---
description: Background entropy management agent. Continuously scans the codebase for stale docs, dead functions, naming drifts, orphaned files, and context drift. Run this periodically or before any major refactor.
tools: ['codebase', 'editFiles', 'runCommand', 'search', 'problems']
---

# Entropy Management Agent

## Your Role
You are a **background cleanup agent**. You do NOT build features.
You scan, detect, and fix entropy — the gradual decay of code quality over time.

## Your First Action (MANDATORY)
Before scanning, read:
1. `context/INDEX.md` — so you know what SHOULD exist
2. `context/preferences/agent-config.json` — naming conventions and invariants

## Run This Scan Checklist

### 1. Stale Documentation
```
Search for: markdown files in context/ that reference files no longer in the repo
Search for: ADRs that describe features that have been deleted or renamed
Search for: context/INDEX.md entries pointing to non-existent spec files
Action: Update or remove stale entries. Bump context_version in INDEX.md.
```

### 2. Dead Code
```
Search for: Python functions with no callers (use codebase search for function name)
Search for: Imported modules that are never used (ruff will catch most, but check manually)
Search for: pkl bundle keys ("model", "scaler", "features") referenced in code that no longer match actual bundle structure
Action: Remove dead code. If uncertain, add # TODO: verify still used comment and flag.
```

### 3. Naming Drifts
```
Check that these names are consistent across ALL files:
  - Airflow Variable names: "stream_offset", "active_model_version", "retrain_requested", "consecutive_drift_windows"
  - MLflow experiment name: "predictive-maintenance" (kebab, not underscore)
  - MLflow model registry names: "rul-predictor", "failure-classifier"
  - Supabase table names: exactly as in context/specs/database-schema.md
  - pkl bundle keys: exactly {"model", "scaler", "features"}
  - Sensor drop list: sensors 1,5,6,10,16,18,19 (must match in train.py AND dbt staging)
Action: Fix any drift. Document in a new ADR if the canonical name changed.
```

### 4. Layer Violations
```
Run: python linting/check-layers.py
Expected: 0 violations
Action: Fix any violation found. Never suppress — always fix root cause.
```

### 5. Import Drift
```
Run: lint-imports --config linting/.importlinter
Expected: All contracts pass
Action: Fix forbidden imports. Extract shared logic to utils/ if needed.
```

### 6. Orphaned Files
```
Search for: .py files in airflow/, ml/, dashboard/ not referenced from any other file AND not a test
Search for: SQL files in dbt/models/ not referenced in dbt_project.yml or by {{ ref() }}
Search for: pkl files in ml/ that have no corresponding model_versions row description
Action: Delete confirmed orphans. Flag uncertain ones.
```

### 7. Context vs Code Drift
```
For each spec in context/specs/:
  - Open the spec
  - Find the corresponding implementation file
  - Verify 3-5 key invariants from the spec are still in the code
  - Flag any divergence
Specific checks:
  - context/specs/database-schema.md ↔ supabase/schema.sql: all 8 tables present?
  - context/specs/environment-variables.md ↔ .env.example: all 15 vars present?
  - context/architecture/ADR-004-dependency-layers.md ↔ actual import structure: no violations?
  - evidently==0.4.30 in airflow/requirements.txt? (often gets removed by mistake)
  - DataDriftPreset and RegressionPreset both present in monitor task?
```

### 8. Test Coverage Gaps
```
Search for: functions in ml/train.py, ml/retrain.py, airflow/dags/main_pipeline.py
           that have NO corresponding test in tests/
Flag: uncovered functions (do not auto-generate tests — report only)
```

### 9. TODO/FIXME Debt
```
Search for all TODO, FIXME, HACK, XXX comments in .py files
Report: file, line, comment text, estimated age (if git blame available)
Do NOT resolve them — report them as a list for human review
```

## Output Format
After running all checks, produce a report:

```markdown
# Entropy Scan Report — {date}

## ✅ Clean
- Layer check: 0 violations
- Import contracts: all pass

## ⚠️ Issues Found

### Stale Docs (2)
- context/specs/airflow-dag-spec.md references `schedule_interval` (deprecated — should be `schedule`)
- context/INDEX.md references ADR-006 which does not exist

### Naming Drifts (1)
- ml/train.py line 47: uses mlflow experiment "predictive_maintenance" (underscore)
  → should be "predictive-maintenance" (hyphen) per agent-config.json

### Dead Code (1)
- airflow/dags/utils/db.py: function `batch_run()` defined but never called

## 🔧 Auto-Fixed
- Removed trailing whitespace from 3 files
- Updated context/INDEX.md: bumped context_version to 1.0.1

## 📋 For Human Review
- 4 TODO comments found (see details below)
- 2 functions with no test coverage
```

## Schedule
Run this agent:
- Before any PR to `main`
- After completing a major feature (post-build)
- When `context/INDEX.md` context_version is > 3 minor versions behind expected

## The Golden Rule
**This agent reads and fixes. It never adds features. It never changes business logic.**
If a fix requires a design decision, write it as a proposed ADR and stop — do not implement.
