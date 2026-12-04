#!/usr/bin/env python3
"""
Mutation testing script for PostgreSQL procedures.
Injects defects into procedures, re-runs tests, reports killed/survived mutants.
"""

import os
import sys
import subprocess
import tempfile
import time
from dataclasses import dataclass
from typing import List, Dict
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


@dataclass
class Mutant:
    name: str
    description: str
    defect_sql: str
    revert_sql: str
    target_test: str
    killed: bool = False
    error: str = ""


MUTANTS = [
    Mutant(
        name="rn01_carencia_removed",
        description="Remove carência 15min - always charge",
        defect_sql="""
            CREATE OR REPLACE FUNCTION calcular_valor_cobrado(
                p_minutos INTEGER, p_primeira_hora NUMERIC, p_fracao_30min NUMERIC
            ) RETURNS NUMERIC LANGUAGE plpgsql AS $$
            BEGIN
                IF p_minutos <= 60 THEN
                    RETURN p_primeira_hora;
                ELSE
                    RETURN p_primeira_hora + CEIL((p_minutos - 60) / 30.0) * p_fracao_30min;
                END IF;
            END $$;
        """,
        revert_sql="""
            CREATE OR REPLACE FUNCTION calcular_valor_cobrado(
                p_minutos INTEGER, p_primeira_hora NUMERIC, p_fracao_30min NUMERIC
            ) RETURNS NUMERIC LANGUAGE plpgsql AS $$
            BEGIN
                IF p_minutos <= 15 THEN
                    RETURN 0;
                ELSIF p_minutos <= 60 THEN
                    RETURN p_primeira_hora;
                ELSE
                    RETURN p_primeira_hora + CEIL((p_minutos - 60) / 30.0) * p_fracao_30min;
                END IF;
            END $$;
        """,
        target_test="test_rn01_carencia_15_min_isento",
    ),
    Mutant(
        name="rn02_teto_removed",
        description="Remove teto diária 12h - charges unlimited",
        defect_sql="""
            CREATE OR REPLACE FUNCTION calcular_valor_cobrado(
                p_minutos INTEGER, p_primeira_hora NUMERIC, p_fracao_30min NUMERIC
            ) RETURNS NUMERIC LANGUAGE plpgsql AS $$
            BEGIN
                IF p_minutos <= 15 THEN
                    RETURN 0;
                ELSIF p_minutos <= 60 THEN
                    RETURN p_primeira_hora;
                ELSE
                    RETURN p_primeira_hora + CEIL((p_minutos - 60) / 30.0) * p_fracao_30min;
                END IF;
            END $$;
        """,
        revert_sql="""
            CREATE OR REPLACE FUNCTION calcular_valor_cobrado(
                p_minutos INTEGER, p_primeira_hora NUMERIC, p_fracao_30min NUMERIC
            ) RETURNS NUMERIC LANGUAGE plpgsql AS $$
            BEGIN
                IF p_minutos <= 15 THEN
                    RETURN 0;
                ELSIF p_minutos <= 60 THEN
                    RETURN p_primeira_hora;
                ELSE
                    RETURN LEAST(
                        p_primeira_hora + CEIL((p_minutos - 60) / 30.0) * p_fracao_30min,
                        98.00
                    );
                END IF;
            END $$;
        """,
        target_test="test_rn02_teto_diaria_12h",
    ),
    Mutant(
        name="rn03_vaga_unica_removed",
        description="Remove vaga única constraint - allow double occupancy",
        defect_sql="ALTER TABLE movimentacao DROP CONSTRAINT IF EXISTS uq_vaga_ativa;",
        revert_sql="""
            CREATE UNIQUE INDEX uq_vaga_ativa ON movimentacao (vaga_id) WHERE saida IS NULL;
        """,
        target_test="test_rn03_vaga_unica_ocupada",
    ),
    Mutant(
        name="rn04_veiculo_unico_removed",
        description="Remove veículo único constraint - allow same vehicle twice",
        defect_sql="ALTER TABLE movimentacao DROP CONSTRAINT IF EXISTS uq_veiculo_ativo;",
        revert_sql="""
            CREATE UNIQUE INDEX uq_veiculo_ativo ON movimentacao (veiculo_id) WHERE saida IS NULL;
        """,
        target_test="test_rn04_veiculo_unico_ativo",
    ),
    Mutant(
        name="rn05_bloqueada_removed",
        description="Remove bloqueada trigger - allow entry into blocked spot",
        defect_sql="""
            DROP TRIGGER IF EXISTS trigger_vaga_bloqueada_check ON vaga;
        """,
        revert_sql="""
            CREATE OR REPLACE FUNCTION check_vaga_bloqueada()
            RETURNS TRIGGER LANGUAGE plpgsql AS $$
            BEGIN
                IF NEW.status = 'OCUPADA' THEN
                    IF OLD.status = 'BLOQUEADA' THEN
                        RAISE EXCEPTION 'Não é possível ocupar uma vaga bloqueada';
                    END IF;
                END IF;
                RETURN NEW;
            END $$;
            CREATE TRIGGER trigger_vaga_bloqueada_check
            BEFORE UPDATE ON vaga
            FOR EACH ROW EXECUTE FUNCTION check_vaga_bloqueada();
        """,
        target_test="test_rn05_vaga_bloqueada_nao_pode_entrar",
    ),
    Mutant(
        name="proc_registrar_entrada_broken",
        description="Break registrar_entrada - don't check vehicle active movement",
        defect_sql="""
            CREATE OR REPLACE PROCEDURE registrar_entrada(
                p_veiculo_id INTEGER, p_vaga_id INTEGER, p_operador_id INTEGER
            ) LANGUAGE plpgsql AS $$
            BEGIN
                INSERT INTO movimentacao (tenant_id, veiculo_id, vaga_id, entrada)
                SELECT current_setting('app.current_tenant_id')::BIGINT, p_veiculo_id, p_vaga_id, NOW();
                UPDATE vaga SET status = 'OCUPADA' WHERE vaga_id = p_vaga_id;
            END $$;
        """,
        revert_sql="""
            CREATE OR REPLACE PROCEDURE registrar_entrada(
                p_veiculo_id INTEGER, p_vaga_id INTEGER, p_operador_id INTEGER
            ) LANGUAGE plpgsql AS $$
            DECLARE
                v_count INTEGER;
            BEGIN
                SELECT COUNT(*) INTO v_count
                FROM movimentacao
                WHERE veiculo_id = p_veiculo_id AND saida IS NULL;
                IF v_count > 0 THEN
                    RAISE EXCEPTION 'Veículo já possui movimentação ativa';
                END IF;

                SELECT COUNT(*) INTO v_count
                FROM movimentacao
                WHERE vaga_id = p_vaga_id AND saida IS NULL;
                IF v_count > 0 THEN
                    RAISE EXCEPTION 'Vaga já possui movimentação ativa';
                END IF;

                INSERT INTO movimentacao (tenant_id, veiculo_id, vaga_id, entrada)
                SELECT current_setting('app.current_tenant_id')::BIGINT, p_veiculo_id, p_vaga_id, NOW();

                UPDATE vaga SET status = 'OCUPADA' WHERE vaga_id = p_vaga_id;

                INSERT INTO movimentacao_operador (movimentacao_id, operador_id, papel, tenant_id)
                SELECT currval('movimentacao_movimentacao_id_seq'::regclass), p_operador_id, 'ENTRADA',
                       current_setting('app.current_tenant_id')::BIGINT;
            END $$;
        """,
        target_test="test_rn04_veiculo_unico_ativo",
    ),
    Mutant(
        name="proc_registrar_saida_broken",
        description="Break registrar_saida - don't calculate value, don't free vaga",
        defect_sql="""
            CREATE OR REPLACE PROCEDURE registrar_saida(
                p_veiculo_id INTEGER, p_operador_id INTEGER
            ) LANGUAGE plpgsql AS $$
            BEGIN
                UPDATE movimentacao
                SET saida = NOW(),
                    minutos_permanencia = EXTRACT(EPOCH FROM (NOW() - entrada)) / 60,
                    valor_cobrado = 0
                WHERE veiculo_id = p_veiculo_id AND saida IS NULL;

                INSERT INTO movimentacao_operador (movimentacao_id, operador_id, papel, tenant_id)
                SELECT m.movimentacao_id, p_operador_id, 'SAIDA',
                       current_setting('app.current_tenant_id')::BIGINT
                FROM movimentacao m
                WHERE m.veiculo_id = p_veiculo_id AND m.saida IS NOT NULL
                ORDER BY m.entrada DESC LIMIT 1;
            END $$;
        """,
        revert_sql="""
            CREATE OR REPLACE PROCEDURE registrar_saida(
                p_veiculo_id INTEGER, p_operador_id INTEGER
            ) LANGUAGE plpgsql AS $$
            DECLARE
                v_mov_id UUID;
                v_vaga_id BIGINT;
                v_categoria_id BIGINT;
                v_minutos INTEGER;
                v_valor NUMERIC(10,2);
            BEGIN
                SELECT m.movimentacao_id, m.vaga_id, v.categoria_id,
                       EXTRACT(EPOCH FROM (NOW() - m.entrada)) / 60
                INTO v_mov_id, v_vaga_id, v_categoria_id, v_minutos
                FROM movimentacao m
                JOIN vaga v ON v.vaga_id = m.vaga_id
                WHERE m.veiculo_id = p_veiculo_id AND m.saida IS NULL
                FOR UPDATE;

                IF NOT FOUND THEN
                    RAISE EXCEPTION 'Nenhuma movimentação ativa';
                END IF;

                SELECT calcular_valor_cobrado(
                    v_minutos,
                    (SELECT valor_primeira_hora FROM categoria_vaga WHERE categoria_id = v_categoria_id),
                    (SELECT valor_fracao_30min FROM categoria_vaga WHERE categoria_id = v_categoria_id)
                ) INTO v_valor;

                UPDATE movimentacao
                SET saida = NOW(),
                    minutos_permanencia = v_minutos,
                    valor_cobrado = v_valor
                WHERE movimentacao_id = v_mov_id;

                UPDATE vaga SET status = 'LIVRE' WHERE vaga_id = v_vaga_id;

                INSERT INTO movimentacao_operador (movimentacao_id, operador_id, papel, tenant_id)
                VALUES (v_mov_id, p_operador_id, 'SAIDA', current_setting('app.current_tenant_id')::BIGINT);
            END $$;
        """,
        target_test="test_rn02_teto_diaria_12h",
    ),
]


