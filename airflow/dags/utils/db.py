"""Layer 2 — Database service. Imports: types.py, config.py."""

from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from .config import load_config
from .types import ModelVersion


class DatabaseConnection:
    """SQLAlchemy database connection handler."""

    _engine: Engine | None = None
    _db_url: str | None = None

    def __init__(self, db_url: str) -> None:
        """Initialize database connection.

        Args:
            db_url: SQLAlchemy connection string.
        """
        self.db_url = db_url
        self._engine = None

    @classmethod
    def get_engine(cls, db_url: str | None = None) -> Engine:
        """Get or create SQLAlchemy engine.

        Args:
            db_url: Optional connection string. If provided, creates new engine.

        Returns:
            SQLAlchemy Engine instance.
        """
        if db_url:
            cls._db_url = db_url
            cls._engine = None

        if cls._engine is None:
            if cls._db_url is None:
                _, _, config = load_config()
                from airflow.dags.utils.config import load_config as load

                db_config, _, _ = load()
                cls._db_url = db_config.db_url

            cls._engine = create_engine(
                cls._db_url,
                pool_pre_ping=True,
                pool_size=5,
                max_overflow=10,
            )
        return cls._engine

    @classmethod
    def execute_query(
        cls, query: str, params: dict[str, Any] | None = None
    ) -> list[tuple[Any, ...]]:
        """Execute SELECT query and return results.

        Args:
            query: SQL SELECT query.
            params: Query parameters dict.

        Returns:
            List of result tuples.
        """
        engine = cls.get_engine()
        with engine.connect() as conn:
            result = conn.execute(text(query), params or {})
            return [tuple(row) for row in result]

    @classmethod
    def execute_insert_update(
        cls, query: str, params: dict[str, Any] | None = None
    ) -> int:
        """Execute INSERT/UPDATE/DELETE and return affected row count.

        Args:
            query: SQL DML query.
            params: Query parameters dict.

        Returns:
            Number of affected rows.
        """
        engine = cls.get_engine()
        with engine.begin() as conn:
            result = conn.execute(text(query), params or {})
            return result.rowcount or 0

    @classmethod
    def table_exists(cls, table_name: str) -> bool:
        """Check if table exists in database.

        Args:
            table_name: Name of table to check.

        Returns:
            True if table exists, False otherwise.
        """
        engine = cls.get_engine()
        with engine.connect() as conn:
            result = conn.execute(
                text(
                    "SELECT EXISTS("
                    "SELECT 1 FROM information_schema.tables "
                    "WHERE table_name = :table_name)"
                ),
                {"table_name": table_name},
            )
            return result.scalar() or False

    @classmethod
    def get_row_count(cls, table_name: str) -> int:
        """Get total row count for table.

        Args:
            table_name: Name of table.

        Returns:
            Row count.
        """
        engine = cls.get_engine()
        with engine.connect() as conn:
            result = conn.execute(text(f"SELECT COUNT(*) FROM {table_name}"))
            return result.scalar() or 0

    @classmethod
    def get_active_model_version(cls) -> ModelVersion | None:
        """Get currently active model version from database.

        Returns:
            ModelVersion if exists, None otherwise.
        """
        try:
            results = cls.execute_query(
                "SELECT version_tag, rul_pkl_path, failure_pkl_path, "
                "mae, rmse, r2, is_active FROM model_versions "
                "WHERE is_active = true ORDER BY trained_at DESC LIMIT 1"
            )
            if results:
                row = results[0]
                return ModelVersion(
                    version_tag=row[0],
                    rul_pkl_path=row[1],
                    failure_pkl_path=row[2],
                    mae=row[3],
                    rmse=row[4],
                    r2=row[5],
                    is_active=row[6],
                )
        except Exception:
            pass
        return None

    @classmethod
    def insert_model_version(
        cls,
        version_tag: str,
        rul_pkl_path: str,
        failure_pkl_path: str,
        mae: float,
        rmse: float,
        r2: float,
        trigger_reason: str = "MANUAL",
    ) -> None:
        """Insert new model version record.

        Args:
            version_tag: Version identifier (e.g., 'xgb-v1').
            rul_pkl_path: Path to RUL model pickle file.
            failure_pkl_path: Path to failure classifier pickle file.
            mae: Mean absolute error metric.
            rmse: Root mean squared error metric.
            r2: R-squared metric.
            trigger_reason: Reason for training (INITIAL, RETRAIN, MANUAL).
        """
        cls.execute_insert_update(
            "INSERT INTO model_versions ("
            "version_tag, rul_pkl_path, failure_pkl_path, mae, rmse, r2, "
            "is_active, trigger_reason, trained_at) "
            "VALUES (:version_tag, :rul_pkl_path, :failure_pkl_path, "
            ":mae, :rmse, :r2, true, :trigger_reason, now())",
            {
                "version_tag": version_tag,
                "rul_pkl_path": rul_pkl_path,
                "failure_pkl_path": failure_pkl_path,
                "mae": mae,
                "rmse": rmse,
                "r2": r2,
                "trigger_reason": trigger_reason,
            },
        )

    @classmethod
    def deactivate_all_models(cls) -> None:
        """Deactivate all model versions (before promoting new one)."""
        cls.execute_insert_update("UPDATE model_versions SET is_active = false")
