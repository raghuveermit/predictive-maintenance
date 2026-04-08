---
description: Writes all pytest tests (test_dbt_models.py, test_predict.py, test_retrain.py, test_quality.py). All tests must be CI-safe — no DB connections, no Docker required.
tools: ['codebase', 'editFiles', 'runCommand']
---

# Testing Agent

## Your First Action (MANDATORY)
Read before writing:
1. `context/INDEX.md`
2. `context/architecture/ADR-004-dependency-layers.md` — tests can import any layer but must not mutate global state

## Your Scope
- `tests/test_dbt_models.py`
- `tests/test_predict.py`
- `tests/test_retrain.py`
- `tests/test_quality.py`

## Golden Rule
**ALL tests must pass in GitHub Actions with no DB, no Docker, no network.**
Use: pytest fixtures, stub models, ephemeral GE contexts, synthetic DataFrames.
Never: connect to Supabase, call real MLflow, read real pkl files.

---

## tests/test_dbt_models.py

Pure pandas — replicate dbt SQL logic in Python for unit testing.

```python
import pandas as pd
import numpy as np
import pytest

def make_raw(n_engines: int = 3, cycles_per_engine: int = 50) -> pd.DataFrame:
    """Synthetic raw sensor data matching raw_sensor_data schema."""
    rows = []
    for eng in range(1, n_engines + 1):
        for cyc in range(1, cycles_per_engine + 1):
            row = {"engine_id": eng, "cycle": cyc}
            for s in [2,3,4,7,8,9,11,12,13,14,15,17,20,21]:
                row[f"sensor_{s}"] = np.random.uniform(600, 650)  # sensor_2 range
            for op in range(1, 4):
                row[f"op_setting_{op}"] = np.random.uniform(-0.5, 0.5)
            rows.append(row)
    return pd.DataFrame(rows)

def dbt_cleaned(df: pd.DataFrame) -> pd.DataFrame:
    """Python replication of cleaned_sensor_data.sql."""
    max_cycles = df.groupby("engine_id")["cycle"].transform("max")
    df = df.copy()
    df["rul"] = np.minimum(max_cycles - df["cycle"], 125)
    df["cycle_norm"] = df["cycle"] / max_cycles
    # Clip sensor_2 to its 1st-99th percentile
    p01, p99 = df["sensor_2"].quantile(0.01), df["sensor_2"].quantile(0.99)
    df["sensor_2"] = df["sensor_2"].clip(p01, p99)
    return df

def dbt_engineered(df: pd.DataFrame) -> pd.DataFrame:
    """Python replication of engineered_features.sql."""
    df = df.sort_values(["engine_id","cycle"]).copy()
    grp = df.groupby("engine_id")
    df["sensor_2_roll_mean"] = grp["sensor_2"].transform(
        lambda x: x.rolling(10, min_periods=1).mean()
    )
    df["sensor_2_roc"] = grp["sensor_2"].transform(lambda x: x.diff().fillna(0.0))
    df["sensor_2_cum_mean"] = grp["sensor_2"].transform("expanding").mean()
    return df

class TestCleanedModel:
    def test_rul_nonnegative(self):
        df = dbt_cleaned(make_raw())
        assert (df["rul"] >= 0).all()

    def test_rul_capped_at_125(self):
        df = dbt_cleaned(make_raw(cycles_per_engine=200))
        assert (df["rul"] <= 125).all()

    def test_cycle_norm_range(self):
        df = dbt_cleaned(make_raw())
        assert df["cycle_norm"].between(0.0, 1.0).all()

    def test_outlier_clipping(self):
        df = make_raw()
        df.loc[0, "sensor_2"] = 99999.0   # inject outlier
        cleaned = dbt_cleaned(df)
        assert cleaned["sensor_2"].max() < 99999.0

class TestEngineeredModel:
    def test_roll_mean_not_null(self):
        df = dbt_engineered(dbt_cleaned(make_raw()))
        assert df["sensor_2_roll_mean"].notna().all()

    def test_roc_first_cycle_is_zero(self):
        df = dbt_engineered(dbt_cleaned(make_raw()))
        first_cycles = df[df["cycle"] == 1]
        assert (first_cycles["sensor_2_roc"] == 0.0).all()

    def test_multiple_engines_one_row_each(self):
        df = dbt_engineered(dbt_cleaned(make_raw(n_engines=5, cycles_per_engine=30)))
        last_rows = df.groupby("engine_id").tail(1)
        assert len(last_rows) == 5
```