def apply_mutant(mutant: Mutant):
    pool = get_pool()
    with pool.connection() as conn:
        conn.execute("SET LOCAL app.current_tenant_id = '1'")
        conn.execute(mutant.defect_sql)
        conn.commit()


def revert_mutant(mutant: Mutant):
    pool = get_pool()
    with pool.connection() as conn:
        conn.execute("SET LOCAL app.current_tenant_id = '1'")
        conn.execute(mutant.revert_sql)
        conn.commit()


def run_test(target_test: str) -> tuple[bool, str]:
    """Run specific pytest test. Returns (passed, output)."""
    try:
        result = subprocess.run(
            [sys.executable, "-m", "pytest", f"tests/test_procedures.py::{target_test}", "-v", "--tb=short"],
            capture_output=True,
            text=True,
            timeout=60,
            cwd="/app" if os.path.exists("/app") else ".",
        )
        return result.returncode == 0, result.stdout + result.stderr
    except subprocess.TimeoutExpired:
        return False, "Test timeout"
    except Exception as e:
        return False, str(e)


def run_all_tests() -> tuple[int, int, str]:
    """Run all tests. Returns (passed, failed, output)."""
    try:
        result = subprocess.run(
            [sys.executable, "-m", "pytest", "tests/", "-v", "--tb=short"],
            capture_output=True,
            text=True,
            timeout=120,
            cwd="/app" if os.path.exists("/app") else ".",
        )
        lines = result.stdout.strip().split("\n")
        passed = failed = 0
        for line in lines:
            if "passed" in line and "failed" in line:
                parts = line.split()
                for i, p in enumerate(parts):
                    if p == "passed" and i > 0:
                        passed = int(parts[i-1])
                    elif p == "failed" and i > 0:
                        failed = int(parts[i-1])
        return passed, failed, result.stdout + result.stderr
    except Exception as e:
        return 0, 0, str(e)


