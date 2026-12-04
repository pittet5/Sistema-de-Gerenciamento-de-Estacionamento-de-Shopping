import pytest


def test_tenant_seed(conn):
    r = conn.execute("SELECT tenant_id, nome, cnpj, ativo FROM tenant WHERE tenant_id = 1").fetchone()
    assert r is not None
    assert r["tenant_id"] == 1
    assert r["nome"] == "Shopping Default"
    assert r["cnpj"] == "00.000.000/0001-00"
    assert r["ativo"] is True


def test_categoria_vaga_seed(conn):
    r = conn.execute(
        "SELECT descricao, valor_primeira_hora, valor_fracao_30min, ativo FROM categoria_vaga ORDER BY categoria_id"
    ).fetchall()
    assert len(r) == 4
    cats = {row["descricao"]: row for row in r}
    assert cats["Carro"]["valor_primeira_hora"] == 30.00
    assert cats["Carro"]["valor_fracao_30min"] == 5.00
    assert cats["Moto"]["valor_primeira_hora"] == 12.00
    assert cats["Moto"]["valor_fracao_30min"] == 5.00
    assert cats["Carro PCD"]["valor_primeira_hora"] == 15.00
    assert cats["Moto PCD"]["valor_primeira_hora"] == 6.00
    for row in r:
        assert row["ativo"] is True


def test_operador_seed(conn):
    r = conn.execute(
        "SELECT operador_id, nome, identificacao_acesso, ativo FROM operador WHERE identificacao_acesso = 'admin'"
    ).fetchone()
    assert r is not None
    assert r["nome"] == "Administrador"
    assert r["identificacao_acesso"] == "admin"
    assert r["ativo"] is True
    assert r["senha_hash"].startswith("$2b$10$")


def test_fk_integrity_cliente_tenant(conn):
    r = conn.execute(
        """
        SELECT COUNT(*) AS broken
        FROM cliente c LEFT JOIN tenant t ON c.tenant_id = t.tenant_id
        WHERE t.tenant_id IS NULL
        """
    ).fetchone()
    assert r["broken"] == 0


def test_fk_integrity_veiculo_cliente(conn):
    r = conn.execute(
        """
        SELECT COUNT(*) AS broken
        FROM veiculo v LEFT JOIN cliente c ON v.cliente_id = c.cliente_id
        WHERE c.cliente_id IS NULL
        """
    ).fetchone()
    assert r["broken"] == 0


def test_fk_integrity_veiculo_tenant(conn):
    r = conn.execute(
        """
        SELECT COUNT(*) AS broken
        FROM veiculo v LEFT JOIN tenant t ON v.tenant_id = t.tenant_id
        WHERE t.tenant_id IS NULL
        """
    ).fetchone()
    assert r["broken"] == 0


def test_fk_integrity_vaga_categoria(conn):
    r = conn.execute(
        """
        SELECT COUNT(*) AS broken
        FROM vaga v LEFT JOIN categoria_vaga c ON v.categoria_id = c.categoria_id
        WHERE c.categoria_id IS NULL
        """
    ).fetchone()
    assert r["broken"] == 0


def test_fk_integrity_vaga_tenant(conn):
    r = conn.execute(
        """
        SELECT COUNT(*) AS broken
        FROM vaga v LEFT JOIN tenant t ON v.tenant_id = t.tenant_id
        WHERE t.tenant_id IS NULL
        """
    ).fetchone()
    assert r["broken"] == 0


def test_fk_integrity_movimentacao_veiculo(conn):
    r = conn.execute(
        """
        SELECT COUNT(*) AS broken
        FROM movimentacao m LEFT JOIN veiculo v ON m.veiculo_id = v.veiculo_id
        WHERE v.veiculo_id IS NULL
        """
    ).fetchone()
    assert r["broken"] == 0


def test_fk_integrity_movimentacao_vaga(conn):
    r = conn.execute(
        """
        SELECT COUNT(*) AS broken
        FROM movimentacao m LEFT JOIN vaga v ON m.vaga_id = v.vaga_id
        WHERE v.vaga_id IS NULL
        """
    ).fetchone()
    assert r["broken"] == 0


