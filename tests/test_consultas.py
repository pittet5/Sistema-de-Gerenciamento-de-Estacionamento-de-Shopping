import pytest


Q01 = """
SELECT cv.descricao AS categoria, v.setor, COUNT(*) AS vagas_livres
FROM vaga v
JOIN categoria_vaga cv ON cv.categoria_id = v.categoria_id
WHERE v.status = 'LIVRE' AND cv.ativo = TRUE
  AND v.tenant_id = current_setting('app.current_tenant_id')::BIGINT
GROUP BY cv.descricao, v.setor
ORDER BY cv.descricao, v.setor
"""

Q02 = """
SELECT m.movimentacao_id, ve.placa, ve.modelo, v.codigo AS vaga_codigo,
       v.setor, cv.descricao AS categoria, m.entrada,
       EXTRACT(EPOCH FROM (NOW() - m.entrada)) / 60 AS minutos_decorridos
FROM movimentacao m
JOIN veiculo ve ON ve.veiculo_id = m.veiculo_id
JOIN vaga v ON v.vaga_id = m.vaga_id
JOIN categoria_vaga cv ON cv.categoria_id = v.categoria_id
WHERE m.saida IS NULL
  AND m.tenant_id = current_setting('app.current_tenant_id')::BIGINT
ORDER BY m.entrada
"""

Q03 = """
SELECT cv.descricao AS categoria, DATE_TRUNC('day', p.data_pagamento) AS data,
       COUNT(*) AS qtd_pagamentos, SUM(p.valor) AS total_faturado
FROM pagamento p
JOIN movimentacao m ON m.movimentacao_id = p.movimentacao_id
JOIN vaga v ON v.vaga_id = m.vaga_id
JOIN categoria_vaga cv ON cv.categoria_id = v.categoria_id
WHERE p.deleted_at IS NULL
  AND p.data_pagamento >= DATE_TRUNC('month', CURRENT_DATE) - INTERVAL '3 months'
  AND p.tenant_id = current_setting('app.current_tenant_id')::BIGINT
GROUP BY cv.descricao, DATE_TRUNC('day', p.data_pagamento)
ORDER BY data DESC, cv.descricao
"""

Q04 = """
SELECT cv.descricao AS categoria,
       ROUND(AVG(EXTRACT(EPOCH FROM (m.saida - m.entrada)) / 60)::numeric, 2) AS tempo_medio_minutos,
       COUNT(*) AS total_saidas
FROM movimentacao m
JOIN vaga v ON v.vaga_id = m.vaga_id
JOIN categoria_vaga cv ON cv.categoria_id = v.categoria_id
WHERE m.saida IS NOT NULL
  AND m.entrada >= CURRENT_DATE - INTERVAL '30 days'
  AND m.tenant_id = current_setting('app.current_tenant_id')::BIGINT
GROUP BY cv.descricao
ORDER BY tempo_medio_minutos DESC
"""

Q05 = """
WITH horas AS (
    SELECT generate_series(
        DATE_TRUNC('hour', NOW() - INTERVAL '24 hours'),
        DATE_TRUNC('hour', NOW()),
        INTERVAL '1 hour'
    ) AS hora
),
vagas_setor AS (
    SELECT setor, COUNT(*) AS total_vagas
    FROM vaga
    WHERE tenant_id = current_setting('app.current_tenant_id')::BIGINT
    GROUP BY setor
),
ocupacao_hora AS (
    SELECT v.setor, DATE_TRUNC('hour', m.entrada) AS hora, COUNT(DISTINCT m.vaga_id) AS vagas_ocupadas
    FROM movimentacao m
    JOIN vaga v ON v.vaga_id = m.vaga_id
    WHERE m.entrada >= NOW() - INTERVAL '24 hours'
      AND m.entrada <= NOW()
      AND m.tenant_id = current_setting('app.current_tenant_id')::BIGINT
    GROUP BY v.setor, DATE_TRUNC('hour', m.entrada)
)
SELECT h.hora, vs.setor, vs.total_vagas, COALESCE(oh.vagas_ocupadas, 0) AS vagas_ocupadas,
       ROUND(COALESCE(oh.vagas_ocupadas, 0)::numeric / vs.total_vagas * 100, 2) AS ocupacao_pct
FROM horas h
CROSS JOIN vagas_setor vs
LEFT JOIN ocupacao_hora oh ON oh.setor = vs.setor AND oh.hora = h.hora
ORDER BY h.hora DESC, vs.setor
"""