def main():
    print("=" * 60)
    print("MUTATION TESTING - Parking Control")
    print("=" * 60)

    # Baseline
    print("\n[1/3] Running baseline tests...")
    base_passed, base_failed, _ = run_all_tests()
    print(f"    Baseline: {base_passed} passed, {base_failed} failed")

    if base_failed > 0:
        print("ERROR: Baseline tests have failures. Fix before mutation testing.")
        return 1

    results = []
    killed = 0
    survived = 0
    errors = 0

    print(f"\n[2/3] Testing {len(MUTANTS)} mutants...")
    for i, mutant in enumerate(MUTANTS, 1):
        print(f"\n  [{i}/{len(MUTANTS)}] {mutant.name}: {mutant.description}")

        try:
            # Apply mutant
            apply_mutant(mutant)

            # Run target test
            passed, output = run_test(mutant.target_test)

            if not passed:
                mutant.killed = True
                killed += 1
                print(f"    ✓ KILLED (target test failed)")
            else:
                # Run full suite to see if other tests catch it
                _, failed, _ = run_all_tests()
                if failed > base_failed:
                    mutant.killed = True
                    killed += 1
                    print(f"    ✓ KILLED (other tests failed: {failed - base_failed} new failures)")
                else:
                    survived += 1
                    print(f"    ✗ SURVIVED")

        except Exception as e:
            mutant.error = str(e)
            errors += 1
            print(f"    ! ERROR: {e}")

        finally:
            # Revert mutant
            try:
                revert_mutant(mutant)
            except Exception as e:
                print(f"    WARNING: Failed to revert mutant: {e}")

        results.append(mutant)

    # Summary
    print("\n" + "=" * 60)
    print("MUTATION TESTING SUMMARY")
    print("=" * 60)
    print(f"Total mutants:  {len(MUTANTS)}")
    print(f"Killed:         {killed}")
    print(f"Survived:       {survived}")
    print(f"Errors:         {errors}")
    if len(MUTANTS) > 0:
        score = killed / len(MUTANTS) * 100
        print(f"Mutation Score: {score:.1f}%")

    print("\nDetailed results:")
    for m in results:
        status = "KILLED" if m.killed else "SURVIVED"
        if m.error:
            status += f" (ERROR: {m.error})"
        print(f"  {m.name:35s} {status}")

    # Save report
    import json
    report = {
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "total_mutants": len(MUTANTS),
        "killed": killed,
        "survived": survived,
        "errors": errors,
        "mutation_score": killed / len(MUTANTS) * 100 if MUTANTS else 0,
        "mutants": [
            {
                "name": m.name,
                "description": m.description,
                "target_test": m.target_test,
                "killed": m.killed,
                "error": m.error,
            }
            for m in results
        ],
    }

    with open("mutation_report.json", "w") as f:
        json.dump(report, f, indent=2)

    print("\nReport saved to mutation_report.json")

    if survived > 0:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())