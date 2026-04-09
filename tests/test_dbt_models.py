"""Tests for dbt model SQL logic (pure pandas replication)."""

import numpy as np
import pandas as pd


def make_raw(n_engines: int = 3, cycles_per_engine: int = 50) -> pd.DataFrame:
    """Synthetic raw sensor data matching raw_sensor_data schema.

    Args:
        n_engines: Number of engines.
        cycles_per_engine: Cycles per engine.

    Returns:
        Raw sensor DataFrame.
    """
    rows = []
    for eng in range(1, n_engines + 1):
        for cyc in range(1, cycles_per_engine + 1):
            row = {"engine_id": eng, "cycle": cyc}
            for s in [2, 3, 4, 7, 8, 9, 11, 12, 13, 14, 15, 17, 20, 21]:
                row[f"sensor_{s}"] = np.random.uniform(600, 650)
            for op in range(1, 4):
                row[f"op_setting_{op}"] = np.random.uniform(-0.5, 0.5)
            rows.append(row)
    return pd.DataFrame(rows)


def dbt_cleaned(df: pd.DataFrame) -> pd.DataFrame:
    """Python replication of cleaned_sensor_data.sql.

    Args:
        df: Raw sensor data.

    Returns:
        Cleaned data with RUL, cycle_norm, clipped sensor_2.
    """
    max_cycles = df.groupby("engine_id")["cycle"].transform("max")
    df = df.copy()
    df["rul"] = np.minimum(max_cycles - df["cycle"], 125)
    df["cycle_norm"] = df["cycle"] / max_cycles

    # Clip sensor_2 to 1st-99th percentile
    p01, p99 = df["sensor_2"].quantile(0.01), df["sensor_2"].quantile(0.99)
    df["sensor_2"] = df["sensor_2"].clip(p01, p99)
    return df


def dbt_engineered(df: pd.DataFrame) -> pd.DataFrame:
    """Python replication of engineered_features.sql.

    Args:
        df: Cleaned sensor data.

    Returns:
        Data with engineered features (rolling, ROC, cum mean, EWMA).
    """
    df = df.sort_values(["engine_id", "cycle"]).copy()
    grp = df.groupby("engine_id")

    df["sensor_2_roll_mean"] = grp["sensor_2"].transform(
        lambda x: x.rolling(10, min_periods=1).mean()
    )
    df["sensor_2_roc"] = grp["sensor_2"].transform(lambda x: x.diff().fillna(0.0))
    df["sensor_2_cum_mean"] = grp["sensor_2"].transform(lambda x: x.expanding().mean())
    df["sensor_2_ewm"] = grp["sensor_2"].transform(lambda x: x.ewm(span=10).mean())

    return df


class TestCleanedModel:
    """Tests for cleaned_sensor_data.sql logic."""

    def test_rul_nonnegative(self) -> None:
        """RUL should never be negative."""
        df = dbt_cleaned(make_raw())
        assert (df["rul"] >= 0).all()

    def test_rul_capped_at_125(self) -> None:
        """RUL should be capped at 125 (CMAPSS convention)."""
        df = dbt_cleaned(make_raw(cycles_per_engine=200))
        assert (df["rul"] <= 125).all()

    def test_cycle_norm_range(self) -> None:
        """Cycle norm should be in [0, 1]."""
        df = dbt_cleaned(make_raw())
        assert df["cycle_norm"].between(0.0, 1.0).all()

    def test_outlier_clipping(self) -> None:
        """Extreme sensor_2 values should be clipped."""
        df = make_raw()
        df.loc[0, "sensor_2"] = 99999.0
        cleaned = dbt_cleaned(df)
        assert cleaned["sensor_2"].max() < 99999.0

    def test_rul_decreasing_per_engine(self) -> None:
        """RUL should decrease (or stay same) as cycle increases."""
        df = dbt_cleaned(make_raw(n_engines=1, cycles_per_engine=100))
        df = df.sort_values("cycle")
        rul_values = df["rul"].values
        for i in range(1, len(rul_values)):
            assert rul_values[i] <= rul_values[i - 1]


class TestEngineeredModel:
    """Tests for engineered_features.sql logic."""

    def test_roll_mean_not_null(self) -> None:
        """Rolling mean should not be null."""
        df = dbt_engineered(dbt_cleaned(make_raw()))
        assert df["sensor_2_roll_mean"].notna().all()

    def test_roc_first_cycle_is_zero(self) -> None:
        """First cycle ROC should be zero (no prior value)."""
        df = dbt_engineered(dbt_cleaned(make_raw()))
        first_cycles = df[df["cycle"] == 1]
        assert (first_cycles["sensor_2_roc"] == 0.0).all()

    def test_cum_mean_increasing_or_stable(self) -> None:
        """Cumulative mean should not oscillate wildly."""
        df = dbt_engineered(dbt_cleaned(make_raw(n_engines=1)))
        cum_vals = df["sensor_2_cum_mean"].values
        diffs = np.abs(np.diff(cum_vals))
        raw_sensor_std = df["sensor_2"].std()
        assert np.mean(diffs) < raw_sensor_std

    def test_ewm_smoothed(self) -> None:
        """EWM should be smoother than raw sensor data."""
        df = dbt_engineered(dbt_cleaned(make_raw(n_engines=1)))
        raw_std = df["sensor_2"].std()
        ewm_std = df["sensor_2_ewm"].std()
        assert ewm_std <= raw_std

    def test_multiple_engines_independent(self) -> None:
        """Features per engine should not leak."""
        df = dbt_engineered(dbt_cleaned(make_raw(n_engines=5, cycles_per_engine=30)))
        for eng_id in range(1, 6):
            eng_data = df[df["engine_id"] == eng_id]
            assert len(eng_data) == 30
            assert eng_data["sensor_2_roll_mean"].notna().all()
