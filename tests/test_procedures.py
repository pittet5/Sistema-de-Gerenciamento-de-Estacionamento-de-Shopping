import pytest
from decimal import Decimal
from datetime import datetime, timedelta


def _setup_vehicle_and_spot(conn):
    cat = conn.execute("SELECT categoria_id FROM categoria_vaga WHERE descricao = 'Carro'").fetchone()
    vaga = conn.execute(
        "INSERT INTO vaga (tenant_id, categoria_id, codigo, setor, status) VALUES (1, %s, 'T001', 'Teste', 'LIVRE') RETURNING vaga_id",
        (cat["categoria_id"],),
    ).fetchone()
    cli = conn.execute(
        "INSERT INTO cliente (tenant_id, nome, documento) VALUES (1, 'Teste', '999999999') RETURNING cliente_id"
    ).fetchone()
    veic = conn.execute(
        "INSERT INTO veiculo (tenant_id, cliente_id, placa) VALUES (1, %s, 'TST1234') RETURNING veiculo_id",
        (cli["cliente_id"],),
    ).fetchone()
    op = conn.execute(
        "SELECT operador_id FROM operador WHERE identificacao_acesso = 'admin'"
    ).fetchone()
    return veic["veiculo_id"], vaga["vaga_id"], op["operador_id"]


def test_rn01_carencia_15_min_isento(conn):
    veic_id, vaga_id, op_id = _setup_vehicle_and_spot(conn)

    conn.execute("CALL registrar_entrada(%s, %s, %s)", (veic_id, vaga_id, op_id))
    conn.execute("CALL registrar_saida(%s, %s)", (veic_id, op_id))

    mov = conn.execute(
        "SELECT valor_cobrado, minutos_permanencia FROM movimentacao WHERE veiculo_id = %s AND saida IS NOT NULL",
        (veic_id,),
    ).fetchone()
    assert mov["minutos_permanencia"] <= 15
    assert mov["valor_cobrado"] == 0


def test_rn01_apos_carencia_cobra_primeira_hora(conn):
    veic_id, vaga_id, op_id = _setup_vehicle_and_spot(conn)

    conn.execute("CALL registrar_entrada(%s, %s, %s)", (veic_id, vaga_id, op_id))
    conn.execute(
        "UPDATE movimentacao SET entrada = entrada - INTERVAL '20 minutes' WHERE veiculo_id = %s",
        (veic_id,),
    )
    conn.execute("CALL registrar_saida(%s, %s)", (veic_id, op_id))

    mov = conn.execute(
        "SELECT valor_cobrado FROM movimentacao WHERE veiculo_id = %s AND saida IS NOT NULL",
        (veic_id,),
    ).fetchone()
    assert mov["valor_cobrado"] == Decimal("30.00")


def test_rn02_teto_diaria_12h(conn):
    veic_id, vaga_id, op_id = _setup_vehicle_and_spot(conn)

    conn.execute("CALL registrar_entrada(%s, %s, %s)", (veic_id, vaga_id, op_id))
    conn.execute(
        "UPDATE movimentacao SET entrada = entrada - INTERVAL '12 hours' WHERE veiculo_id = %s",
        (veic_id,),
    )
    conn.execute("CALL registrar_saida(%s, %s)", (veic_id, op_id))

    mov = conn.execute(
        "SELECT valor_cobrado FROM movimentacao WHERE veiculo_id = %s AND saida IS NOT NULL",
        (veic_id,),
    ).fetchone()
    assert mov["valor_cobrado"] == Decimal("98.00")


def test_rn02_teto_nao_ultrapassa_diaria(conn):
    veic_id, vaga_id, op_id = _setup_vehicle_and_spot(conn)

    conn.execute("CALL registrar_entrada(%s, %s, %s)", (veic_id, vaga_id, op_id))
    conn.execute(
        "UPDATE movimentacao SET entrada = entrada - INTERVAL '15 hours' WHERE veiculo_id = %s",
        (veic_id,),
    )
    conn.execute("CALL registrar_saida(%s, %s)", (veic_id, op_id))

    mov = conn.execute(
        "SELECT valor_cobrado FROM movimentacao WHERE veiculo_id = %s AND saida IS NOT NULL",
        (veic_id,),
    ).fetchone()
    assert mov["valor_cobrado"] == Decimal("98.00")


def test_rn03_vaga_unica_ocupada(conn):
    veic_id, vaga_id, op_id = _setup_vehicle_and_spot(conn)

    conn.execute("CALL registrar_entrada(%s, %s, %s)", (veic_id, vaga_id, op_id))

    cat = conn.execute("SELECT categoria_id FROM categoria_vaga WHERE descricao = 'Carro'").fetchone()
    cli = conn.execute(
        "INSERT INTO cliente (tenant_id, nome, documento) VALUES (1, 'Teste2', '888888888') RETURNING cliente_id"
    ).fetchone()
    veic2 = conn.execute(
        "INSERT INTO veiculo (tenant_id, cliente_id, placa) VALUES (1, %s, 'TST5678') RETURNING veiculo_id",
        (cli["cliente_id"],),
    ).fetchone()

    with pytest.raises(Exception):
        conn.execute("CALL registrar_entrada(%s, %s, %s)", (veic2["veiculo_id"], vaga_id, op_id))

    vaga_status = conn.execute("SELECT status FROM vaga WHERE vaga_id = %s", (vaga_id,)).fetchone()
    assert vaga_status["status"] == "OCUPADA"