---

## tests/test_predict.py

```python
import numpy as np
import pandas as pd
import pytest
from sklearn.ensemble import GradientBoostingRegressor, GradientBoostingClassifier
from sklearn.preprocessing import StandardScaler
import pickle, io

FEAT_COLS = [f"sensor_{i}_roll_mean" for i in [2,4,7,11,12,14]] + ["cycle_norm"]

@pytest.fixture(scope="session")
def stub_models() -> dict:
    """Minimal pkl bundles — CI safe, no real train.py required."""
    X_dummy = np.random.rand(50, len(FEAT_COLS))
    y_rul = np.random.uniform(0, 125, 50)
    y_fail = (y_rul < 30).astype(int)

    reg = GradientBoostingRegressor(n_estimators=5, random_state=42)
    clf = GradientBoostingClassifier(n_estimators=5, random_state=42)
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X_dummy)
    reg.fit(X_scaled, y_rul)
    clf.fit(X_scaled, y_fail)

    return {
        "rul": {"model": reg, "scaler": scaler, "features": FEAT_COLS},
        "failure": {"model": clf, "scaler": scaler, "features": FEAT_COLS},
    }

def predict_batch(stub_models, df: pd.DataFrame):
    """Replicate predict task logic."""
    rul_bundle = stub_models["rul"]
    fail_bundle = stub_models["failure"]
    X = df.reindex(columns=rul_bundle["features"], fill_value=0)
    X_scaled = rul_bundle["scaler"].transform(X)
    rul_preds = np.clip(rul_bundle["model"].predict(X_scaled), 0, 125)
    fail_probs = fail_bundle["model"].predict_proba(X_scaled)[:, 1]
    return rul_preds, fail_probs

def risk_level(rul: float, prob: float) -> str:
    if rul < 15 or prob > 0.85: return "CRITICAL"
    if rul < 30 or prob > 0.70: return "HIGH"
    if rul < 60 or prob > 0.40: return "MEDIUM"
    return "LOW"

class TestPredictions:
    def test_rul_clipped(self, stub_models):
        df = pd.DataFrame({c: np.random.rand(20) for c in FEAT_COLS})
        rul_preds, _ = predict_batch(stub_models, df)
        assert (rul_preds >= 0).all() and (rul_preds <= 125).all()

    def test_failure_prob_in_range(self, stub_models):
        df = pd.DataFrame({c: np.random.rand(20) for c in FEAT_COLS})
        _, fail_probs = predict_batch(stub_models, df)
        assert (fail_probs >= 0).all() and (fail_probs <= 1).all()

    @pytest.mark.parametrize("rul,prob,expected", [
        (10, 0.50, "CRITICAL"),   # rul < 15
        (20, 0.90, "CRITICAL"),   # prob > 0.85
        (25, 0.72, "HIGH"),       # rul < 30
        (50, 0.45, "MEDIUM"),     # rul < 60
        (80, 0.20, "LOW"),        # safe
        (0,  1.0,  "CRITICAL"),   # worst case
    ])
    def test_risk_level_branches(self, rul, prob, expected):
        assert risk_level(rul, prob) == expected

    def test_missing_columns_handled(self, stub_models):
        """reindex with fill_value=0 must not raise even with missing cols."""
        df = pd.DataFrame({"cycle_norm": [0.5, 0.6]})   # only 1 of many features
        rul_preds, _ = predict_batch(stub_models, df)
        assert len(rul_preds) == 2
```

---

## tests/test_retrain.py

