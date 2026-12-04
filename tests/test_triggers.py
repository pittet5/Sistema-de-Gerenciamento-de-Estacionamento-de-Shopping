import pytest
from datetime import datetime, timedelta


def test_updated_at_trigger_cliente(conn):
    r = conn.execute(
        "INSERT INTO cliente (tenant_id, nome, documento) VALUES (1, 'Teste', '111111111') RETURNING cliente_id, criado_em, atualizado_em"
    ).fetchone()
    cid = r["cliente_id"]
    criado = r["criado_em"]
    atualizado = r["atualizado_em"]
    assert criado == atualizado

    conn.execute("UPDATE cliente SET nome = 'Teste Atualizado' WHERE cliente_id = %s", (cid,))
    r = conn.execute("SELECT atualizado_em FROM cliente WHERE cliente_id = %s", (cid,)).fetchone()
    assert r["atualizado_em"] > atualizado


def test_updated_at_trigger_veiculo(conn):
    cli = conn.execute(
        "INSERT INTO cliente (tenant_id, nome, documento) VALUES (1, 'Teste', '222222222') RETURNING cliente_id"
    ).fetchone()
    r = conn.execute(
        "INSERT INTO veiculo (tenant_id, cliente_id, placa) VALUES (1, %s, 'VEI1234') RETURNING veiculo_id, criado_em, atualizado_em",
        (cli["cliente_id"],),
    ).fetchone()
    vid = r["veiculo_id"]
    atualizado = r["atualizado_em"]

    conn.execute("UPDATE veiculo SET modelo = 'Novo' WHERE veiculo_id = %s", (vid,))
    r = conn.execute("SELECT atualizado_em FROM veiculo WHERE veiculo_id = %s", (vid,)).fetchone()
    assert r["atualizado_em"] > atualizado


def test_updated_at_trigger_categoria_vaga(conn):
    r = conn.execute(
        "INSERT INTO categoria_vaga (tenant_id, descricao, valor_primeira_hora, valor_fracao_30min) VALUES (1, 'Teste', 10, 2) RETURNING categoria_id, criado_em, atualizado_em"
    ).fetchone()
    cid = r["categoria_id"]
    atualizado = r["atualizado_em"]

    conn.execute("UPDATE categoria_vaga SET valor_primeira_hora = 15 WHERE categoria_id = %s", (cid,))
    r = conn.execute("SELECT atualizado_em FROM categoria_vaga WHERE categoria_id = %s", (cid,)).fetchone()
    assert r["atualizado_em"] > atualizado


def test_updated_at_trigger_vaga(conn):
    cat = conn.execute("SELECT categoria_id FROM categoria_vaga LIMIT 1").fetchone()
    r = conn.execute(
        "INSERT INTO vaga (tenant_id, categoria_id, codigo, setor) VALUES (1, %s, 'TRG1', 'Teste') RETURNING vaga_id, criado_em, atualizado_em",
        (cat["categoria_id"],),
    ).fetchone()
    vid = r["vaga_id"]
    atualizado = r["atualizado_em"]

    conn.execute("UPDATE vaga SET setor = 'Novo Setor' WHERE vaga_id = %s", (vid,))
    r = conn.execute("SELECT atualizado_em FROM vaga WHERE vaga_id = %s", (vid,)).fetchone()
    assert r["atualizado_em"] > atualizado


def test_updated_at_trigger_operador(conn):
    r = conn.execute(
        "INSERT INTO operador (tenant_id, nome, identificacao_acesso, senha_hash) VALUES (1, 'Teste', 'optest', 'hash') RETURNING operador_id, criado_em, atualizado_em"
    ).fetchone()
    oid = r["operador_id"]
    atualizado = r["atualizado_em"]

    conn.execute("UPDATE operador SET nome = 'Novo Nome' WHERE operador_id = %s", (oid,))
    r = conn.execute("SELECT atualizado_em FROM operador WHERE operador_id = %s", (oid,)).fetchone()
    assert r["atualizado_em"] > atualizado


def test_updated_at_trigger_movimentacao(conn):
    veic_id, vaga_id, op_id = _setup_mov(conn)
    r = conn.execute(
        "SELECT movimentacao_id, criado_em, atualizado_em FROM movimentacao WHERE veiculo_id = %s AND saida IS NULL",
        (veic_id,),
    ).fetchone()
    mid = r["movimentacao_id"]
    atualizado = r["atualizado_em"]

    conn.execute("UPDATE movimentacao SET minutos_permanencia = 60 WHERE movimentacao_id = %s", (mid,))
    r = conn.execute("SELECT atualizado_em FROM movimentacao WHERE movimentacao_id = %s", (mid,)).fetchone()
    assert r["atualizado_em"] > atualizado


