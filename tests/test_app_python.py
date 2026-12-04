import pytest
from decimal import Decimal
from psycopg_pool import ConnectionPool
import os
import sys

sys.path.insert(0, "/app")

from estacionamento_app import (
    registrar_entrada,
    registrar_saida,
    listar_vagas_livres,
    relatorio_faturamento,
)


def _dsn():
    return "postgresql://{user}:{pwd}@{host}:{port}/{db}".format(
        user=os.getenv("PGUSER", "parking_user"),
        pwd=os.getenv("PGPASSWORD", "parking_pass"),
        host=os.getenv("PGHOST", "localhost"),
        port=os.getenv("PGPORT", "5432"),
        db=os.getenv("PGDATABASE", "parking_control"),
    )


@pytest.fixture(scope="session")
def app_pool():
    return ConnectionPool(_dsn(), min_size=1, max_size=4)


@pytest.fixture
def clean_state(app_pool):
    with app_pool.connection() as conn:
        conn.execute("SET LOCAL app.current_tenant_id = '1'")
        conn.execute("DELETE FROM movimentacao WHERE veiculo_id IN (SELECT veiculo_id FROM veiculo WHERE placa LIKE 'APP%')")
        conn.execute("DELETE FROM veiculo WHERE placa LIKE 'APP%'")
        conn.execute("DELETE FROM cliente WHERE documento LIKE 'APP%'")
        conn.execute("DELETE FROM vaga WHERE codigo LIKE 'APP%'")
        conn.execute("DELETE FROM pagamento WHERE movimentacao_id IN (SELECT movimentacao_id FROM movimentacao WHERE veiculo_id IN (SELECT veiculo_id FROM veiculo WHERE placa LIKE 'APP%'))")
        yield
        conn.execute("DELETE FROM movimentacao WHERE veiculo_id IN (SELECT veiculo_id FROM veiculo WHERE placa LIKE 'APP%')")
        conn.execute("DELETE FROM veiculo WHERE placa LIKE 'APP%'")
        conn.execute("DELETE FROM cliente WHERE documento LIKE 'APP%'")
        conn.execute("DELETE FROM vaga WHERE codigo LIKE 'APP%'")
        conn.execute("DELETE FROM pagamento WHERE movimentacao_id IN (SELECT movimentacao_id FROM movimentacao WHERE veiculo_id IN (SELECT veiculo_id FROM veiculo WHERE placa LIKE 'APP%'))")


def test_registrar_entrada_creates_active_movement(app_pool, clean_state):
    with app_pool.connection() as conn:
        conn.execute("SET LOCAL app.current_tenant_id = '1'")
        cat = conn.execute("SELECT categoria_id FROM categoria_vaga WHERE descricao = 'Carro'").fetchone()
        vaga = conn.execute(
            "INSERT INTO vaga (tenant_id, categoria_id, codigo, setor, status) VALUES (1, %s, 'APPV1', 'Teste', 'LIVRE') RETURNING vaga_id, codigo",
            (cat["categoria_id"],),
        ).fetchone()
        cli = conn.execute(
            "INSERT INTO cliente (tenant_id, nome, documento) VALUES (1, 'App Cliente', 'APP111111') RETURNING cliente_id"
        ).fetchone()
        conn.execute(
            "INSERT INTO veiculo (tenant_id, cliente_id, placa) VALUES (1, %s, 'APP1234') RETURNING veiculo_id",
            (cli["cliente_id"],),
        ).fetchone()
        op = conn.execute("SELECT operador_id FROM operador WHERE identificacao_acesso = 'admin'").fetchone()

    mov = registrar_entrada("APP1234", vaga["codigo"])
    assert mov is not None
    assert mov["placa"] == "APP1234"
    assert mov["vaga_codigo"] == vaga["codigo"]
    assert mov["saida"] is None
    assert mov["valor_cobrado"] is None
    assert isinstance(mov["minutos_decorridos"], int)

    with app_pool.connection() as conn:
        conn.execute("SET LOCAL app.current_tenant_id = '1'")
        vaga_status = conn.execute("SELECT status FROM vaga WHERE vaga_id = %s", (vaga["vaga_id"],)).fetchone()
        assert vaga_status["status"] == "OCUPADA"


