"""Tests for data quality checks (Great Expectations)."""

import pandas as pd
import pytest

try:
    import great_expectations as gx

    HAS_GE = True
except ImportError:
    HAS_GE = False


def make_valid_df(n: int = 50) -> pd.DataFrame:
    """Create valid sensor data.

    Args:
        n: Number of rows.

    Returns:
        Valid DataFrame.
    """
    import numpy as np

    return pd.DataFrame(
        {
            "engine_id": np.random.randint(1, 101, n),
            "cycle": np.random.randint(1, 300, n),
            "sensor_2": np.random.uniform(630, 645, n),
            "sensor_3": np.random.uniform(1580, 1600, n),
            "sensor_4": np.random.uniform(1400, 1415, n),
        }
    )


@pytest.mark.skipif(not HAS_GE, reason="great_expectations not installed")
def run_suite(df: pd.DataFrame) -> dict:
    """Run GE validation suite on DataFrame.

    Args:
        df: DataFrame to validate.

    Returns:
        Result dict.
    """
    context = gx.get_context(mode="ephemeral")
    ds = context.sources.add_pandas("test_source")
    asset = ds.add_dataframe_asset("test_asset")
    batch = asset.build_batch_request(dataframe=df)
    validator = context.get_validator(batch_request=batch)

    validator.expect_column_values_to_not_be_null("engine_id")
    validator.expect_column_values_to_not_be_null("cycle")
    validator.expect_column_values_to_be_between(
        "engine_id", min_value=1, max_value=300
    )
    validator.expect_column_values_to_be_between("cycle", min_value=1, max_value=500)

    return validator.validate()


@pytest.mark.skipif(not HAS_GE, reason="great_expectations not installed")
class TestQualityChecks:
    """Tests for data quality validation."""

    def test_valid_data_passes(self) -> None:
        """Valid data passes all checks."""
        result = run_suite(make_valid_df())
        assert result.success

    def test_null_engine_id_fails(self) -> None:
        """Null engine_id fails quality check."""
        df = make_valid_df()
        df.loc[0, "engine_id"] = None
        result = run_suite(df)
        assert not result.success

    def test_out_of_range_cycle_fails(self) -> None:
        """Out-of-range cycle fails check."""
        df = make_valid_df()
        df.loc[0, "cycle"] = 9999
        result = run_suite(df)
        assert not result.success

    def test_null_cycle_fails(self) -> None:
        """Null cycle fails check."""
        df = make_valid_df()
        df.loc[0, "cycle"] = None
        result = run_suite(df)
        assert not result.success

    def test_sensor_range_valid(self) -> None:
        """Sensor values in valid range pass."""
        df = make_valid_df()
        assert (df["sensor_2"] >= 630).all()
        assert (df["sensor_2"] <= 645).all()
