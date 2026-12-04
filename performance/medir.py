#!/usr/bin/env python3
"""
Performance measurement script.
Runs 10 analytical queries ×100 iterations, captures EXPLAIN ANALYZE before/after indexes.
Outputs CSV and JSON with timing statistics.
"""

import os
import sys
import time
import json
import csv
import statistics
from datetime import datetime
from contextlib import contextmanager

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


_pool = None


def get_pool():
    global _pool
    if _pool is None:
        _pool = ConnectionPool(_dsn(), min_size=1, max_size=2, kwargs={"row_factory": dict_row})
    return _pool


@contextmanager
def conn_ctx():
    pool = get_pool()
    with pool.connection() as conn:
        conn.execute("SET LOCAL app.current_tenant_id = '1'")
        yield conn


QUERIES = {
    "Q01_vagas_livres": """
        SELECT cv.descricao AS categoria, v.setor, COUNT(*) AS vagas_livres
        FROM vaga v
        JOIN categoria_vaga cv ON cv.categoria_id = v.categoria_id
        WHERE v.status = 'LIVRE' AND cv.ativo = TRUE
          AND v.tenant_id = current_setting('app.current_tenant_id')::BIGINT
        GROUP BY cv.descricao, v.setor
        ORDER BY cv.descricao, v.setor
    """,
    "Q02_movimentacoes_ativas": """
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
    """,
    "Q03_faturamento_periodo": """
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
    """,
    "Q04_tempo_medio_permanencia": """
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
    """,
    "Q05_ocupacao_setor_hora": """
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
    """,
    "Q06_vagas_pcd": """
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
    """,
    "Q07_top_veiculos": """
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
    """,
    "Q08_receita_operador": """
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
    """,
    "Q09_alertas": """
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
    """,
    "Q10_auditoria_vaga": """
        SELECT v.codigo AS vaga, cv.descricao AS categoria, lav.status_anterior, lav.status_novo,
               lav.data_alteracao, o.nome AS operador
        FROM log_auditoria_vaga lav
        JOIN vaga v ON v.vaga_id = lav.vaga_id
        JOIN categoria_vaga cv ON cv.categoria_id = v.categoria_id
        LEFT JOIN operador o ON o.operador_id = lav.operador_id
        WHERE lav.tenant_id = current_setting('app.current_tenant_id')::BIGINT
          AND v.codigo = 'PERF-C0001'
        ORDER BY lav.data_alteracao DESC
        LIMIT 50
    """,
}


def run_query(conn, query, iterations=100):
    """Run query multiple times, return list of execution times in ms."""
    times = []
    for _ in range(iterations):
        start = time.perf_counter()
        conn.execute(query).fetchall()
        end = time.perf_counter()
        times.append((end - start) * 1000)
    return times


def explain_analyze(conn, query):
    """Run EXPLAIN ANALYZE and return plan."""
    result = conn.execute(f"EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) {query}").fetchone()
    return result[0] if result else None


def stats(times):
    """Calculate statistics from timing list."""
    return {
        "min": round(min(times), 2),
        "max": round(max(times), 2),
        "mean": round(statistics.mean(times), 2),
        "median": round(statistics.median(times), 2),
        "stdev": round(statistics.stdev(times), 2) if len(times) > 1 else 0,
        "p95": round(sorted(times)[int(len(times) * 0.95)], 2),
        "p99": round(sorted(times)[int(len(times) * 0.99)], 2),
    }


def main():
    iterations = int(os.getenv("PERF_ITERATIONS", "100"))
    output_csv = os.getenv("PERF_OUTPUT_CSV", "performance_results.csv")
    output_json = os.getenv("PERF_OUTPUT_JSON", "performance_results.json")

    print(f"Running {len(QUERIES)} queries × {iterations} iterations...")
    print(f"Started at: {datetime.now().isoformat()}")

    results = {}
    all_rows = []

    with conn_ctx() as conn:
        for name, query in QUERIES.items():
            print(f"\n--- {name} ---")

            # EXPLAIN ANALYZE once
            plan = explain_analyze(conn, query)
            if plan:
                exec_time = plan[0]["Execution Time"]
                plan_rows = plan[0]["Plan"]["Actual Total Rows"]
                print(f"  EXPLAIN ANALYZE: {exec_time:.2f} ms, {plan_rows} rows")
            else:
                exec_time = None
                plan_rows = None

            # Warmup
            for _ in range(5):
                conn.execute(query).fetchall()

            # Benchmark
            times = run_query(conn, query, iterations)
            s = stats(times)

            print(f"  Min: {s['min']}ms  Max: {s['max']}ms  Mean: {s['mean']}ms  Median: {s['median']}ms  P95: {s['p95']}ms  P99: {s['p99']}ms")

            results[name] = {
                "explain_analyze_ms": round(exec_time, 2) if exec_time else None,
                "plan_rows": plan_rows,
                "iterations": iterations,
                "stats": s,
                "raw_times": times,
            }

            all_rows.append({
                "query": name,
                "explain_ms": exec_time,
                "plan_rows": plan_rows,
                "iterations": iterations,
                "min_ms": s["min"],
                "max_ms": s["max"],
                "mean_ms": s["mean"],
                "median_ms": s["median"],
                "stdev_ms": s["stdev"],
                "p95_ms": s["p95"],
                "p99_ms": s["p99"],
            })

    # Save CSV
    with open(output_csv, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=all_rows[0].keys())
        writer.writeheader()
        writer.writerows(all_rows)
    print(f"\nCSV saved to {output_csv}")

    # Save JSON
    with open(output_json, "w") as f:
        json.dump({
            "timestamp": datetime.now().isoformat(),
            "iterations": iterations,
            "queries": results,
        }, f, indent=2)
    print(f"JSON saved to {output_json}")

    # Summary
    print("\n=== SUMMARY ===")
    for r in all_rows:
        print(f"{r['query']:30s}  mean={r['mean_ms']:7.2f}ms  median={r['median_ms']:7.2f}ms  p95={r['p95_ms']:7.2f}ms")


if __name__ == "__main__":
    main()