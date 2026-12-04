-- 03_consultas.sql
-- 10 Consultas Analíticas para Estacionamento de Shopping

SET app.current_tenant_id = '1';

-- Q01: Vagas livres por categoria e setor
SELECT
    cv.descricao AS categoria,
    v.setor,
    COUNT(*) AS vagas_livres
FROM vaga v
JOIN categoria_vaga cv ON cv.categoria_id = v.categoria_id
WHERE v.status = 'LIVRE'
  AND cv.ativo = TRUE
  AND v.tenant_id = current_setting('app.current_tenant_id')::BIGINT
GROUP BY cv.descricao, v.setor
ORDER BY cv.descricao, v.setor;

-- Q02: Movimentações ativas (veículo + vaga + tempo decorrido)
SELECT
    m.movimentacao_id,
    ve.placa,
    ve.modelo,
    v.codigo AS vaga_codigo,
    v.setor,
    cv.descricao AS categoria,
    m.entrada,
    EXTRACT(EPOCH FROM (NOW() - m.entrada)) / 60 AS minutos_decorridos
FROM movimentacao m
JOIN veiculo ve ON ve.veiculo_id = m.veiculo_id
JOIN vaga v ON v.vaga_id = m.vaga_id
JOIN categoria_vaga cv ON cv.categoria_id = v.categoria_id
WHERE m.saida IS NULL
  AND m.tenant_id = current_setting('app.current_tenant_id')::BIGINT
ORDER BY m.entrada;

-- Q03: Faturamento por período e categoria
SELECT
    cv.descricao AS categoria,
    DATE_TRUNC('day', p.data_pagamento) AS data,
    COUNT(*) AS qtd_pagamentos,
    SUM(p.valor) AS total_faturado
FROM pagamento p
JOIN movimentacao m ON m.movimentacao_id = p.movimentacao_id
JOIN vaga v ON v.vaga_id = m.vaga_id
JOIN categoria_vaga cv ON cv.categoria_id = v.categoria_id
WHERE p.deleted_at IS NULL
  AND p.data_pagamento >= DATE_TRUNC('month', CURRENT_DATE) - INTERVAL '3 months'
  AND p.tenant_id = current_setting('app.current_tenant_id')::BIGINT
GROUP BY cv.descricao, DATE_TRUNC('day', p.data_pagamento)
ORDER BY data DESC, cv.descricao;

-- Q04: Tempo médio de permanência por categoria
SELECT
    cv.descricao AS categoria,
    ROUND(AVG(EXTRACT(EPOCH FROM (m.saida - m.entrada)) / 60)::numeric, 2) AS tempo_medio_minutos,
    COUNT(*) AS total_saidas
FROM movimentacao m
JOIN vaga v ON v.vaga_id = m.vaga_id
JOIN categoria_vaga cv ON cv.categoria_id = v.categoria_id
WHERE m.saida IS NOT NULL
  AND m.entrada >= CURRENT_DATE - INTERVAL '30 days'
  AND m.tenant_id = current_setting('app.current_tenant_id')::BIGINT
GROUP BY cv.descricao
ORDER BY tempo_medio_minutos DESC;

-- Q05: Ocupação % por setor e hora (últimas 24h)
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
    SELECT
        v.setor,
        DATE_TRUNC('hour', m.entrada) AS hora,
        COUNT(DISTINCT m.vaga_id) AS vagas_ocupadas
    FROM movimentacao m
    JOIN vaga v ON v.vaga_id = m.vaga_id
    WHERE m.entrada >= NOW() - INTERVAL '24 hours'
      AND m.entrada <= NOW()
      AND m.tenant_id = current_setting('app.current_tenant_id')::BIGINT
    GROUP BY v.setor, DATE_TRUNC('hour', m.entrada)
)
SELECT
    h.hora,
    vs.setor,
    vs.total_vagas,
    COALESCE(oh.vagas_ocupadas, 0) AS vagas_ocupadas,
    ROUND(COALESCE(oh.vagas_ocupadas, 0)::numeric / vs.total_vagas * 100, 2) AS ocupacao_pct
FROM horas h
CROSS JOIN vagas_setor vs
LEFT JOIN ocupacao_hora oh ON oh.setor = vs.setor AND oh.hora = h.hora
ORDER BY h.hora DESC, vs.setor;

