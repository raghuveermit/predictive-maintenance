"""Layer 0 — Pure type definitions. No project imports allowed."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Literal

# Alert Labels

RiskLevel = Literal["CRITICAL", "HIGH", "MEDIUM", "LOW"]
AlertType = Literal[
    "RUL_CRITICAL",
    "HIGH_FAILURE_PROB",
    "DRIFT_DETECTED",
    "MODEL_UPDATED",
]
Severity = Literal["CRITICAL", "WARNING", "INFO"]
DriftType = Literal["DATA_DRIFT", "PREDICTION_DRIFT", "PERFORMANCE_DRIFT"]

# Enums


class AlertTypeEnum(StrEnum):
    RUL_CRITICAL = "RUL_CRITICAL"
    HIGH_FAILURE_PROB = "HIGH_FAILURE_PROB"
    DRIFT_DETECTED = "DRIFT_DETECTED"
    MODEL_UPDATED = "MODEL_UPDATED"


class RiskLevelEnum(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class DriftTypeEnum(StrEnum):
    DATA_DRIFT = "DATA_DRIFT"
    PREDICTION_DRIFT = "PREDICTION_DRIFT"
    PERFORMANCE_DRIFT = "PERFORMANCE_DRIFT"


class SeverityEnum(StrEnum):
    INFO = "INFO"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


# Constants

# LOW_VARIANCE_SENSORS will be excluded from FEATURE_SENSOR_IDS

SENSOR_INDEX_TO_NAME: dict[int, str] = {
    1: "T2",  # Total temperature at station 2
    2: "T24",  # Total temperature at station 2.4
    3: "T30",  # Total temperature at station 3
    4: "T50",  # Total temperature at station 5
    5: "P2",  # Pressure at station 2
    6: "P15",  # Pressure at station 15
    7: "P30",  # Pressure at station 30
    8: "Nf",  # Fan speed
    9: "Nc",  # Core speed
    10: "Ps30",  # Static pressure at station 30
    11: "phi",  # Bypasses ratio
    12: "NRf",  # Fan corrected speed
    13: "NRc",  # Core corrected speed
    14: "BPR",  # Bypass ratio
    15: "htBleed",  # Bleed enthalpy
    16: "W31",  # Splitter exit flow
    17: "W32",  # Bypass duct exit flow
    18: "farB",  # Fuel air ratio (drop - low variance)
    19: "epr",  # Engine pressure ratio (drop - low variance)
    20: "Nf_dmd",  # Fan speed demand (drop - constant)
    21: "PCNfR_dmd",  # Fan speed demand corrected (drop - constant)
}

# LOW_VARIANCE_SENSORS will be excluded from FEATURE_SENSOR_IDS
# Excludes: P2(1), T2(5), farB(18), epr(19), Nf_dmd(20), PCNfR_dmd(21)
LOW_VARIANCE_SENSORS: tuple[int, ...] = (1, 5, 18, 19, 20, 21)

ALL_SENSORS: tuple[int, ...] = tuple(range(1, 22))
SELECTED_SENSORS: tuple[int, ...] = tuple(
    s for s in ALL_SENSORS if s not in LOW_VARIANCE_SENSORS
)
# SELECTED_SENSORS: (2, 3, 4, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17)
# Maps to: T24, T30, T50, P15, P30, Nf, Nc, Ps30, phi, NRf, NRc, BPR, htBleed, W31, W32
FEATURE_SENSOR_IDS: tuple[str, ...] = tuple(
    SENSOR_INDEX_TO_NAME[s] for s in SELECTED_SENSORS
)

# RUL and failure configuration
RUL_MAX: int = 125
RUL_ALERT_THRESHOLD: int = 30
FAILURE_PROBABILITY_THRESHOLD: float = 0.7

# Drift detection
DRIFT_ALPHA: float = 0.05
DRIFT_N_WINDOWS: int = 3

# Model versioning
MAX_MODEL_VERSIONS: int = 5
OPTUNA_N_TRIALS: int = 30


# Dataclasses


@dataclass(frozen=True)
class Prediction:
    engine_id: int
    cycle: int
    rul_predicted: float
    failure_probability: float
    risk_level: RiskLevel
    model_version: str
    predicted_at: datetime


@dataclass(frozen=True)
class PredictionMetrics:
    mae: float
    rmse: float
    r2: float
    mean_absolute_percentage_error: float


@dataclass(frozen=True)
class AlertNotification:
    engine_id: int
    alert_type: AlertType
    severity: Severity
    message: str
    triggered_at: datetime


@dataclass(frozen=True)
class DriftResult:
    feature: str
    ks_statistic: float
    p_value: float
    is_drifted: bool
    drift_type: DriftType


@dataclass(frozen=True)
class ModelVersion:
    version_tag: str
    rul_pkl_path: str
    failure_pkl_path: str
    mae: float
    rmse: float
    r2: float
    is_active: bool
