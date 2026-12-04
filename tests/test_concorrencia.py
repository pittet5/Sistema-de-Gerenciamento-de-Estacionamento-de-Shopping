import threading
import time
import pytest
from psycopg_pool import ConnectionPool
import os


def _dsn():
    return "postgresql://{user}:{pwd}@{host}:{port}/{db}".format(
        user=os.getenv("PGUSER", "parking_user"),
        pwd=os.getenv("PGPASSWORD", "parking_pass"),
        host=os.getenv("PGHOST", "localhost"),
        port=os.getenv("PGPORT", "5432"),
        db=os.getenv("PGDATABASE", "parking_control"),
    )


def _setup_test_data(pool):
    with pool.connection() as conn:
        conn.execute("SET LOCAL app.current_tenant_id = '1'")
        cat = conn.execute("SELECT categoria_id FROM categoria_vaga WHERE descricao = 'Carro'").fetchone()
        vaga = conn.execute(
            "INSERT INTO vaga (tenant_id, categoria_id, codigo, setor, status) VALUES (1, %s, 'CONC1', 'Teste', 'LIVRE') RETURNING vaga_id",
            (cat["categoria_id"],),
        ).fetchone()
        cli = conn.execute(
            "INSERT INTO cliente (tenant_id, nome, documento) VALUES (1, 'Concorrencia', '999999999') RETURNING cliente_id"
        ).fetchone()
        veic = conn.execute(
            "INSERT INTO veiculo (tenant_id, cliente_id, placa) VALUES (1, %s, 'CONC1234') RETURNING veiculo_id",
            (cli["cliente_id"],),
        ).fetchone()
        op = conn.execute("SELECT operador_id FROM operador WHERE identificacao_acesso = 'admin'").fetchone()
        return veic["veiculo_id"], vaga["vaga_id"], op["operador_id"]


def test_concurrent_same_vaga_skip_locked(pool):
    veic_id, vaga_id, op_id = _setup_test_data(pool)

    results = {"success": 0, "errors": []}
    barrier = threading.Barrier(2)

    def try_enter(thread_veic_id):
        try:
            with pool.connection() as conn:
                conn.execute("SET LOCAL app.current_tenant_id = '1'")
                barrier.wait(timeout=5)
                conn.execute("CALL registrar_entrada(%s, %s, %s)", (thread_veic_id, vaga_id, op_id))
                results["success"] += 1
        except Exception as e:
            results["errors"].append(str(e))

    cli2 = pool.connection().execute(
        "INSERT INTO cliente (tenant_id, nome, documento) VALUES (1, 'Concorrencia2', '888888888') RETURNING cliente_id"
    ).fetchone()
    veic2 = pool.connection().execute(
        "INSERT INTO veiculo (tenant_id, cliente_id, placa) VALUES (1, %s, 'CONC5678') RETURNING veiculo_id",
        (cli2["cliente_id"],),
    ).fetchone()

    t1 = threading.Thread(target=try_enter, args=(veic_id,))
    t2 = threading.Thread(target=try_enter, args=(veic2["veiculo_id"],))

    t1.start()
    t2.start()
    t1.join(timeout=10)
    t2.join(timeout=10)

    assert results["success"] == 1
    assert len(results["errors"]) == 1
    assert "não está livre" in results["errors"][0].lower() or "disponível" in results["errors"][0].lower()

    with pool.connection() as conn:
        conn.execute("SET LOCAL app.current_tenant_id = '1'")
        vaga_status = conn.execute("SELECT status FROM vaga WHERE vaga_id = %s", (vaga_id,)).fetchone()
        assert vaga_status["status"] == "OCUPADA"


