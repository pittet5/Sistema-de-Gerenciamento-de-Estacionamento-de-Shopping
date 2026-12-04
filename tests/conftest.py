import os
import pytest
from psycopg_pool import ConnectionPool
from psycopg.rows import dict_row


def _dsn():
    return "postgresql://{user}:{pwd}@{host}:{port}/{db}".format(
        user=os.getenv("PGUSER", "parking_user"),
        pwd=os.getenv("PGPASSWORD", "parking_pass"),
        host=os.getenv("PGHOST", "localhost"),
        port=os.getenv("PGPORT", "5432"),
        db=os.getenv("PGDATABASE", "parking_control"),
    )


@pytest.fixture(scope="session")
def pool():
    p = ConnectionPool(_dsn(), min_size=1, max_size=4, kwargs={"row_factory": dict_row})
    yield p
    p.close()


@pytest.fixture
def conn(pool):
    with pool.connection() as c:
        yield c


@pytest.fixture(autouse=True)
def set_tenant(conn):
    conn.execute("SET LOCAL app.current_tenant_id = '1'")
    yield
    conn.rollback()


@pytest.fixture
def tx(conn):
    with conn.transaction() as t:
        yield t