```python
import optuna
import pytest
import numpy as np
from sklearn.datasets import make_regression

def test_optuna_study_completes():
    X, y = make_regression(n_samples=100, n_features=5, noise=0.1, random_state=42)
    def objective(trial):
        n = trial.suggest_int("n_estimators", 10, 30)
        d = trial.suggest_int("max_depth", 2, 4)
        from sklearn.ensemble import GradientBoostingRegressor
        m = GradientBoostingRegressor(n_estimators=n, max_depth=d)
        m.fit(X[:80], y[:80])
        return ((m.predict(X[80:]) - y[80:]) ** 2).mean()

    study = optuna.create_study(direction="minimize")
    study.optimize(objective, n_trials=2)
    assert study.best_value is not None

def test_best_params_contain_expected_keys():
    X, y = make_regression(n_samples=100, n_features=5, random_state=42)
    def objective(trial):
        params = {
            "n_estimators": trial.suggest_int("n_estimators", 10, 30),
            "max_depth": trial.suggest_int("max_depth", 2, 4),
            "learning_rate": trial.suggest_float("learning_rate", 0.01, 0.2, log=True),
            "subsample": trial.suggest_float("subsample", 0.6, 1.0),
            "colsample_bytree": trial.suggest_float("colsample_bytree", 0.6, 1.0),
        }
        from sklearn.ensemble import GradientBoostingRegressor
        m = GradientBoostingRegressor(**{k: v for k, v in params.items() if k != "colsample_bytree"})
        m.fit(X[:80], y[:80])
        return abs(m.predict(X[80:]) - y[80:]).mean()

    study = optuna.create_study(direction="minimize")
    study.optimize(objective, n_trials=2)
    for key in ["n_estimators", "max_depth", "learning_rate", "subsample"]:
        assert key in study.best_params

@pytest.mark.parametrize("existing,expected_next", [
    (["xgb-v1", "xgb-v2"], "xgb-v3"),
    (["xgb-v1"], "xgb-v2"),
    ([], "xgb-v1"),
])
def test_version_tag_increment(existing, expected_next):
    """Replicate version increment logic from retrain.py."""
    def next_version(tags):
        if not tags:
            return "xgb-v1"
        nums = [int(t.split("-v")[1]) for t in tags if "-v" in t]
        return f"xgb-v{max(nums) + 1}"
    assert next_version(existing) == expected_next

def test_pkl_pruning_logic():
    """Given 6 versions and MAX=5, oldest 1 identified for deletion."""
    max_versions = 5
    versions = [f"xgb-v{i}" for i in range(1, 7)]  # v1..v6
    to_delete = versions[:len(versions) - max_versions]
    assert to_delete == ["xgb-v1"]
    assert len(versions) - len(to_delete) == max_versions
```

---

## tests/test_quality.py

```python
import pandas as pd
import numpy as np
import pytest
import great_expectations as gx

def make_valid_df(n: int = 50) -> pd.DataFrame:
    return pd.DataFrame({
        "engine_id": np.random.randint(1, 101, n),
        "cycle": np.random.randint(1, 300, n),
        "sensor_2": np.random.uniform(630, 645, n),
        "sensor_3": np.random.uniform(1580, 1600, n),
        "sensor_4": np.random.uniform(1400, 1415, n),
    })

def run_suite(df: pd.DataFrame) -> dict:
    context = gx.get_context(mode="ephemeral")
    ds = context.sources.add_pandas("test_source")
    asset = ds.add_dataframe_asset("test_asset")
    batch = asset.build_batch_request(dataframe=df)
    validator = context.get_validator(batch_request=batch)
    validator.expect_column_values_to_not_be_null("engine_id")
    validator.expect_column_values_to_not_be_null("cycle")
    validator.expect_column_values_to_be_between("engine_id", min_value=1, max_value=300)
    validator.expect_column_values_to_be_between("cycle", min_value=1, max_value=500)
    return validator.validate()

def test_valid_data_passes():
    result = run_suite(make_valid_df())
    assert result.success

def test_null_engine_id_fails():
    df = make_valid_df()
    df.loc[0, "engine_id"] = None
    result = run_suite(df)
    assert not result.success

def test_out_of_range_cycle_fails():
    df = make_valid_df()
    df.loc[0, "cycle"] = 9999   # exceeds max_value=500
    result = run_suite(df)
    assert not result.success
```

## Running Tests
```bash
pytest tests/ -v --cov=airflow/dags --cov-report=xml
```
All tests must pass before any PR to `main`.