Q06 = """
SELECT cv.descricao AS categoria,
       COUNT(*) FILTER (WHERE v.status = 'LIVRE') AS livres,
       COUNT(*) FILTER (WHERE v.status = 'OCUPADA') AS ocupadas,
       COUNT(*) FILTER (WHERE v.status = 'BLOQUEADA') AS bloqueadas,
       COUNT(*) AS total
FROM vaga v
JOIN categoria_vaga cv ON cv.categoria_id = v.categoria_id
WHERE cv.descricao ILIKE '%PCD%'
  AND v.tenant_id = current_setting('app.current_tenant_id')::BIGINT
GROUP BY cv.descricao
"""

Q07 = """
SELECT ve.placa, ve.modelo, c.nome AS cliente, COUNT(*) AS total_entradas,
       MAX(m.entrada) AS ultima_entrada
FROM movimentacao m
JOIN veiculo ve ON ve.veiculo_id = m.veiculo_id
JOIN cliente c ON c.cliente_id = ve.cliente_id
WHERE m.entrada >= CURRENT_DATE - INTERVAL '90 days'
  AND m.tenant_id = current_setting('app.current_tenant_id')::BIGINT
GROUP BY ve.placa, ve.modelo, c.nome
ORDER BY total_entradas DESC
LIMIT 10
"""

Q08 = """
SELECT o.nome AS operador,
       COUNT(DISTINCT mo.movimentacao_id) AS movimentacoes,
       SUM(p.valor) AS receita_total
FROM movimentacao_operador mo
JOIN operador o ON o.operador_id = mo.operador_id
JOIN pagamento p ON p.movimentacao_id = mo.movimentacao_id
WHERE p.deleted_at IS NULL
  AND p.data_pagamento >= CURRENT_DATE - INTERVAL '30 days'
  AND mo.tenant_id = current_setting('app.current_tenant_id')::BIGINT
GROUP BY o.nome
ORDER BY receita_total DESC NULLS LAST
"""

Q09 = """
SELECT 'VEICULO_DIARIA' AS alerta_tipo, ve.placa, v.codigo AS vaga, m.entrada,
       EXTRACT(EPOCH FROM (NOW() - m.entrada)) / 3600 AS horas_permanencia
FROM movimentacao m
JOIN veiculo ve ON ve.veiculo_id = m.veiculo_id
JOIN vaga v ON v.vaga_id = m.vaga_id
WHERE m.saida IS NULL
  AND EXTRACT(EPOCH FROM (NOW() - m.entrada)) / 3600 > 12
  AND m.tenant_id = current_setting('app.current_tenant_id')::BIGINT

UNION ALL

SELECT 'VAGA_BLOQUEADA' AS alerta_tipo, NULL AS placa, v.codigo AS vaga, lav.data_alteracao AS entrada,
       EXTRACT(EPOCH FROM (NOW() - lav.data_alteracao)) / 3600 AS horas_bloqueada
FROM vaga v
JOIN log_auditoria_vaga lav ON lav.vaga_id = v.vaga_id
WHERE v.status = 'BLOQUEADA'
  AND lav.status_novo = 'BLOQUEADA'
  AND lav.data_alteracao = (
      SELECT MAX(data_alteracao) FROM log_auditoria_vaga WHERE vaga_id = v.vaga_id
  )
  AND EXTRACT(EPOCH FROM (NOW() - lav.data_alteracao)) / 3600 > 1
  AND v.tenant_id = current_setting('app.current_tenant_id')::BIGINT
ORDER BY alerta_tipo, horas_permanencia DESC NULLS LAST
"""

Q10 = """
SELECT v.codigo AS vaga, cv.descricao AS categoria, lav.status_anterior, lav.status_novo,
       lav.data_alteracao, o.nome AS operador
FROM log_auditoria_vaga lav
JOIN vaga v ON v.vaga_id = lav.vaga_id
JOIN categoria_vaga cv ON cv.categoria_id = v.categoria_id
LEFT JOIN operador o ON o.operador_id = lav.operador_id
WHERE lav.tenant_id = current_setting('app.current_tenant_id')::BIGINT
  AND v.codigo = 'A001'
ORDER BY lav.data_alteracao DESC
LIMIT 50
"""


QUERIES = [
    ("Q01", Q01, ["categoria", "setor", "vagas_livres"]),
    ("Q02", Q02, ["movimentacao_id", "placa", "modelo", "vaga_codigo", "setor", "categoria", "entrada", "minutos_decorridos"]),
    ("Q03", Q03, ["categoria", "data", "qtd_pagamentos", "total_faturado"]),
    ("Q04", Q04, ["categoria", "tempo_medio_minutos", "total_saidas"]),
    ("Q05", Q05, ["hora", "setor", "total_vagas", "vagas_ocupadas", "ocupacao_pct"]),
    ("Q06", Q06, ["categoria", "livres", "ocupadas", "bloqueadas", "total"]),
    ("Q07", Q07, ["placa", "modelo", "cliente", "total_entradas", "ultima_entrada"]),
    ("Q08", Q08, ["operador", "movimentacoes", "receita_total"]),
    ("Q09", Q09, ["alerta_tipo", "placa", "vaga", "entrada", "horas_permanencia"]),
    ("Q10", Q10, ["vaga", "categoria", "status_anterior", "status_novo", "data_alteracao", "operador"]),
]


