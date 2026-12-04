"""Centralized configuration for parking-control."""

import os
from dataclasses import dataclass
from functools import lru_cache


@dataclass(frozen=True)
class Settings:
    # Database
    pg_host: str = os.getenv("PGHOST", "localhost")
    pg_port: int = int(os.getenv("PGPORT", "5432"))
    pg_database: str = os.getenv("PGDATABASE", "parking_control")
    pg_user: str = os.getenv("PGUSER", "parking_user")
    pg_password: str = os.getenv("PGPASSWORD", "parking_pass")

    # Pool
    pool_min_size: int = int(os.getenv("POOL_MIN_SIZE", "1"))
    pool_max_size: int = int(os.getenv("POOL_MAX_SIZE", "4"))

    # App
    tenant_id: str = os.getenv("APP_TENANT_ID", "1")
    default_operador: str = os.getenv("APP_DEFAULT_OPERADOR", "admin")

    @property
    def dsn(self) -> str:
        return (
            f"postgresql://{self.pg_user}:{self.pg_password}"
            f"@{self.pg_host}:{self.pg_port}/{self.pg_database}"
        )

    @property
    def database_url(self) -> str:
        """Flask-compatible DATABASE_URL."""
        return self.dsn


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


settings = get_settings()