def test_rn04_veiculo_unico_ativo(conn):
    veic_id, vaga_id, op_id = _setup_vehicle_and_spot(conn)

    conn.execute("CALL registrar_entrada(%s, %s, %s)", (veic_id, vaga_id, op_id))

    cat = conn.execute("SELECT categoria_id FROM categoria_vaga WHERE descricao = 'Carro'").fetchone()
    vaga2 = conn.execute(
        "INSERT INTO vaga (tenant_id, categoria_id, codigo, setor, status) VALUES (1, %s, 'T002', 'Teste', 'LIVRE') RETURNING vaga_id",
        (cat["categoria_id"],),
    ).fetchone()

    with pytest.raises(Exception):
        conn.execute("CALL registrar_entrada(%s, %s, %s)", (veic_id, vaga2["vaga_id"], op_id))

    ativas = conn.execute(
        "SELECT COUNT(*) FROM movimentacao WHERE veiculo_id = %s AND saida IS NULL", (veic_id,)
    ).fetchone()
    assert ativas["count"] == 1


def test_rn05_vaga_bloqueada_nao_pode_entrar(conn):
    cat = conn.execute("SELECT categoria_id FROM categoria_vaga WHERE descricao = 'Carro'").fetchone()
    vaga = conn.execute(
        "INSERT INTO vaga (tenant_id, categoria_id, codigo, setor, status) VALUES (1, %s, 'BLOQ1', 'Teste', 'BLOQUEADA') RETURNING vaga_id",
        (cat["categoria_id"],),
    ).fetchone()

    cli = conn.execute(
        "INSERT INTO cliente (tenant_id, nome, documento) VALUES (1, 'Teste3', '777777777') RETURNING cliente_id"
    ).fetchone()
    veic = conn.execute(
        "INSERT INTO veiculo (tenant_id, cliente_id, placa) VALUES (1, %s, 'BLOQ123') RETURNING veiculo_id",
        (cli["cliente_id"],),
    ).fetchone()
    op = conn.execute("SELECT operador_id FROM operador WHERE identificacao_acesso = 'admin'").fetchone()

    with pytest.raises(Exception):
        conn.execute("CALL registrar_entrada(%s, %s, %s)", (veic["veiculo_id"], vaga["vaga_id"], op["operador_id"]))

    vaga_status = conn.execute("SELECT status FROM vaga WHERE vaga_id = %s", (vaga["vaga_id"],)).fetchone()
    assert vaga_status["status"] == "BLOQUEADA"


def test_registrar_entrada_cria_movimentacao(conn):
    veic_id, vaga_id, op_id = _setup_vehicle_and_spot(conn)

    conn.execute("CALL registrar_entrada(%s, %s, %s)", (veic_id, vaga_id, op_id))

    mov = conn.execute(
        "SELECT * FROM movimentacao WHERE veiculo_id = %s AND saida IS NULL", (veic_id,)
    ).fetchone()
    assert mov is not None
    assert mov["entrada"] is not None
    assert mov["saida"] is None
    assert mov["valor_cobrado"] is None


def test_registrar_saida_preenche_valores(conn):
    veic_id, vaga_id, op_id = _setup_vehicle_and_spot(conn)

    conn.execute("CALL registrar_entrada(%s, %s, %s)", (veic_id, vaga_id, op_id))
    conn.execute(
        "UPDATE movimentacao SET entrada = entrada - INTERVAL '1 hour' WHERE veiculo_id = %s",
        (veic_id,),
    )
    conn.execute("CALL registrar_saida(%s, %s)", (veic_id, op_id))

    mov = conn.execute(
        "SELECT * FROM movimentacao WHERE veiculo_id = %s AND saida IS NOT NULL", (veic_id,)
    ).fetchone()
    assert mov["saida"] is not None
    assert mov["minutos_permanencia"] is not None
    assert mov["valor_cobrado"] is not None
    assert mov["valor_cobrado"] > 0


def test_registrar_saida_libera_vaga(conn):
    veic_id, vaga_id, op_id = _setup_vehicle_and_spot(conn)

    conn.execute("CALL registrar_entrada(%s, %s, %s)", (veic_id, vaga_id, op_id))
    vaga_before = conn.execute("SELECT status FROM vaga WHERE vaga_id = %s", (vaga_id,)).fetchone()
    assert vaga_before["status"] == "OCUPADA"

    conn.execute("CALL registrar_saida(%s, %s)", (veic_id, op_id))

    vaga_after = conn.execute("SELECT status FROM vaga WHERE vaga_id = %s", (vaga_id,)).fetchone()
    assert vaga_after["status"] == "LIVRE"


def test_registrar_saida_cria_registro_movimentacao_operador(conn):
    veic_id, vaga_id, op_id = _setup_vehicle_and_spot(conn)

    conn.execute("CALL registrar_entrada(%s, %s, %s)", (veic_id, vaga_id, op_id))
    conn.execute("CALL registrar_saida(%s, %s)", (veic_id, op_id))

    r = conn.execute(
        "SELECT papel FROM movimentacao_operador WHERE operador_id = %s", (op_id,)
    ).fetchall()
    papeis = {row["papel"] for row in r}
    assert "ENTRADA" in papeis
    assert "SAIDA" in papeis