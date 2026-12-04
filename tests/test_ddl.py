import pytest


TABLES = [
    "tenant",
    "cliente",
    "veiculo",
    "categoria_vaga",
    "vaga",
    "operador",
    "movimentacao",
    "movimentacao_operador",
    "pagamento",
    "log_auditoria_vaga",
    "log_auditoria_vaga_archive",
]


PARTITIONS = [
    "movimentacao_y2024",
    "movimentacao_y2025",
    "movimentacao_y2026",
]


@pytest.mark.parametrize("table", TABLES)
def test_table_exists(conn, table):
    r = conn.execute(
        "SELECT 1 FROM information_schema.tables WHERE table_name = %s", (table,)
    ).fetchone()
    assert r, f"Table {table} missing"


@pytest.mark.parametrize("partition", PARTITIONS)
def test_movimentacao_partitions_exist(conn, partition):
    r = conn.execute(
        "SELECT 1 FROM pg_class WHERE relname = %s", (partition,)
    ).fetchone()
    assert r, f"Partition {partition} missing"


def test_primary_keys(conn):
    r = conn.execute(
        """
        SELECT tc.table_name, kcu.column_name
        FROM information_schema.table_constraints tc
        JOIN information_schema.key_column_usage kcu
          ON tc.constraint_name = kcu.constraint_name
        WHERE tc.constraint_type = 'PRIMARY KEY'
          AND tc.table_schema = 'public'
        ORDER BY tc.table_name
        """
    ).fetchall()
    pk_map = {row["table_name"]: row["column_name"] for row in r}
    assert pk_map["tenant"] == "tenant_id"
    assert pk_map["cliente"] == "cliente_id"
    assert pk_map["veiculo"] == "veiculo_id"
    assert pk_map["categoria_vaga"] == "categoria_id"
    assert pk_map["vaga"] == "vaga_id"
    assert pk_map["operador"] == "operador_id"
    assert pk_map["movimentacao"] == "movimentacao_id"
    assert pk_map["pagamento"] == "pagamento_id"
    assert pk_map["log_auditoria_vaga"] == "log_id"
    assert pk_map["movimentacao_operador"] == ("movimentacao_id", "operador_id")


def test_unique_constraints(conn):
    r = conn.execute(
        """
        SELECT tc.table_name, kcu.column_name
        FROM information_schema.table_constraints tc
        JOIN information_schema.key_column_usage kcu
          ON tc.constraint_name = kcu.constraint_name
        WHERE tc.constraint_type = 'UNIQUE'
          AND tc.table_schema = 'public'
        ORDER BY tc.table_name
        """
    ).fetchall()
    uniques = {(row["table_name"], row["column_name"]) for row in r}
    assert ("tenant", "cnpj") in uniques
    assert ("cliente", "documento") in uniques
    assert ("veiculo", "placa") in uniques
    assert ("vaga", "codigo") in uniques
    assert ("operador", "identificacao_acesso") in uniques
    assert ("pagamento", "movimentacao_id") in uniques


def test_foreign_keys(conn):
    r = conn.execute(
        """
        SELECT tc.table_name, kcu.column_name, ccu.table_name AS ref_table
        FROM information_schema.table_constraints tc
        JOIN information_schema.key_column_usage kcu
          ON tc.constraint_name = kcu.constraint_name
        JOIN information_schema.constraint_column_usage ccu
          ON tc.constraint_name = ccu.constraint_name
        WHERE tc.constraint_type = 'FOREIGN KEY'
          AND tc.table_schema = 'public'
        ORDER BY tc.table_name
        """
    ).fetchall()
    fks = {(row["table_name"], row["column_name"], row["ref_table"]) for row in r}
    assert ("cliente", "tenant_id", "tenant") in fks
    assert ("veiculo", "tenant_id", "tenant") in fks
    assert ("veiculo", "cliente_id", "cliente") in fks
    assert ("categoria_vaga", "tenant_id", "tenant") in fks
    assert ("vaga", "tenant_id", "tenant") in fks
    assert ("vaga", "categoria_id", "categoria_vaga") in fks
    assert ("operador", "tenant_id", "tenant") in fks
    assert ("movimentacao", "tenant_id", "tenant") in fks
    assert ("movimentacao", "veiculo_id", "veiculo") in fks
    assert ("movimentacao", "vaga_id", "vaga") in fks
    assert ("movimentacao_operador", "movimentacao_id", "movimentacao") in fks
    assert ("movimentacao_operador", "operador_id", "operador") in fks
    assert ("movimentacao_operador", "tenant_id", "tenant") in fks
    assert ("pagamento", "tenant_id", "tenant") in fks
    assert ("pagamento", "movimentacao_id", "movimentacao") in fks
    assert ("log_auditoria_vaga", "tenant_id", "tenant") in fks
    assert ("log_auditoria_vaga", "vaga_id", "vaga") in fks
    assert ("log_auditoria_vaga", "operador_id", "operador") in fks


def test_rls_enabled(conn):
    r = conn.execute(
        "SELECT relname, relrowsecurity FROM pg_class WHERE relname IN %s",
        (tuple(TABLES),),
    ).fetchall()
    for row in r:
        assert row["relrowsecurity"], f"RLS not enabled on {row['relname']}"


def test_rls_policies(conn):
    r = conn.execute(
        "SELECT polname, polrelid::regclass AS table_name FROM pg_policy WHERE polrelid::regclass::text IN %s",
        (tuple(TABLES),),
    ).fetchall()
    tables_with_policy = {row["table_name"] for row in r}
    for t in TABLES:
        assert t in tables_with_policy, f"No RLS policy on {t}"


def test_enum_types(conn):
    r = conn.execute(
        "SELECT typname FROM pg_type WHERE typname IN ('status_vaga', 'papel_operacional')"
    ).fetchall()
    names = {row["typname"] for row in r}
    assert "status_vaga" in names
    assert "papel_operacional" in names


def test_status_vaga_values(conn):
    r = conn.execute(
        "SELECT enumlabel FROM pg_enum WHERE enumtypid = 'status_vaga'::regtype ORDER BY enumsortorder"
    ).fetchall()
    vals = [row["enumlabel"] for row in r]
    assert vals == ["LIVRE", "OCUPADA", "BLOQUEADA"]


def test_papel_operacional_values(conn):
    r = conn.execute(
        "SELECT enumlabel FROM pg_enum WHERE enumtypid = 'papel_operacional'::regtype ORDER BY enumsortorder"
    ).fetchall()
    vals = [row["enumlabel"] for row in r]
    assert vals == ["ENTRADA", "SAIDA"]


def test_partitioned_table(conn):
    r = conn.execute(
        "SELECT relname, relkind FROM pg_class WHERE relname = 'movimentacao'"
    ).fetchone()
    assert r["relkind"] == "p"


def test_partition_bounds(conn):
    r = conn.execute(
        """
        SELECT inhrelid::regclass AS partition, pg_get_expr(inhrel->0, inhrelid) AS bounds
        FROM pg_inherits
        WHERE inhparent = 'movimentacao'::regclass
        ORDER BY partition
        """
    ).fetchall()
    assert len(r) >= 3