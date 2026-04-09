"""Layer 1 — Configuration management. Imports: types.py only."""

import os
from dataclasses import dataclass

try:
    from utils.types import (
        DRIFT_ALPHA,
        DRIFT_N_WINDOWS,
        FAILURE_PROBABILITY_THRESHOLD,
        MAX_MODEL_VERSIONS,
        OPTUNA_N_TRIALS,
        RUL_ALERT_THRESHOLD,
    )
except ModuleNotFoundError:
    from airflow.dags.utils.types import (
        DRIFT_ALPHA,  # noqa: F401
        DRIFT_N_WINDOWS,  # noqa: F401
        FAILURE_PROBABILITY_THRESHOLD,  # noqa: F401
        MAX_MODEL_VERSIONS,  # noqa: F401
        OPTUNA_N_TRIALS,  # noqa: F401
        RUL_ALERT_THRESHOLD,  # noqa: F401
    )
from dotenv import load_dotenv


@dataclass(frozen=True)
class DatabaseConfig:
    """Database connection configuration."""

    db_url: str
    supabase_host: str
    supabase_user: str
    supabase_password: str
    supabase_db: str


@dataclass(frozen=True)
class MLflowConfig:
    """MLflow tracking configuration."""

    tracking_uri: str
    experiment_name: str


@dataclass(frozen=True)
class PipelineConfig:
    """Pipeline operational thresholds and settings."""

    stream_batch_size: int
    stream_dataset: str
    drift_n_windows: int
    drift_alpha: float
    rul_alert_threshold: int
    failure_prob_threshold: float
    max_model_versions: int
    optuna_n_trials: int


def load_config() -> tuple[DatabaseConfig, MLflowConfig, PipelineConfig]:
    """Load all configuration from environment variables.

    Returns:
        Tuple of (DatabaseConfig, MLflowConfig, PipelineConfig).

    Raises:
        KeyError: If required DB_URL not set.
    """
    # Load .env file (safe for Docker: .env won't exist there)
    load_dotenv()

    # Database config
    db_url = os.environ["DB_URL"]
    # Parse Supabase credentials from DB_URL: postgresql://USER:PASSWORD@HOST:PORT/DB
    parts = db_url.split("://")[1].split("@")
    user_pass = parts[0].split(":")
    host_port_db = parts[1].split("/")
    host = host_port_db[0]
    db_name = host_port_db[1]

    db_config = DatabaseConfig(
        db_url=db_url,
        supabase_host=host,
        supabase_user=user_pass[0],
        supabase_password=user_pass[1],
        supabase_db=db_name,
    )

    # MLflow config
    mlflow_config = MLflowConfig(
        tracking_uri=os.environ.get("MLFLOW_TRACKING_URI", "http://mlflow:5000"),
        experiment_name="predictive-maintenance",
    )

    # Pipeline config
    pipeline_config = PipelineConfig(
        stream_batch_size=int(os.environ.get("STREAM_BATCH_SIZE", "200")),
        stream_dataset=os.environ.get("STREAM_DATASET", "FD001"),
        drift_n_windows=int(os.environ.get("DRIFT_N_WINDOWS", str(DRIFT_N_WINDOWS))),
        drift_alpha=float(os.environ.get("DRIFT_THRESHOLD", str(DRIFT_ALPHA))),
        rul_alert_threshold=int(
            os.environ.get("RUL_ALERT_THRESHOLD", str(RUL_ALERT_THRESHOLD))
        ),
        failure_prob_threshold=float(
            os.environ.get("FAILURE_PROB_THRESHOLD", str(FAILURE_PROBABILITY_THRESHOLD))
        ),
        max_model_versions=int(
            os.environ.get("MAX_MODEL_VERSIONS", str(MAX_MODEL_VERSIONS))
        ),
        optuna_n_trials=int(os.environ.get("OPTUNA_N_TRIALS", str(OPTUNA_N_TRIALS))),
    )

    return db_config, mlflow_config, pipeline_config
