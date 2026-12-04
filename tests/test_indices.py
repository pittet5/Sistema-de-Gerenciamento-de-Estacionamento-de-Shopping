import pytest


INDEXES = [
    ("idx_cliente_documento", "cliente", ["tenant_id", "documento"]),
    ("idx_veiculo_placa", "veiculo", ["tenant_id", "placa"]),
    ("idx_veiculo_cliente", "veiculo", ["cliente_id"]),
    ("idx_vaga_status", "vaga", ["tenant_id", "status"]),
    ("idx_vaga_categoria", "vaga", ["categoria_id"]),
    ("idx_movimentacao_veiculo_entrada", "movimentacao", ["tenant_id", "veiculo_id", "entrada"]),
    ("idx_movimentacao_vaga_entrada", "movimentacao", ["tenant_id", "vaga_id", "entrada"]),
    ("idx_movimentacao_ativa", "movimentacao", ["tenant_id", "veiculo_id"]),
    ("idx_pagamento_movimentacao", "pagamento", ["movimentacao_id"]),
    ("idx_log_auditoria_vaga_data", "log_auditoria_vaga", ["tenant_id", "vaga_id", "data_alteracao"]),
]


PARTITION_INDEXES = [
    ("idx_movimentacao_y2024_veiculo_entrada", "movimentacao_y2024", ["tenant_id", "veiculo_id", "entrada"]),
    ("idx_movimentacao_y2024_vaga_entrada", "movimentacao_y2024", ["tenant_id", "vaga_id", "entrada"]),
    ("idx_movimentacao_y2024_ativa", "movimentacao_y2024", ["tenant_id", "veiculo_id"]),
    ("idx_movimentacao_y2025_veiculo_entrada", "movimentacao_y2025", ["tenant_id", "veiculo_id", "entrada"]),
    ("idx_movimentacao_y2025_vaga_entrada", "movimentacao_y2025", ["tenant_id", "vaga_id", "entrada"]),
    ("idx_movimentacao_y2025_ativa", "movimentacao_y2025", ["tenant_id", "veiculo_id"]),
    ("idx_movimentacao_y2026_veiculo_entrada", "movimentacao_y2026", ["tenant_id", "veiculo_id", "entrada"]),
    ("idx_movimentacao_y2026_vaga_entrada", "movimentacao_y2026", ["tenant_id", "vaga_id", "entrada"]),
    ("idx_movimentacao_y2026_ativa", "movimentacao_y2026", ["tenant_id", "veiculo_id"]),
]


@pytest.mark.parametrize("index_name,table_name,columns", INDEXES)
def test_index_exists(conn, index_name, table_name, columns):
    r = conn.execute(
        """
        SELECT indexname, tablename, indexdef
        FROM pg_indexes
        WHERE indexname = %s AND tablename = %s
        """,
        (index_name, table_name),
    ).fetchone()
    assert r is not None, f"Index {index_name} on {table_name} not found"

    col_list = ", ".join(columns)
    assert col_list in r["indexdef"], f"Index {index_name} columns mismatch: {r['indexdef']}"


@pytest.mark.parametrize("index_name,table_name,columns", PARTITION_INDEXES)
def test_partition_index_exists(conn, index_name, table_name, columns):
    r = conn.execute(
        "SELECT 1 FROM pg_class WHERE relname = %s AND relkind = 'i'",
        (index_name,),
    ).fetchone()
    assert r is not None, f"Partition index {index_name} on {table_name} not found"


def test_idx_movimentacao_ativa_is_partial(conn):
    r = conn.execute(
        """
        SELECT indexdef FROM pg_indexes
        WHERE indexname = 'idx_movimentacao_ativa'
        """
    ).fetchone()
    assert r is not None
    assert "WHERE saida IS NULL" in r["indexdef"]


def test_partition_ativa_indexes_are_partial(conn):
    for year in [2024, 2025, 2026]:
        r = conn.execute(
            "SELECT indexdef FROM pg_indexes WHERE indexname = %s",
            (f"idx_movimentacao_y{year}_ativa",),
        ).fetchone()
        assert r is not None
        assert "WHERE saida IS NULL" in r["indexdef"]


def test_unique_indexes_on_pk_tables(conn):
    r = conn.execute(
        """
        SELECT indexname, tablename
        FROM pg_indexes
        WHERE indexdef ILIKE '%unique%' AND tablename IN
        ('tenant', 'cliente', 'veiculo', 'categoria_vaga', 'vaga', 'operador',
         'movimentacao', 'movimentacao_operador', 'pagamento', 'log_auditoria_vaga')
        """
    ).fetchall()
    idx_map = {row["tablename"]: row["indexname"] for row in r}

    assert "tenant_pkey" in idx_map.get("tenant", "")
    assert "cliente_pkey" in idx_map.get("cliente", "")
    assert "veiculo_pkey" in idx_map.get("veiculo", "")
    assert "categoria_vaga_pkey" in idx_map.get("categoria_vaga", "")
    assert "vaga_pkey" in idx_map.get("vaga", "")
    assert "operador_pkey" in idx_map.get("operador", "")
    assert "movimentacao_pkey" in idx_map.get("movimentacao", "")
    assert "movimentacao_operador_pkey" in idx_map.get("movimentacao_operador", "")
    assert "pagamento_pkey" in idx_map.get("pagamento", "")
    assert "log_auditoria_vaga_pkey" in idx_map.get("log_auditoria_vaga", "")


def test_archive_partition_indexes(conn):
    for year in [2024, 2025, 2026]:
        r = conn.execute(
            "SELECT 1 FROM pg_class WHERE relname = %s AND relkind = 'i'",
            (f"idx_log_auditoria_vaga_archive_y{year}_vaga_data",),
        ).fetchone()
        assert r is not None, f"Archive partition index for {year} missing"