def test_updated_at_trigger_pagamento(conn):
    veic_id, vaga_id, op_id = _setup_mov(conn)
    conn.execute("CALL registrar_saida(%s, %s)", (veic_id, op_id))

    r = conn.execute(
        "INSERT INTO pagamento (tenant_id, movimentacao_id, valor) VALUES (1, %s, 10) RETURNING pagamento_id, criado_em, atualizado_em",
        (veic_id,),
    ).fetchone()
    pid = r["pagamento_id"]
    atualizado = r["atualizado_em"]

    conn.execute("UPDATE pagamento SET metodo_pagamento = 'PIX' WHERE pagamento_id = %s", (pid,))
    r = conn.execute("SELECT atualizado_em FROM pagamento WHERE pagamento_id = %s", (pid,)).fetchone()
    assert r["atualizado_em"] > atualizado


def test_tenant_id_auto_set_on_insert(conn):
    r = conn.execute(
        "INSERT INTO cliente (nome, documento) VALUES ('Auto Tenant', '333333333') RETURNING cliente_id, tenant_id"
    ).fetchone()
    assert r["tenant_id"] == 1

    cli = conn.execute("SELECT cliente_id FROM cliente WHERE documento = '333333333'").fetchone()
    r = conn.execute(
        "INSERT INTO veiculo (cliente_id, placa) VALUES (%s, 'AUTO123') RETURNING veiculo_id, tenant_id",
        (cli["cliente_id"],),
    ).fetchone()
    assert r["tenant_id"] == 1

    cat = conn.execute("SELECT categoria_id FROM categoria_vaga LIMIT 1").fetchone()
    r = conn.execute(
        "INSERT INTO vaga (categoria_id, codigo) VALUES (%s, 'AUTO1') RETURNING vaga_id, tenant_id",
        (cat["categoria_id"],),
    ).fetchone()
    assert r["tenant_id"] == 1

    r = conn.execute(
        "INSERT INTO operador (nome, identificacao_acesso, senha_hash) VALUES ('Auto', 'autoop', 'hash') RETURNING operador_id, tenant_id"
    ).fetchone()
    assert r["tenant_id"] == 1


def test_soft_delete_operador(conn):
    r = conn.execute(
        "INSERT INTO operador (tenant_id, nome, identificacao_acesso, senha_hash) VALUES (1, 'Del', 'delop', 'hash') RETURNING operador_id"
    ).fetchone()
    oid = r["operador_id"]

    conn.execute("DELETE FROM operador WHERE operador_id = %s", (oid,))
    r = conn.execute("SELECT deleted_at FROM operador WHERE operador_id = %s", (oid,)).fetchone()
    assert r["deleted_at"] is not None

    r = conn.execute("SELECT * FROM operador WHERE operador_id = %s", (oid,)).fetchone()
    assert r is None


def test_soft_delete_pagamento(conn):
    veic_id, vaga_id, op_id = _setup_mov(conn)
    conn.execute("CALL registrar_saida(%s, %s)", (veic_id, op_id))

    r = conn.execute(
        "INSERT INTO pagamento (tenant_id, movimentacao_id, valor) VALUES (1, %s, 10) RETURNING pagamento_id",
        (veic_id,),
    ).fetchone()
    pid = r["pagamento_id"]

    conn.execute("DELETE FROM pagamento WHERE pagamento_id = %s", (pid,))
    r = conn.execute("SELECT deleted_at FROM pagamento WHERE pagamento_id = %s", (pid,)).fetchone()
    assert r["deleted_at"] is not None

    r = conn.execute("SELECT * FROM pagamento WHERE pagamento_id = %s", (pid,)).fetchone()
    assert r is None


def test_soft_delete_excluded_from_default_query(conn):
    r = conn.execute(
        "INSERT INTO operador (tenant_id, nome, identificacao_acesso, senha_hash) VALUES (1, 'Del2', 'delop2', 'hash') RETURNING operador_id"
    ).fetchone()
    oid = r["operador_id"]
    conn.execute("DELETE FROM operador WHERE operador_id = %s", (oid,))

    r = conn.execute("SELECT COUNT(*) FROM operador WHERE identificacao_acesso = 'delop2'").fetchone()
    assert r["count"] == 0