def test_registrar_saida_calculates_value_rn01_rn02(app_pool, clean_state):
    with app_pool.connection() as conn:
        conn.execute("SET LOCAL app.current_tenant_id = '1'")
        cat = conn.execute("SELECT categoria_id FROM categoria_vaga WHERE descricao = 'Carro'").fetchone()
        vaga = conn.execute(
            "INSERT INTO vaga (tenant_id, categoria_id, codigo, setor, status) VALUES (1, %s, 'APPV2', 'Teste', 'LIVRE') RETURNING vaga_id, codigo",
            (cat["categoria_id"],),
        ).fetchone()
        cli = conn.execute(
            "INSERT INTO cliente (tenant_id, nome, documento) VALUES (1, 'App Cliente2', 'APP222222') RETURNING cliente_id"
        ).fetchone()
        conn.execute(
            "INSERT INTO veiculo (tenant_id, cliente_id, placa) VALUES (1, %s, 'APP5678') RETURNING veiculo_id",
            (cli["cliente_id"],),
        ).fetchone()
        op = conn.execute("SELECT operador_id FROM operador WHERE identificacao_acesso = 'admin'").fetchone()

    registrar_entrada("APP5678", vaga["codigo"])

    with app_pool.connection() as conn:
        conn.execute("SET LOCAL app.current_tenant_id = '1'")
        conn.execute(
            "UPDATE movimentacao SET entrada = entrada - INTERVAL '20 minutes' WHERE veiculo_id = (SELECT veiculo_id FROM veiculo WHERE placa = 'APP5678')"
        )

    mov = registrar_saida("APP5678")
    assert mov is not None
    assert mov["saida"] is not None
    assert mov["minutos_permanencia"] is not None
    assert mov["valor_cobrado"] is not None
    assert mov["valor_cobrado"] == Decimal("30.00")

    with app_pool.connection() as conn:
        conn.execute("SET LOCAL app.current_tenant_id = '1'")
        vaga_status = conn.execute("SELECT status FROM vaga WHERE vaga_id = %s", (vaga["vaga_id"],)).fetchone()
        assert vaga_status["status"] == "LIVRE"


def test_registrar_saida_teto_diaria_12h(app_pool, clean_state):
    with app_pool.connection() as conn:
        conn.execute("SET LOCAL app.current_tenant_id = '1'")
        cat = conn.execute("SELECT categoria_id FROM categoria_vaga WHERE descricao = 'Carro'").fetchone()
        vaga = conn.execute(
            "INSERT INTO vaga (tenant_id, categoria_id, codigo, setor, status) VALUES (1, %s, 'APPV3', 'Teste', 'LIVRE') RETURNING vaga_id, codigo",
            (cat["categoria_id"],),
        ).fetchone()
        cli = conn.execute(
            "INSERT INTO cliente (tenant_id, nome, documento) VALUES (1, 'App Cliente3', 'APP333333') RETURNING cliente_id"
        ).fetchone()
        conn.execute(
            "INSERT INTO veiculo (tenant_id, cliente_id, placa) VALUES (1, %s, 'APP9012') RETURNING veiculo_id",
            (cli["cliente_id"],),
        ).fetchone()
        op = conn.execute("SELECT operador_id FROM operador WHERE identificacao_acesso = 'admin'").fetchone()

    registrar_entrada("APP9012", vaga["codigo"])

    with app_pool.connection() as conn:
        conn.execute("SET LOCAL app.current_tenant_id = '1'")
        conn.execute(
            "UPDATE movimentacao SET entrada = entrada - INTERVAL '12 hours' WHERE veiculo_id = (SELECT veiculo_id FROM veiculo WHERE placa = 'APP9012')"
        )

    mov = registrar_saida("APP9012")
    assert mov["valor_cobrado"] == Decimal("98.00")