def test_concurrent_same_veiculo_unique_active(pool):
    veic_id, vaga_id, op_id = _setup_test_data(pool)

    cat = pool.connection().execute("SELECT categoria_id FROM categoria_vaga WHERE descricao = 'Carro'").fetchone()
    vaga2 = pool.connection().execute(
        "INSERT INTO vaga (tenant_id, categoria_id, codigo, setor, status) VALUES (1, %s, 'CONC2', 'Teste', 'LIVRE') RETURNING vaga_id",
        (cat["categoria_id"],),
    ).fetchone()

    results = {"success": 0, "errors": []}
    barrier = threading.Barrier(2)

    def try_enter_same_vehicle(thread_vaga_id):
        try:
            with pool.connection() as conn:
                conn.execute("SET LOCAL app.current_tenant_id = '1'")
                barrier.wait(timeout=5)
                conn.execute("CALL registrar_entrada(%s, %s, %s)", (veic_id, thread_vaga_id, op_id))
                results["success"] += 1
        except Exception as e:
            results["errors"].append(str(e))

    t1 = threading.Thread(target=try_enter_same_vehicle, args=(vaga_id,))
    t2 = threading.Thread(target=try_enter_same_vehicle, args=(vaga2["vaga_id"],))

    t1.start()
    t2.start()
    t1.join(timeout=10)
    t2.join(timeout=10)

    assert results["success"] == 1
    assert len(results["errors"]) == 1

    with pool.connection() as conn:
        conn.execute("SET LOCAL app.current_tenant_id = '1'")
        ativas = conn.execute(
            "SELECT COUNT(*) FROM movimentacao WHERE veiculo_id = %s AND saida IS NULL", (veic_id,)
        ).fetchone()
        assert ativas["count"] == 1


def test_concurrent_entrada_saida_same_vehicle(pool):
    veic_id, vaga_id, op_id = _setup_test_data(pool)

    with pool.connection() as conn:
        conn.execute("SET LOCAL app.current_tenant_id = '1'")
        conn.execute("CALL registrar_entrada(%s, %s, %s)", (veic_id, vaga_id, op_id))

    results = {"entrada_success": 0, "saida_success": 0, "errors": []}
    barrier = threading.Barrier(2)

    def try_entrada_again():
        try:
            with pool.connection() as conn:
                conn.execute("SET LOCAL app.current_tenant_id = '1'")
                barrier.wait(timeout=5)
                conn.execute("CALL registrar_entrada(%s, %s, %s)", (veic_id, vaga_id, op_id))
                results["entrada_success"] += 1
        except Exception as e:
            results["errors"].append(f"entrada: {e}")

    def try_saida():
        try:
            with pool.connection() as conn:
                conn.execute("SET LOCAL app.current_tenant_id = '1'")
                barrier.wait(timeout=5)
                conn.execute("CALL registrar_saida(%s, %s)", (veic_id, op_id))
                results["saida_success"] += 1
        except Exception as e:
            results["errors"].append(f"saida: {e}")

    t1 = threading.Thread(target=try_entrada_again)
    t2 = threading.Thread(target=try_saida)

    t1.start()
    t2.start()
    t1.join(timeout=10)
    t2.join(timeout=10)

    assert results["saida_success"] == 1
    assert results["entrada_success"] == 0

    with pool.connection() as conn:
        conn.execute("SET LOCAL app.current_tenant_id = '1'")
        vaga_status = conn.execute("SELECT status FROM vaga WHERE vaga_id = %s", (vaga_id,)).fetchone()
        assert vaga_status["status"] == "LIVRE"


