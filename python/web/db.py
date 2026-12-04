"""Web database adapter using shared parking_control connection pool.

Provides the same API as the original db.py but uses the shared pool.
"""

from contextlib import contextmanager
from flask import current_app, g

from parking_control.config import settings
from parking_control.db import get_pool
from parking_control.errors import translate_db_error


def get_conn():
    """Get connection from shared pool for the current request."""
    if "db" not in g:
        pool = get_pool()
        g.db = pool.connection().__enter__()
        g.db.execute(f"SET LOCAL app.current_tenant_id = '{settings.tenant_id}'")
    return g.db


def close_conn(exc=None):
    """Close the request connection."""
    conn = g.pop("db", None)
    if conn is not None:
        try:
            conn.rollback()
        finally:
            conn.close()


def um(conn, sql, params=()):
    """Executa e devolve a primeira linha (ou None)."""
    return conn.execute(sql, params).fetchone()


def consultar(sql, params=()):
    conn = get_conn()
    try:
        return conn.execute(sql, params).fetchall()
    except Exception as exc:
        conn.rollback()
        raise translate_db_error(exc) from exc


def consultar_um(sql, params=()):
    linhas = consultar(sql, params)
    return linhas[0] if linhas else None


@contextmanager
def transacao():
    """Unidade de trabalho usando shared pool transaction."""
    conn = get_conn()
    try:
        yield conn
        conn.commit()
    except Exception as exc:
        conn.rollback()
        raise translate_db_error(exc) from exc