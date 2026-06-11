from pathlib import Path

import numpy as np
import pandas as pd

from airflow.dags.utils.config import load_config
from airflow.dags.utils.db import DatabaseConnection
from airflow.dags.utils.logger import get_logger
from airflow.dags.utils.types import (
    RUL_ALERT_THRESHOLD,
    RUL_MAX,
    SENSOR_INDEX_TO_NAME,
)
from ml.features import FeatureEngineer, generate_feature_column_names

logger = get_logger(__name__)


def load_training_data() -> tuple[list[tuple], list[str]]:
    """Load training data from database or CSV bootstrap.

    Returns:
        Tuple of (results, feature_cols) where:
        - results: List[Tuple] format [unit_number, feat1, ..., feat105, rul]
        - feature_cols: List[str] of 105 engineered feature names (in order)

    Raises:
        FileNotFoundError: If CSV files not found in bootstrap mode.
        ValueError: If no training data available from either source.
    """
    db_config, _, pipeline_config = load_config()
    db = DatabaseConnection(db_config.db_url)

    # Try database first
    try:
        logger.info("Attempting to load engineered features from database...")
        feature_cols = generate_feature_column_names()
        results = db.execute_query(
            "SELECT engine_id, {}, rul FROM engineered_features "
            "WHERE engine_id IS NOT NULL "
            "ORDER BY engine_id, cycle ASC".format(", ".join(feature_cols))
        )

        if results and len(results) > 0:
            # Build feature column names expected from database
            # Validate that results structure matches expectations
            # Database path should also return: [unit_number, feat1, ..., feat105, rul]
            logger.info(
                f"Loaded {len(results)} rows from database "
                f"({len(results[0])} columns per row)"
            )
            return results, feature_cols

    except Exception as e:
        logger.warning(
            f"Database query failed ({type(e).__name__}): {str(e)}. "
            "Switching to CSV bootstrap mode..."
        )

    # Bootstrap from CSV files
    return load_from_csv()


def load_from_csv() -> tuple[list[tuple], list[str]]:
    """Load training data from ALL FD CSV files (FD001-FD004).

    Returns:
        Tuple of (results, feature_cols) where:
        - results: List[Tuple] format [unit_number, feat1, ..., feat105, rul_normalized]
        - feature_cols: List[str] of 105 engineered feature names (in order)
        - RUL is normalized to [0, 1] per engine: time_in_cycles / max_time_per_engine

    Raises:
        FileNotFoundError: If CSV files not found.
    """
    # Load all 4 FD datasets (FD001, FD002, FD003, FD004)
    all_dataframes = []
    engineer = FeatureEngineer()
    initialized = False

    sensor_column_names = [SENSOR_INDEX_TO_NAME[i] for i in range(1, 22)]
    csv_column_names = [
        "unit_number",
        "time_in_cycles",
        "op_setting_1",
        "op_setting_2",
        "op_setting_3",
    ] + sensor_column_names

    for fd_idx in range(1, 5):  # FD001-FD004
        dataset = f"FD00{fd_idx}"
        csv_path = Path("data/raw") / f"train_{dataset}.txt"
        rul_path = Path("data/raw") / f"RUL_{dataset}.txt"

        if not csv_path.exists() or not rul_path.exists():
            raise FileNotFoundError(
                f"Training data files not found: {csv_path}, {rul_path}"
            )

        logger.info(f"Loading raw sensor data from {csv_path}...")
        df_raw = pd.read_csv(
            csv_path,
            sep=r"\s+",
            header=None,
            names=csv_column_names,
        )

        logger.info(f"  └─ Loaded {len(df_raw)} rows × {len(df_raw.columns)} columns")

        # Load RUL values (one per engine in this dataset)
        logger.info(f"Loading RUL from {rul_path}...")
        rul_data = pd.read_csv(rul_path, header=None, names=["rul"])
        logger.info(f"  └─ Loaded RUL for {len(rul_data)} engines")

        # Feature engineering: extract selected sensors
        from airflow.dags.utils.types import FEATURE_SENSOR_IDS

        df_selected_sensors = df_raw[list(FEATURE_SENSOR_IDS)]

        if not initialized:
            engineer.fit(df_selected_sensors)
            initialized = True

        df_engineered = engineer.transform(df_selected_sensors)

        logger.info(f"  └─ Generated {len(df_engineered.columns)} engineered features")

        # Normalize RUL: cycles / max_cycles_per_engine
        # This normalizes RUL to [0, 1] range per engine
        max_cycles_per_engine = df_raw.groupby("unit_number")[
            "time_in_cycles"
        ].transform("max")
        rul_normalized = df_raw["time_in_cycles"].to_numpy(
            dtype=np.float64
        ) / max_cycles_per_engine.to_numpy(dtype=np.float64)

        # Assemble: [unit_number, feat1-105, rul_normalized]
        df_engineered.insert(
            0,
            "_unit_number",
            pd.Series(df_raw["unit_number"].values, index=df_engineered.index),
        )
        df_engineered["_rul"] = rul_normalized

        all_dataframes.append(df_engineered)
        logger.info(f"  └─ Dataset {dataset} processed: {len(df_engineered)} rows")

    # Concatenate all datasets
    df_combined = pd.concat(all_dataframes, ignore_index=True)
    logger.info(
        f"\nTotal training data: {len(df_combined)} rows from all 4 FD datasets"
    )

    # Convert to list of tuples
    results = [tuple(row) for row in df_combined.values]
    feature_cols = engineer.feature_names

    logger.info(
        f"Assembled {len(results)} training samples "
        f"(format: [unit_number, feat1-105, rul_normalized])"
    )

    return results, feature_cols