def test_fk_integrity_pagamento_movimentacao(conn):
    r = conn.execute(
        """
        SELECT COUNT(*) AS broken
        FROM pagamento p LEFT JOIN movimentacao m ON p.movimentacao_id = m.movimentacao_id
        WHERE m.movimentacao_id IS NULL
        """
    ).fetchone()
    assert r["broken"] == 0


def test_fk_integrity_log_auditoria_vaga(conn):
    r = conn.execute(
        """
        SELECT COUNT(*) AS broken
        FROM log_auditoria_vaga l LEFT JOIN vaga v ON l.vaga_id = v.vaga_id
        WHERE v.vaga_id IS NULL
        """
    ).fetchone()
    assert r["broken"] == 0


def test_unique_tenant_cnpj(conn):
    with pytest.raises(Exception):
        conn.execute(
            "INSERT INTO tenant (nome, cnpj) VALUES ('X', '00.000.000/0001-00')"
        )


def test_unique_cliente_documento_per_tenant(conn):
    conn.execute("INSERT INTO cliente (tenant_id, nome, documento) VALUES (1, 'A', '123')")
    with pytest.raises(Exception):
        conn.execute("INSERT INTO cliente (tenant_id, nome, documento) VALUES (1, 'B', '123')")
    conn.execute("INSERT INTO cliente (tenant_id, nome, documento) VALUES (2, 'C', '123')")


def test_unique_veiculo_placa_per_tenant(conn):
    conn.execute("INSERT INTO veiculo (tenant_id, cliente_id, placa) VALUES (1, 1, 'ABC1234')")
    with pytest.raises(Exception):
        conn.execute("INSERT INTO veiculo (tenant_id, cliente_id, placa) VALUES (1, 1, 'ABC1234')")
    conn.execute("INSERT INTO veiculo (tenant_id, cliente_id, placa) VALUES (2, 1, 'ABC1234')")


def test_unique_vaga_codigo_per_tenant(conn):
    cat = conn.execute("SELECT categoria_id FROM categoria_vaga LIMIT 1").fetchone()["categoria_id"]
    conn.execute("INSERT INTO vaga (tenant_id, categoria_id, codigo) VALUES (1, %s, 'A001')", (cat,))
    with pytest.raises(Exception):
        conn.execute("INSERT INTO vaga (tenant_id, categoria_id, codigo) VALUES (1, %s, 'A001')", (cat,))
    conn.execute("INSERT INTO vaga (tenant_id, categoria_id, codigo) VALUES (2, %s, 'A001')", (cat,))


def test_unique_operador_identificacao_per_tenant(conn):
    conn.execute("INSERT INTO operador (tenant_id, nome, identificacao_acesso, senha_hash) VALUES (1, 'X', 'op1', 'hash')")
    with pytest.raises(Exception):
        conn.execute("INSERT INTO operador (tenant_id, nome, identificacao_acesso, senha_hash) VALUES (1, 'Y', 'op1', 'hash')")
    conn.execute("INSERT INTO operador (tenant_id, nome, identificacao_acesso, senha_hash) VALUES (2, 'Z', 'op1', 'hash')")


def test_unique_pagamento_movimentacao(conn):
    with pytest.raises(Exception):
        conn.execute(
            "INSERT INTO pagamento (tenant_id, movimentacao_id, valor) VALUES (1, '00000000-0000-0000-0000-000000000000', 10)"
        )
        conn.execute(
            "INSERT INTO pagamento (tenant_id, movimentacao_id, valor) VALUES (1, '00000000-0000-0000-0000-000000000000', 20)"
        )


def test_default_values(conn):
    r = conn.execute("SELECT ativo FROM categoria_vaga WHERE categoria_id = 1").fetchone()
    assert r["ativo"] is True

    r = conn.execute("SELECT ativo FROM operador WHERE identificacao_acesso = 'admin'").fetchone()
    assert r["ativo"] is True

    r = conn.execute("SELECT status FROM vaga WHERE vaga_id = 1").fetchone()
    assert r["status"] == "LIVRE"