def test_concurrent_status_change_blocked_vaga(pool):
    cat = pool.connection().execute("SELECT categoria_id FROM categoria_vaga WHERE descricao = 'Carro'").fetchone()
    vaga = pool.connection().execute(
        "INSERT INTO vaga (tenant_id, categoria_id, codigo, setor, status) VALUES (1, %s, 'CONC3', 'Teste', 'LIVRE') RETURNING vaga_id",
        (cat["categoria_id"],),
    ).fetchone()
    vid = vaga["vaga_id"]

    results = {"errors": []}
    barrier = threading.Barrier(2)

    def block_vaga():
        try:
            with pool.connection() as conn:
                conn.execute("SET LOCAL app.current_tenant_id = '1'")
                barrier.wait(timeout=5)
                conn.execute("UPDATE vaga SET status = 'BLOQUEADA' WHERE vaga_id = %s AND status = 'LIVRE'", (vid,))
        except Exception as e:
            results["errors"].append(f"block: {e}")

    def try_enter():
        try:
            cli = pool.connection().execute(
                "INSERT INTO cliente (tenant_id, nome, documento) VALUES (1, 'ConcBlock', '777777777') RETURNING cliente_id"
            ).fetchone()
            veic = pool.connection().execute(
                "INSERT INTO veiculo (tenant_id, cliente_id, placa) VALUES (1, %s, 'BLCK123') RETURNING veiculo_id",
                (cli["cliente_id"],),
            ).fetchone()
            op = pool.connection().execute("SELECT operador_id FROM operador WHERE identificacao_acesso = 'admin'").fetchone()

            with pool.connection() as conn:
                conn.execute("SET LOCAL app.current_tenant_id = '1'")
                barrier.wait(timeout=5)
                conn.execute("CALL registrar_entrada(%s, %s, %s)", (veic["veiculo_id"], vid, op["operador_id"]))
        except Exception as e:
            results["errors"].append(f"enter: {e}")

    t1 = threading.Thread(target=block_vaga)
    t2 = threading.Thread(target=try_enter)

    t1.start()
    t2.start()
    t1.join(timeout=10)
    t2.join(timeout=10)

    with pool.connection() as conn:
        conn.execute("SET LOCAL app.current_tenant_id = '1'")
        vaga_status = conn.execute("SELECT status FROM vaga WHERE vaga_id = %s", (vid,)).fetchone()
        assert vaga_status["status"] == "BLOQUEADA"

        mov_count = conn.execute(
            "SELECT COUNT(*) FROM movimentacao WHERE vaga_id = %s", (vid,)
        ).fetchone()
        assert mov_count["count"] == 0


def test_savepoint_isolation_on_error(pool):
    veic_id, vaga_id, op_id = _setup_test_data(pool)

    with pool.connection() as conn:
        conn.execute("SET LOCAL app.current_tenant_id = '1'")
        conn.execute("CALL registrar_entrada(%s, %s, %s)", (veic_id, vaga_id, op_id))

    cat = pool.connection().execute("SELECT categoria_id FROM categoria_vaga WHERE descricao = 'Carro'").fetchone()
    vaga2 = pool.connection().execute(
        "INSERT INTO vaga (tenant_id, categoria_id, codigo, setor, status) VALUES (1, %s, 'CONC4', 'Teste', 'LIVRE') RETURNING vaga_id",
        (cat["categoria_id"],),
    ).fetchone()

    cli2 = pool.connection().execute(
        "INSERT INTO cliente (tenant_id, nome, documento) VALUES (1, 'ConcSave', '666666666') RETURNING cliente_id"
    ).fetchone()
    veic2 = pool.connection().execute(
        "INSERT INTO veiculo (tenant_id, cliente_id, placa) VALUES (1, %s, 'SAVE123') RETURNING veiculo_id",
        (cli2["cliente_id"],),
    ).fetchone()

    with pool.connection() as conn:
        conn.execute("SET LOCAL app.current_tenant_id = '1'")
        with conn.transaction():
            conn.execute("SAVEPOINT sp1")
            try:
                conn.execute("CALL registrar_entrada(%s, %s, %s)", (veic2["veiculo_id"], vaga_id, op_id))
            except Exception:
                conn.execute("ROLLBACK TO SAVEPOINT sp1")
            conn.execute("CALL registrar_entrada(%s, %s, %s)", (veic2["veiculo_id"], vaga2["vaga_id"], op_id))

    with pool.connection() as conn:
        conn.execute("SET LOCAL app.current_tenant_id = '1'")
        vaga1_status = conn.execute("SELECT status FROM vaga WHERE vaga_id = %s", (vaga_id,)).fetchone()
        vaga2_status = conn.execute("SELECT status FROM vaga WHERE vaga_id = %s", (vaga2["vaga_id"],)).fetchone()
        assert vaga1_status["status"] == "OCUPADA"
        assert vaga2_status["status"] == "OCUPADA"

        movs = conn.execute(
            "SELECT vaga_id FROM movimentacao WHERE veiculo_id = %s AND saida IS NULL", (veic2["veiculo_id"],)
        ).fetchall()
        assert len(movs) == 1
        assert movs[0]["vaga_id"] == vaga2["vaga_id"]