def test_registrar_saida_teto_not_exceeded(app_pool, clean_state):
    with app_pool.connection() as conn:
        conn.execute("SET LOCAL app.current_tenant_id = '1'")
        cat = conn.execute("SELECT categoria_id FROM categoria_vaga WHERE descricao = 'Carro'").fetchone()
        vaga = conn.execute(
            "INSERT INTO vaga (tenant_id, categoria_id, codigo, setor, status) VALUES (1, %s, 'APPV4', 'Teste', 'LIVRE') RETURNING vaga_id, codigo",
            (cat["categoria_id"],),
        ).fetchone()
        cli = conn.execute(
            "INSERT INTO cliente (tenant_id, nome, documento) VALUES (1, 'App Cliente4', 'APP444444') RETURNING cliente_id"
        ).fetchone()
        conn.execute(
            "INSERT INTO veiculo (tenant_id, cliente_id, placa) VALUES (1, %s, 'APP3456') RETURNING veiculo_id",
            (cli["cliente_id"],),
        ).fetchone()
        op = conn.execute("SELECT operador_id FROM operador WHERE identificacao_acesso = 'admin'").fetchone()

    registrar_entrada("APP3456", vaga["codigo"])

    with app_pool.connection() as conn:
        conn.execute("SET LOCAL app.current_tenant_id = '1'")
        conn.execute(
            "UPDATE movimentacao SET entrada = entrada - INTERVAL '15 hours' WHERE veiculo_id = (SELECT veiculo_id FROM veiculo WHERE placa = 'APP3456')"
        )

    mov = registrar_saida("APP3456")
    assert mov["valor_cobrado"] == Decimal("98.00")


def test_listar_vagas_livres_returns_free_spots(app_pool, clean_state):
    with app_pool.connection() as conn:
        conn.execute("SET LOCAL app.current_tenant_id = '1'")
        cat = conn.execute("SELECT categoria_id FROM categoria_vaga WHERE descricao = 'Carro'").fetchone()
        conn.execute(
            "INSERT INTO vaga (tenant_id, categoria_id, codigo, setor, status) VALUES (1, %s, 'APPL1', 'A', 'LIVRE')",
            (cat["categoria_id"],),
        )
        conn.execute(
            "INSERT INTO vaga (tenant_id, categoria_id, codigo, setor, status) VALUES (1, %s, 'APPL2', 'A', 'OCUPADA')",
            (cat["categoria_id"],),
        )
        conn.execute(
            "INSERT INTO vaga (tenant_id, categoria_id, codigo, setor, status) VALUES (1, %s, 'APPL3', 'B', 'BLOQUEADA')",
            (cat["categoria_id"],),
        )

    vagas = listar_vagas_livres()
    assert len(vagas) >= 1
    for v in vagas:
        assert v["status"] == "LIVRE"

    vagas_cat = listar_vagas_livres(cat["categoria_id"])
    for v in vagas_cat:
        assert v["categoria_id"] == cat["categoria_id"]


def test_relatorio_faturamento_aggregates(app_pool, clean_state):
    with app_pool.connection() as conn:
        conn.execute("SET LOCAL app.current_tenant_id = '1'")
        cat = conn.execute("SELECT categoria_id FROM categoria_vaga WHERE descricao = 'Carro'").fetchone()
        vaga = conn.execute(
            "INSERT INTO vaga (tenant_id, categoria_id, codigo, setor, status) VALUES (1, %s, 'APPR1', 'Teste', 'LIVRE') RETURNING vaga_id",
            (cat["categoria_id"],),
        ).fetchone()
        cli = conn.execute(
            "INSERT INTO cliente (tenant_id, nome, documento) VALUES (1, 'App Rel', 'APP555555') RETURNING cliente_id"
        ).fetchone()
        conn.execute(
            "INSERT INTO veiculo (tenant_id, cliente_id, placa) VALUES (1, %s, 'APP7890') RETURNING veiculo_id",
            (cli["cliente_id"],),
        ).fetchone()
        op = conn.execute("SELECT operador_id FROM operador WHERE identificacao_acesso = 'admin'").fetchone()

    registrar_entrada("APP7890", "APPR1")

    with app_pool.connection() as conn:
        conn.execute("SET LOCAL app.current_tenant_id = '1'")
        conn.execute(
            "UPDATE movimentacao SET entrada = entrada - INTERVAL '1 hour' WHERE veiculo_id = (SELECT veiculo_id FROM veiculo WHERE placa = 'APP7890')"
        )

    registrar_saida("APP7890")

    with app_pool.connection() as conn:
        conn.execute("SET LOCAL app.current_tenant_id = '1'")
        conn.execute(
            "INSERT INTO pagamento (tenant_id, movimentacao_id, valor) "
            "SELECT 1, movimentacao_id, valor_cobrado FROM movimentacao WHERE veiculo_id = (SELECT veiculo_id FROM veiculo WHERE placa = 'APP7890')"
        )

    from datetime import date, timedelta
    inicio = date.today() - timedelta(days=1)
    fim = date.today() + timedelta(days=1)

    rel = relatorio_faturamento(inicio, fim)
    assert rel["total"] >= Decimal("30.00")
    assert rel["qtd"] >= 1