@pytest.mark.parametrize("name,query,expected_cols", QUERIES)
def test_query_returns_expected_columns(conn, name, query, expected_cols):
    result = conn.execute(query).fetchall()
    assert result is not None
    if result:
        actual_cols = list(result[0].keys())
        for col in expected_cols:
            assert col in actual_cols, f"{name}: missing column {col}"


def test_q01_has_data_after_seed(conn):
    cat = conn.execute("SELECT categoria_id FROM categoria_vaga LIMIT 1").fetchone()
    conn.execute(
        "INSERT INTO vaga (tenant_id, categoria_id, codigo, setor, status) VALUES (1, %s, 'Q1A', 'A', 'LIVRE')",
        (cat["categoria_id"],),
    )
    result = conn.execute(Q01).fetchall()
    assert len(result) >= 1


def test_q02_shows_active_movements(conn):
    veic_id, vaga_id, op_id = _setup_mov(conn)
    conn.execute("CALL registrar_entrada(%s, %s, %s)", (veic_id, vaga_id, op_id))
    result = conn.execute(Q02).fetchall()
    assert len(result) >= 1
    assert result[0]["placa"] == "Q02TEST"


def test_q03_shows_faturamento(conn):
    veic_id, vaga_id, op_id = _setup_mov(conn)
    conn.execute("CALL registrar_entrada(%s, %s, %s)", (veic_id, vaga_id, op_id))
    conn.execute("UPDATE movimentacao SET entrada = entrada - INTERVAL '1 hour' WHERE veiculo_id = %s", (veic_id,))
    conn.execute("CALL registrar_saida(%s, %s)", (veic_id, op_id))
    result = conn.execute(Q03).fetchall()
    assert len(result) >= 1


def test_q04_calculates_avg_permanencia(conn):
    veic_id, vaga_id, op_id = _setup_mov(conn)
    conn.execute("CALL registrar_entrada(%s, %s, %s)", (veic_id, vaga_id, op_id))
    conn.execute("UPDATE movimentacao SET entrada = entrada - INTERVAL '2 hours' WHERE veiculo_id = %s", (veic_id,))
    conn.execute("CALL registrar_saida(%s, %s)", (veic_id, op_id))
    result = conn.execute(Q04).fetchall()
    assert len(result) >= 1


def test_q05_returns_24h_series(conn):
    result = conn.execute(Q05).fetchall()
    assert len(result) >= 24


def test_q06_pcd_categories(conn):
    result = conn.execute(Q06).fetchall()
    cats = {row["categoria"] for row in result}
    assert "Carro PCD" in cats or "Moto PCD" in cats


def test_q07_top_vehicles(conn):
    result = conn.execute(Q07).fetchall()
    assert len(result) <= 10


def test_q08_operator_revenue(conn):
    result = conn.execute(Q08).fetchall()
    if result:
        assert "operador" in result[0]


def test_q09_alerts_union(conn):
    result = conn.execute(Q09).fetchall()
    if result:
        tipos = {row["alerta_tipo"] for row in result}
        assert tipos.issubset({"VEICULO_DIARIA", "VAGA_BLOQUEADA"})


def test_q10_audit_history(conn):
    result = conn.execute(Q10).fetchall()
    if result:
        assert "status_anterior" in result[0]
        assert "status_novo" in result[0]


def _setup_mov(conn):
    cat = conn.execute("SELECT categoria_id FROM categoria_vaga WHERE descricao = 'Carro'").fetchone()
    vaga = conn.execute(
        "INSERT INTO vaga (tenant_id, categoria_id, codigo, setor, status) VALUES (1, %s, 'Q02V', 'Teste', 'LIVRE') RETURNING vaga_id",
        (cat["categoria_id"],),
    ).fetchone()
    cli = conn.execute(
        "INSERT INTO cliente (tenant_id, nome, documento) VALUES (1, 'Q02Cli', '555555555') RETURNING cliente_id"
    ).fetchone()
    veic = conn.execute(
        "INSERT INTO veiculo (tenant_id, cliente_id, placa) VALUES (1, %s, 'Q02TEST') RETURNING veiculo_id",
        (cli["cliente_id"],),
    ).fetchone()
    op = conn.execute("SELECT operador_id FROM operador WHERE identificacao_acesso = 'admin'").fetchone()
    return veic["veiculo_id"], vaga["vaga_id"], op["operador_id"]