def test_admin_can_see_soft_deleted(conn):
    r = conn.execute(
        "INSERT INTO operador (tenant_id, nome, identificacao_acesso, senha_hash) VALUES (1, 'Del3', 'delop3', 'hash') RETURNING operador_id"
    ).fetchone()
    oid = r["operador_id"]
    conn.execute("DELETE FROM operador WHERE operador_id = %s", (oid,))

    conn.execute("SET LOCAL app.is_admin = 'true'")
    r = conn.execute("SELECT * FROM operador WHERE operador_id = %s", (oid,)).fetchone()
    assert r is not None
    assert r["deleted_at"] is not None


def test_audit_log_on_vaga_status_change(conn):
    cat = conn.execute("SELECT categoria_id FROM categoria_vaga LIMIT 1").fetchone()
    vaga = conn.execute(
        "INSERT INTO vaga (tenant_id, categoria_id, codigo, setor, status) VALUES (1, %s, 'AUD1', 'Teste', 'LIVRE') RETURNING vaga_id",
        (cat["categoria_id"],),
    ).fetchone()
    vid = vaga["vaga_id"]

    conn.execute("UPDATE vaga SET status = 'OCUPADA' WHERE vaga_id = %s", (vid,))
    conn.execute("UPDATE vaga SET status = 'BLOQUEADA' WHERE vaga_id = %s", (vid,))
    conn.execute("UPDATE vaga SET status = 'LIVRE' WHERE vaga_id = %s", (vid,))

    logs = conn.execute(
        "SELECT status_anterior, status_novo FROM log_auditoria_vaga WHERE vaga_id = %s ORDER BY data_alteracao",
        (vid,),
    ).fetchall()
    assert len(logs) == 3
    assert logs[0]["status_anterior"] == "LIVRE" and logs[0]["status_novo"] == "OCUPADA"
    assert logs[1]["status_anterior"] == "OCUPADA" and logs[1]["status_novo"] == "BLOQUEADA"
    assert logs[2]["status_anterior"] == "BLOQUEADA" and logs[2]["status_novo"] == "LIVRE"


def test_audit_log_has_operador_id(conn):
    cat = conn.execute("SELECT categoria_id FROM categoria_vaga LIMIT 1").fetchone()
    vaga = conn.execute(
        "INSERT INTO vaga (tenant_id, categoria_id, codigo, setor, status) VALUES (1, %s, 'AUD2', 'Teste', 'LIVRE') RETURNING vaga_id",
        (cat["categoria_id"],),
    ).fetchone()
    vid = vaga["vaga_id"]
    op = conn.execute("SELECT operador_id FROM operador WHERE identificacao_acesso = 'admin'").fetchone()

    conn.execute(
        "UPDATE vaga SET status = 'BLOQUEADA' WHERE vaga_id = %s", (vid,)
    )

    log = conn.execute(
        "SELECT operador_id FROM log_auditoria_vaga WHERE vaga_id = %s ORDER BY data_alteracao DESC LIMIT 1",
        (vid,),
    ).fetchone()
    assert log["operador_id"] == op["operador_id"]


def _setup_mov(conn):
    cat = conn.execute("SELECT categoria_id FROM categoria_vaga WHERE descricao = 'Carro'").fetchone()
    vaga = conn.execute(
        "INSERT INTO vaga (tenant_id, categoria_id, codigo, setor, status) VALUES (1, %s, 'TRGM1', 'Teste', 'LIVRE') RETURNING vaga_id",
        (cat["categoria_id"],),
    ).fetchone()
    cli = conn.execute(
        "INSERT INTO cliente (tenant_id, nome, documento) VALUES (1, 'Teste', '444444444') RETURNING cliente_id"
    ).fetchone()
    veic = conn.execute(
        "INSERT INTO veiculo (tenant_id, cliente_id, placa) VALUES (1, %s, 'TRG1234') RETURNING veiculo_id",
        (cli["cliente_id"],),
    ).fetchone()
    op = conn.execute("SELECT operador_id FROM operador WHERE identificacao_acesso = 'admin'").fetchone()
    return veic["veiculo_id"], vaga["vaga_id"], op["operador_id"]