def validate_and_extract_data(
    results: list[tuple], feature_cols: list[str]
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Extract and validate features and targets from results.

    Results format: [unit_number, feat1, ..., feat105, rul]
    Expected shape: (n_samples, 107) where n_samples = 20,631

    Args:
        results: List of tuples from data loading.
        feature_cols: List of feature column names (should be length 105).

    Returns:
        Tuple of (engines, X_full, y_rul, y_failure)
        - engines: (n_samples,) unit number array
        - X_full: (n_samples, 105) feature matrix
        - y_rul: (n_samples,) RUL target (capped at RUL_MAX)
        - y_failure: (n_samples,) binary failure indicator

    Raises:
        ValueError: If results format is invalid or data validation fails.
    """
    if not results:
        raise ValueError("No training data available")

    # Validate structure: each row should have unit_number + 105 features + rul
    expected_cols = 1 + len(feature_cols) + 1  # unit_number + features + rul
    first_row = results[0]

    if len(first_row) != expected_cols:
        raise ValueError(
            f"Results structure invalid: got {len(first_row)} columns, "
            f"expected {expected_cols} (1 + {len(feature_cols)} + 1)"
        )

    logger.info(f"Validating {len(results)} results tuples...")

    # Extract vectors
    # Format: [unit_number, feat1, ..., feat105, rul]
    engines = np.array([row[0] for row in results], dtype=float)
    X_full = np.array([row[1:-1] for row in results], dtype=float)
    y_rul_raw = np.array([row[-1] for row in results], dtype=float)

    # Validate shapes
    if X_full.shape[1] != len(feature_cols):
        raise ValueError(
            f"Feature matrix shape mismatch: got {X_full.shape[1]} features, "
            f"expected {len(feature_cols)}"
        )

    logger.info(
        f"Extracted data: engines={engines.shape}, X={X_full.shape}, "
        f"y_rul={y_rul_raw.shape}"
    )

    # Cap RUL at RUL_MAX and create failure indicator
    y_rul = np.minimum(y_rul_raw, RUL_MAX)
    y_failure = (y_rul <= RUL_ALERT_THRESHOLD).astype(int)

    # Validate data ranges
    logger.info(
        f"RUL range: [{y_rul.min():.4f}, {y_rul.max():.4f}] (normalized to [0, 1])"
    )

    # For normalized RUL, use 0.25 as critical threshold (top 25% of engines)
    # This corresponds to last 25% of engine life
    rul_critical_threshold = 0.25
    y_failure = (y_rul <= rul_critical_threshold).astype(int)

    logger.info(
        f"Failure rate: {y_failure.mean():.2%} "
        f"({y_failure.sum()} / {len(y_failure)} engines in critical state, "
        f"RUL <= {rul_critical_threshold})"
    )

    # Check for NaN or Inf
    if np.any(np.isnan(X_full)) or np.any(np.isinf(X_full)):
        nan_count = np.isnan(X_full).sum()
        inf_count = np.isinf(X_full).sum()
        logger.error(
            f"Feature matrix contains invalid values: {nan_count} NaN, {inf_count} Inf"
        )
        raise ValueError("Feature matrix contains NaN or Inf values")

    return engines, X_full, y_rul, y_failure
