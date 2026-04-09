# Context Documentation Manifest

**Last Updated**: 2025-01  
**Status**: ✅ All mandatory specs complete  
**Audience**: All agents and developers

---

## Overview

This manifest catalogs all documentation files in the `context/` directory. **Every agent MUST read `INDEX.md` first** before taking action on ANY task.

---

## Document Index

### 1. **Master Index** (START HERE)
- **File**: [context/INDEX.md](context/INDEX.md)
- **Purpose**: Single source of truth for all project knowledge
- **Contents**:
  - Quick reference (project identity, stack, metrics)
  - ADR registry with status and links
  - Specification index with file locations
  - Repo structure (canonical)
  - Model versioning convention
  - Key implementation notes

**⚠️ MANDATORY**: Read this first before any action.

---

## Architecture Decisions (ADRs)

All architectural decisions are documented as ADRs stored in `context/architecture/`.

| ID | Title | Status | What It Covers |
|---|---|---|---|
| [ADR-001](context/architecture/ADR-001-stack-decisions.md) | Full Stack Selection | ✅ Accepted | Why each tool (Airflow, Supabase, dbt, MLflow, Streamlit) |
| [ADR-002](context/architecture/ADR-002-drift-detection.md) | Drift Detection Strategy | ✅ Accepted | Why scipy KS test + MLflow (not pure statistical) |
| [ADR-003](context/architecture/ADR-003-evidently-reintegration.md) | Evidently AI Reintegration | ✅ Accepted | Why Evidently 0.4.30 for HTML reports alongside MLflow |
| [ADR-004](context/architecture/ADR-004-dependency-layers.md) | Dependency Layer Enforcement | ✅ Accepted | Import hierarchy: types → config → services → orchestration → UI |
| [ADR-005](context/architecture/ADR-005-module-boundaries.md) | Module Boundary Rules | ✅ Accepted | Why ml/ ≠ airflow/, dashboard/ ≠ ml/, etc. |
| [ADR-006](context/architecture/ADR-006-ensemble-learning.md) | Ensemble Learning (RF+Ridge) | ✅ Accepted | Why 70% RandomForest + 30% Ridge regressor (vs. single model) |
| [ADR-007](context/architecture/ADR-007-multi-dataset-training.md) | Multi-Dataset Training (FD001-004) | ✅ Accepted | Why concatenate all 4 NASA CMAPSS datasets (160K samples, 707 engines) |

---

## Specifications (Detailed Implementation Guides)

All specs are stored in `context/specs/` and describe HOW to implement each component.

| File | Purpose | Audience | Updated |
|---|---|---|---|
| [database-schema.md](context/specs/database-schema.md) | 8 Supabase tables: schema, indexes, constraints | Backend + Data eng | 2025-01 |
| [ml-pipeline-spec.md](context/specs/ml-pipeline-spec.md) | train.py + retrain.py: logic, retrain conditions, rollback | ML eng | 2025-01 |
| [airflow-dag-spec.md](context/specs/airflow-dag-spec.md) | 8 tasks: dag structure, task IDs, branching logic | Orchestration | 2025-01 |
| [dashboard-spec.md](context/specs/dashboard-spec.md) | 13 dashboard sections: SQL queries, Plotly charts | Frontend / BI | 2025-01 |
| [environment-variables.md](context/specs/environment-variables.md) | 15 env vars: names, purposes, defaults, validation | DevOps | 2025-01 |
| [dbt-models-spec.md](context/specs/dbt-models-spec.md) | 3 dbt models: staging, marts, window functions | Data eng + dbt | 2025-01 |
| [evidently-integration-spec.md](context/specs/evidently-integration-spec.md) | Evidently AI reports: DataDriftPreset, RegressionPreset, HTML output | ML monitoring | 2025-01 |
| **[mlflow-logging-convention.md](context/specs/mlflow-logging-convention.md)** | ✨ **NEW**: MLflow logging format: run names, params, metrics, artifacts | ALL engineers | 2025-01 |

---

## Agent Configuration & Preferences

| File | Purpose | Format |
|---|---|---|
| [context/preferences/agent-config.json](context/preferences/agent-config.json) | Compacted agent preferences, code style rules, naming conventions | JSON |

**Key Contents**:
- Code style: ruff, line length 100, type annotations required
- Naming conventions: snake_case Python, UPPER-CASE root docs
- Dependency layer enforcement config
- Agent behavior rules (always read INDEX first, document as ADR)
- Technology versions + URIs (MLflow, Evidently, Airflow)
- Compacted decisions (port 5432, dbt --no-full-refresh, etc.)

---

## MLflow Logging Convention (NEW)

**File**: [context/specs/mlflow-logging-convention.md](context/specs/mlflow-logging-convention.md)  
**Status**: ✨ Comprehensive, mandatory for all model runs

### Sections

1. **Run Naming** — Format: `{model_type}-{dataset_scope}-{context}-{timestamp}`
   - Example: `ensemble-v1-all-fd-airflow-dag-2025-01-15T10:15:22`

2. **Description** — 3-line human-readable summary
   - Architecture + hyperparams
   - Data composition
   - Training purpose

