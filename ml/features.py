"""Feature engineering module."""

import numpy as np
import pandas as pd

from airflow.dags.utils.logger import get_logger
from airflow.dags.utils.types import FEATURE_SENSOR_IDS

logger = get_logger(__name__)


class FeatureEngineer:
    """Feature engineering for sensor data.

    Based on EDA findings:
    - Operational settings (setting_1, setting_2) have near-zero variance
    - They show no correlation with life_ratio/RUL - can be ignored
    - Highly correlated sensor pairs exist (T24, T50, Ps30, phi, etc.)
    - Target metric: life_ratio (0-1) preferred over RUL for ML stability
    - Prevents overfitting to noise inherent in raw RUL range (0-362 cycles)
    """

    WINDOW_SIZES = [5, 10, 15]
    FEATURE_SENSORS = list(FEATURE_SENSOR_IDS)

    # EDA: These columns have already been dropped in data preparation
    # - Nf-dmd, PCNfR_dmd: constant values (~100.0, ~2388.0)
    # - P2, T2, TRA: zero/near-zero variance
    # - farB, epr: constant across dataset (~0.03, ~1.23)
    # - setting_1, setting_2: zero variance operational settings
    DROP_COLUMNS = [
        "unit_number",
        "time_in_cycles",
        "RUL",
    ]

    def __init__(self) -> None:
        """Initialize feature engineer."""
        self.sensor_stats: dict[str, tuple[float, float]] = {}
        self.feature_names: list[str] = []

    def fit(self, X: pd.DataFrame) -> "FeatureEngineer":
        """Fit feature statistics on training data.

        Args:
            X: Training features dataframe (standardized sensor name columns).

        Returns:
            Self for chaining.
        """
        for sensor in self.FEATURE_SENSORS:
            if sensor in X.columns:
                self.sensor_stats[sensor] = (X[sensor].mean(), X[sensor].std())
        return self

    def transform(self, X: pd.DataFrame) -> pd.DataFrame:
        """Generate 105 engineered features (15 sensors × 7 features each).

        Args:
            X: Raw sensor data with standardized sensor name columns (T24, T30, etc.).

        Returns:
            DataFrame with engineered features (NaN-free via forward-fill and 0-fill).

        Note:
            - min_periods=1 ensures rolling windows return value even for first row
            - Any remaining NaN (from std, gradient) filled with 0 or forward-fill
            - Cumsum normalization avoids division by zero
        """
        features_dict: dict[str, list[float]] = {}

        for sensor_id in self.FEATURE_SENSORS:
            if sensor_id not in X.columns:
                continue

            sensor_data = X[sensor_id].values
            sensor_series = pd.Series(sensor_data)

            # 1. Rolling mean (window=5, min_periods=1)
            rolling_mean = sensor_series.rolling(5, min_periods=1).mean().values
            features_dict[f"sensor_{sensor_id}_rolling_mean_5"] = rolling_mean

            # 2. Rolling std (window=10, min_periods=1)
            # std can be NaN on first observation - fill with 0
            rolling_std = sensor_series.rolling(10, min_periods=1).std().values
            rolling_std = np.nan_to_num(rolling_std, nan=0.0)
            features_dict[f"sensor_{sensor_id}_rolling_std_10"] = rolling_std

            # 3. Rolling min (window=15, min_periods=1)
            rolling_min = sensor_series.rolling(15, min_periods=1).min().values
            features_dict[f"sensor_{sensor_id}_rolling_min_15"] = rolling_min

            # 4. Rolling max (window=15, min_periods=1)
            rolling_max = sensor_series.rolling(15, min_periods=1).max().values
            features_dict[f"sensor_{sensor_id}_rolling_max_15"] = rolling_max

            # 5. Rate of change (via gradient)
            # gradient handles edges automatically (computes difference)
            roc = np.gradient(sensor_data)
            features_dict[f"sensor_{sensor_id}_roc"] = roc

            # 6. Cumulative normalized (cumsum / row_count)
            # Avoids NaN by dividing cumsum by (index+1) for each position
            cumsum_norm = np.cumsum(sensor_data) / (np.arange(len(sensor_data)) + 1)
            features_dict[f"sensor_{sensor_id}_cumsum_norm"] = cumsum_norm

            # 7. Exponential weighted mean (span=10)
            # ewm uses decay factor, should not produce NaN for valid input
            ewm = sensor_series.ewm(span=10, adjust=False).mean().values
            features_dict[f"sensor_{sensor_id}_ewm"] = ewm

        result_df = pd.DataFrame(features_dict)

        # Final NaN check and fill (should be minimal after above handling)
        if result_df.isna().any().any():
            n_nan_before = result_df.isna().sum().sum()
            result_df = result_df.fillna(method="bfill").fillna(method="ffill")
            result_df = result_df.fillna(0.0)
            n_nan_after = result_df.isna().sum().sum()
            logger.warning(
                f"NaN handling: {n_nan_before} NaN → completed, "
                f"remaining: {n_nan_after}"
            )

        self.feature_names = list(result_df.columns)
        return result_df


def generate_feature_column_names() -> list[str]:
    """Generate list of engineered feature column names in order.

    Returns:
        List of 105 feature names (15 sensors × 7 transformations each).
    """
    feature_cols = []

    # Order: rolling_mean_5, rolling_std_10, rolling_min_15, rolling_max_15,
    #        roc, cumsum_norm, ewm (7 transformations per sensor)
    for sensor_id in FEATURE_SENSOR_IDS:
        feature_cols.append(f"sensor_{sensor_id}_rolling_mean_5")
    for sensor_id in FEATURE_SENSOR_IDS:
        feature_cols.append(f"sensor_{sensor_id}_rolling_std_10")
    for sensor_id in FEATURE_SENSOR_IDS:
        feature_cols.append(f"sensor_{sensor_id}_rolling_min_15")
    for sensor_id in FEATURE_SENSOR_IDS:
        feature_cols.append(f"sensor_{sensor_id}_rolling_max_15")
    for sensor_id in FEATURE_SENSOR_IDS:
        feature_cols.append(f"sensor_{sensor_id}_roc")
    for sensor_id in FEATURE_SENSOR_IDS:
        feature_cols.append(f"sensor_{sensor_id}_cumsum_norm")
    for sensor_id in FEATURE_SENSOR_IDS:
        feature_cols.append(f"sensor_{sensor_id}_ewm")

    return feature_cols
