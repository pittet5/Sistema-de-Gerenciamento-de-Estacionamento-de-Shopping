"""Shared database connection pool for parking-control."""

from contextlib import contextmanager
from typing import Any, Generator

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from .config import settings


_pool: ConnectionPool | None = None


def get_pool() -> ConnectionPool:
    """Get or create the global connection pool."""
    global _pool
    if _pool is None:
        _pool = ConnectionPool(
            settings.dsn,
            min_size=settings.pool_min_size,
            max_size=settings.pool_max_size,
            kwargs={"row_factory": dict_row},
        )
    return _pool


def close_pool() -> None:
    """Close the global connection pool."""
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


@contextmanager
def tx() -> Generator[Connection, None, None]:
    """Transaction context manager with tenant context and SAVEPOINT support."""
    pool = get_pool()
    with pool.connection() as conn:
        conn.execute(f"SET LOCAL app.current_tenant_id = '{settings.tenant_id}'")
        with conn.transaction():
            yield conn


def execute_in_tx(sql: str, params: tuple = ()) -> Any:
    """Execute a single statement in a transaction and return result."""
    with tx() as conn:
        return conn.execute(sql, params)


def fetchone_in_tx(sql: str, params: tuple = ()) -> Any:
    """Execute and return first row."""
    with tx() as conn:
        return conn.execute(sql, params).fetchone()


def fetchall_in_tx(sql: str, params: tuple = ()) -> list:
    """Execute and return all rows."""
    with tx() as conn:
        return conn.execute(sql, params).fetchall()