3. **Parameters** — 20+ mandatory fields
   - Model type, base models, weights
   - Training samples, engines, datasets
   - Feature engineering details
   - Hyperparameters (RF, Ridge)

4. **Metrics** — Test set only (no training metrics)
   - RUL regressor: mae_rul, rmse_rul, r2_rul
   - Failure classifier: auc_failure, f1_failure, precision_failure, recall_failure
   - Optional: inference_time_ms, training_time_sec, model_size_mb

5. **Artifacts** — Serialized models + metadata
   - `rul_model_ensemble-v1.pkl` — RUL regressor bundle
   - `failure_model_ensemble-v1.pkl` — Failure classifier bundle
   - `feature_names.json` — 105 engineered features
   - `scaler_ensemble-v1.pkl` — StandardScaler (fitted on train)
   - Optional: feature_importance.json, confusion_matrix.png, test_predictions.json

6. **Tags** — Key-value metadata for filtering
   - stage: "production", "development", "validation"
   - dataset_scope, model_version, training_trigger
   - Optional: git_commit, author, baseline_comparison

7. **Model Registry** — Deployment pipeline
   - Register as "rul-predictor" (regressor) and "failure-classifier"
   - Stage transitions: Staging → Production

8. **Inference Pipeline** — How to load and use models
   - Load from MLflow model registry
   - Generate RUL [0, 1] + failure_prob [0, 1]
   - Map to risk levels (NORMAL, HIGH, CRITICAL)

9. **Drift Monitoring** — Integrating with scipy KS test
   - Compare prod vs retrain predictions
   - Log Evidently HTML reports

10. **Testing Checklist** — Pre-deployment validation
    - Run naming format
    - Description 3-liner
    - All mandatory params present
    - Metrics on test set only
    - Artifacts properly saved
    - Tags complete

11. **Example: Complete Train Run** — Full pseudocode showing all logging

---

## How to Use This Documentation

### For Agents
1. **Always start**: Read [context/INDEX.md](context/INDEX.md) first
2. **For architectural questions**: Read relevant ADR (e.g., ADR-006 for ensemble reasoning)
3. **For implementation**: Read the spec (e.g., mlflow-logging-convention.md for MLflow format)
4. **For code style**: Consult [context/preferences/agent-config.json](context/preferences/agent-config.json)

### For Developers
1. **Understanding why**: Read ADRs
2. **Understanding how**: Read specs
3. **Quick reference**: Check INDEX.md

### For DevOps / Infrastructure
- Stack decisions: [ADR-001](context/architecture/ADR-001-stack-decisions.md)
- Environment setup: [environment-variables.md](context/specs/environment-variables.md)
- Database schema: [database-schema.md](context/specs/database-schema.md)

---

## File Location Quick Reference

```
context/
├── INDEX.md                              ← START HERE
├── architecture/
│   ├── ADR-001-stack-decisions.md
│   ├── ADR-002-drift-detection.md
│   ├── ADR-003-evidently-reintegration.md
│   ├── ADR-004-dependency-layers.md
│   ├── ADR-005-module-boundaries.md
│   ├── ADR-006-ensemble-learning.md
│   └── ADR-007-multi-dataset-training.md
├── specs/
│   ├── database-schema.md
│   ├── ml-pipeline-spec.md
│   ├── airflow-dag-spec.md
│   ├── dashboard-spec.md
│   ├── environment-variables.md
│   ├── dbt-models-spec.md
│   ├── evidently-integration-spec.md
│   └── mlflow-logging-convention.md    ← NEW
└── preferences/
    └── agent-config.json
```

---

## Versioning

| Field | Value |
|---|---|
| Manifest Version | 1.0.0 |
| Last Updated | 2025-01 |
| Updated By | Documentation Sync |
| Next Review | Upon major architecture change |

---

## Maintenance

- **Add new ADR**: Update INDEX.md → architecture section
- **Add new spec**: Update INDEX.md → specifications table
- **Update preferences**: Edit agent-config.json
- **Major change**: Increment context version in INDEX.md

---

## Key Project Facts (Memorize These)

- **Stack**: Airflow 2.9 + Supabase 15 + dbt 1.8 + MLflow 2.13 + Streamlit 1.35 + Evidently 0.4.30
- **Data**: 160,359 samples from 707 engines (FD001-FD004)
- **Model**: Ensemble (RF 70% + Ridge 30%) — R²=0.684, AUC=0.850
- **RUL Range**: [0, 1] normalized per engine, capped at 125 cycles
- **Retrain Trigger**: KS drift test OR `retrain_requested` Airflow Variable
- **Import Hierarchy**: types → config → services → orchestration → UI
- **Logging**: ALL model runs use mlflow-logging-convention.md format
- **Port**: Supabase direct connection port 5432 (NOT 6543 pooler)
- **Split**: Engine-level train/test (80/20 on 707 engines = 208/85 with leakage prevention)

---

## Related Documents Outside Context

- [.github/copilot-instructions.md](.github/copilot-instructions.md) — Global Copilot rules
- [SETUP.md](SETUP.md) — How to set up the project locally
- [README.md](README.md) — Project overview