def test_registrar_entrada_uses_savepoint_on_error(app_pool, clean_state):
    with app_pool.connection() as conn:
        conn.execute("SET LOCAL app.current_tenant_id = '1'")
        cat = conn.execute("SELECT categoria_id FROM categoria_vaga WHERE descricao = 'Carro'").fetchone()
        vaga = conn.execute(
            "INSERT INTO vaga (tenant_id, categoria_id, codigo, setor, status) VALUES (1, %s, 'APPSP1', 'Teste', 'LIVRE') RETURNING vaga_id, codigo",
            (cat["categoria_id"],),
        ).fetchone()
        cli = conn.execute(
            "INSERT INTO cliente (tenant_id, nome, documento) VALUES (1, 'App SP', 'APP666666') RETURNING cliente_id"
        ).fetchone()
        conn.execute(
            "INSERT INTO veiculo (tenant_id, cliente_id, placa) VALUES (1, %s, 'APP1111') RETURNING veiculo_id",
            (cli["cliente_id"],),
        ).fetchone()
        op = conn.execute("SELECT operador_id FROM operador WHERE identificacao_acesso = 'admin'").fetchone()

    registrar_entrada("APP1111", vaga["codigo"])

    with app_pool.connection() as conn:
        conn.execute("SET LOCAL app.current_tenant_id = '1'")
        vaga2 = conn.execute(
            "INSERT INTO vaga (tenant_id, categoria_id, codigo, setor, status) VALUES (1, %s, 'APPSP2', 'Teste', 'LIVRE') RETURNING vaga_id, codigo",
            (cat["categoria_id"],),
        ).fetchone()
        cli2 = conn.execute(
            "INSERT INTO cliente (tenant_id, nome, documento) VALUES (1, 'App SP2', 'APP777777') RETURNING cliente_id"
        ).fetchone()
        conn.execute(
            "INSERT INTO veiculo (tenant_id, cliente_id, placa) VALUES (1, %s, 'APP2222') RETURNING veiculo_id",
            (cli2["cliente_id"],),
        ).fetchone()

    with pytest.raises(Exception):
        registrar_entrada("APP2222", vaga["codigo"])

    with app_pool.connection() as conn:
        conn.execute("SET LOCAL app.current_tenant_id = '1'")
        vaga1_status = conn.execute("SELECT status FROM vaga WHERE vaga_id = %s", (vaga["vaga_id"],)).fetchone()
        assert vaga1_status["status"] == "OCUPADA"


def test_decimal_precision_in_calculations(app_pool, clean_state):
    with app_pool.connection() as conn:
        conn.execute("SET LOCAL app.current_tenant_id = '1'")
        cat = conn.execute("SELECT categoria_id, valor_primeira_hora, valor_fracao_30min FROM categoria_vaga WHERE descricao = 'Moto'").fetchone()
        vaga = conn.execute(
            "INSERT INTO vaga (tenant_id, categoria_id, codigo, setor, status) VALUES (1, %s, 'APPD1', 'Teste', 'LIVRE') RETURNING vaga_id",
            (cat["categoria_id"],),
        ).fetchone()
        cli = conn.execute(
            "INSERT INTO cliente (tenant_id, nome, documento) VALUES (1, 'App Dec', 'APP888888') RETURNING cliente_id"
        ).fetchone()
        conn.execute(
            "INSERT INTO veiculo (tenant_id, cliente_id, placa) VALUES (1, %s, 'APP9999') RETURNING veiculo_id",
            (cli["cliente_id"],),
        ).fetchone()
        op = conn.execute("SELECT operador_id FROM operador WHERE identificacao_acesso = 'admin'").fetchone()

    registrar_entrada("APP9999", "APPD1")

    with app_pool.connection() as conn:
        conn.execute("SET LOCAL app.current_tenant_id = '1'")
        conn.execute(
            "UPDATE movimentacao SET entrada = entrada - INTERVAL '90 minutes' WHERE veiculo_id = (SELECT veiculo_id FROM veiculo WHERE placa = 'APP9999')"
        )

    mov = registrar_saida("APP9999")
    assert isinstance(mov["valor_cobrado"], Decimal)
    assert mov["valor_cobrado"] == Decimal("22.00")