-- Q06: Vagas PCD disponíveis vs ocupadas
SELECT
    cv.descricao AS categoria,
    COUNT(*) FILTER (WHERE v.status = 'LIVRE') AS livres,
    COUNT(*) FILTER (WHERE v.status = 'OCUPADA') AS ocupadas,
    COUNT(*) FILTER (WHERE v.status = 'BLOQUEADA') AS bloqueadas,
    COUNT(*) AS total
FROM vaga v
JOIN categoria_vaga cv ON cv.categoria_id = v.categoria_id
WHERE cv.descricao ILIKE '%PCD%'
  AND v.tenant_id = current_setting('app.current_tenant_id')::BIGINT
GROUP BY cv.descricao;

-- Q07: Top 10 veículos por frequência (últimos 90 dias)
SELECT
    ve.placa,
    ve.modelo,
    c.nome AS cliente,
    COUNT(*) AS total_entradas,
    MAX(m.entrada) AS ultima_entrada
FROM movimentacao m
JOIN veiculo ve ON ve.veiculo_id = m.veiculo_id
JOIN cliente c ON c.cliente_id = ve.cliente_id
WHERE m.entrada >= CURRENT_DATE - INTERVAL '90 days'
  AND m.tenant_id = current_setting('app.current_tenant_id')::BIGINT
GROUP BY ve.placa, ve.modelo, c.nome
ORDER BY total_entradas DESC
LIMIT 10;

-- Q08: Receita por operador (últimos 30 dias)
SELECT
    o.nome AS operador,
    COUNT(DISTINCT mo.movimentacao_id) AS movimentacoes,
    SUM(p.valor) AS receita_total
FROM movimentacao_operador mo
JOIN operador o ON o.operador_id = mo.operador_id
JOIN pagamento p ON p.movimentacao_id = mo.movimentacao_id
WHERE p.deleted_at IS NULL
  AND p.data_pagamento >= CURRENT_DATE - INTERVAL '30 days'
  AND mo.tenant_id = current_setting('app.current_tenant_id')::BIGINT
GROUP BY o.nome
ORDER BY receita_total DESC NULLS LAST;

-- Q09: Alertas - veículos > 12h (diária) e vagas bloqueadas há mais de 1h
SELECT 'VEICULO_DIARIA' AS alerta_tipo,
       ve.placa,
       v.codigo AS vaga,
       m.entrada,
       EXTRACT(EPOCH FROM (NOW() - m.entrada)) / 3600 AS horas_permanencia
FROM movimentacao m
JOIN veiculo ve ON ve.veiculo_id = m.veiculo_id
JOIN vaga v ON v.vaga_id = m.vaga_id
WHERE m.saida IS NULL
  AND EXTRACT(EPOCH FROM (NOW() - m.entrada)) / 3600 > 12
  AND m.tenant_id = current_setting('app.current_tenant_id')::BIGINT

UNION ALL

SELECT 'VAGA_BLOQUEADA' AS alerta_tipo,
       NULL AS placa,
       v.codigo AS vaga,
       lav.data_alteracao AS entrada,
       EXTRACT(EPOCH FROM (NOW() - lav.data_alteracao)) / 3600 AS horas_bloqueada
FROM vaga v
JOIN log_auditoria_vaga lav ON lav.vaga_id = v.vaga_id
WHERE v.status = 'BLOQUEADA'
  AND lav.status_novo = 'BLOQUEADA'
  AND lav.data_alteracao = (
      SELECT MAX(data_alteracao)
      FROM log_auditoria_vaga
      WHERE vaga_id = v.vaga_id
  )
  AND EXTRACT(EPOCH FROM (NOW() - lav.data_alteracao)) / 3600 > 1
  AND v.tenant_id = current_setting('app.current_tenant_id')::BIGINT

ORDER BY alerta_tipo, horas_permanencia DESC NULLS LAST;

-- Q10: Histórico de status de uma vaga (auditoria completa)
SELECT
    v.codigo AS vaga,
    cv.descricao AS categoria,
    lav.status_anterior,
    lav.status_novo,
    lav.data_alteracao,
    o.nome AS operador
FROM log_auditoria_vaga lav
JOIN vaga v ON v.vaga_id = lav.vaga_id
JOIN categoria_vaga cv ON cv.categoria_id = v.categoria_id
LEFT JOIN operador o ON o.operador_id = lav.operador_id
WHERE lav.tenant_id = current_setting('app.current_tenant_id')::BIGINT
  AND v.codigo = 'A001'  -- parâmetro: código da vaga
ORDER BY lav.data_alteracao DESC
LIMIT 50;