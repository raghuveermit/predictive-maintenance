"""Layer 2 — Structured logging functions. Imports: types.py only."""

import logging

try:
    from utils.types import AlertNotification
except ModuleNotFoundError:
    from airflow.dags.utils.types import AlertNotification  # noqa: F401


def get_logger(name: str) -> logging.Logger:
    """Get logger instance with stream handler.

    Args:
        name: Logger name (typically __name__).

    Returns:
        Configured logger instance.
    """
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        formatter = logging.Formatter(
            "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    return logger


def log_prediction(
    logger: logging.Logger,
    engine_id: int,
    rul: float,
    failure_prob: float,
    risk_level: str,
) -> None:
    """Log engine prediction.

    Args:
        logger: Logger instance.
        engine_id: Engine ID.
        rul: Predicted RUL in cycles.
        failure_prob: Failure probability (0-1).
        risk_level: Risk level string.
    """
    logger.info(
        f"Prediction [engine={engine_id}] RUL={rul:.1f} cycles, "
        f"failure_prob={failure_prob:.2%}, risk={risk_level}"
    )


def log_drift_detected(
    logger: logging.Logger,
    metric_name: str,
    metric_value: float,
    threshold: float,
) -> None:
    """Log drift detection event.

    Args:
        logger: Logger instance.
        metric_name: Name of drifted metric/feature.
        metric_value: Observed metric value.
        threshold: Detection threshold.
    """
    logger.warning(
        f"Drift detected in {metric_name}: {metric_value:.4f} "
        f"(threshold={threshold:.4f})"
    )


def log_alert(logger: logging.Logger, alert: AlertNotification) -> None:
    """Log alert notification.

    Args:
        logger: Logger instance.
        alert: Alert notification object.
    """
    level_map = {
        "INFO": logging.INFO,
        "WARNING": logging.WARNING,
        "CRITICAL": logging.CRITICAL,
    }
    log_level = level_map.get(alert.severity, logging.INFO)
    logger.log(
        log_level,
        f"[{alert.alert_type}] Engine {alert.engine_id}: {alert.message}",
    )


def log_model_training_start(
    logger: logging.Logger, model_version: str, n_trials: int
) -> None:
    """Log start of model training.

    Args:
        logger: Logger instance.
        model_version: Model version tag.
        n_trials: Number of Optuna trials.
    """
    logger.info(f"Starting training for model {model_version} with {n_trials} trials")


def log_model_training_end(
    logger: logging.Logger,
    model_version: str,
    mae: float,
    rmse: float,
    r2: float,
) -> None:
    """Log completion of model training.

    Args:
        logger: Logger instance.
        model_version: Model version tag.
        mae: Final MAE metric.
        rmse: Final RMSE metric.
        r2: Final R2 metric.
    """
    logger.info(
        f"Training complete for {model_version}: MAE={mae:.4f}, "
        f"RMSE={rmse:.4f}, R²={r2:.4f}"
    )


def log_data_quality_check(
    logger: logging.Logger,
    check_name: str,
    passed: bool,
    details: str = "",
) -> None:
    """Log data quality check result.

    Args:
        logger: Logger instance.
        check_name: Name of quality check.
        passed: Whether check passed.
        details: Additional details about check.
    """
    status = "PASS" if passed else "FAIL"
    msg = f"Data quality [{check_name}] {status}"
    if details:
        msg += f": {details}"
    level = logging.INFO if passed else logging.WARNING
    logger.log(level, msg)
