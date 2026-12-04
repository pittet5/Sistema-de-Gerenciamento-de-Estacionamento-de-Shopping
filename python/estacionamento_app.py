#!/usr/bin/env python3
"""
Estacionamento App - CLI interface for parking management.
Uses shared parking_control package (psycopg3 pool, Decimal, SAVEPOINT per call).
"""

import sys
import argparse
from decimal import Decimal
from datetime import date

from parking_control.config import settings
from parking_control.db import get_pool, tx
from parking_control.pricing import calcular_valor


DETALHE_MOV = """
SELECT m.movimentacao_id, m.entrada, m.saida, m.minutos_permanencia, m.valor_cobrado,
       ve.placa, ve.modelo, ve.cor, cl.nome AS cliente,
       v.codigo AS vaga_codigo, v.setor, c.descricao AS categoria,
       c.valor_primeira_hora, c.valor_fracao_30min,
       floor(extract(epoch FROM (now() - m.entrada)) / 60)::int AS minutos_decorridos
  FROM movimentacao m
  JOIN veiculo ve ON ve.veiculo_id = m.veiculo_id
  JOIN cliente cl ON cl.cliente_id = ve.cliente_id
  JOIN vaga v ON v.vaga_id = m.vaga_id
  JOIN categoria_vaga c ON c.categoria_id = v.categoria_id
"""


def _call_registrar_entrada(conn, veiculo_id: int, vaga_id: int, operador_id: int):
    conn.execute("SAVEPOINT sp_entrada")
    try:
        conn.execute("CALL registrar_entrada(%s, %s, %s)", (veiculo_id, vaga_id, operador_id))
    except Exception:
        conn.execute("ROLLBACK TO SAVEPOINT sp_entrada")
        raise


def _call_registrar_saida(conn, veiculo_id: int, operador_id: int):
    conn.execute("SAVEPOINT sp_saida")
    try:
        conn.execute("CALL registrar_saida(%s, %s)", (veiculo_id, operador_id))
    except Exception:
        conn.execute("ROLLBACK TO SAVEPOINT sp_saida")
        raise


def registrar_entrada(placa: str, vaga_codigo: str) -> dict:
    """Register vehicle entry. Returns movement dict."""
    placa = placa.upper().replace("-", "").replace(" ", "")
    with tx() as conn:
        vaga = conn.execute(
            "SELECT vaga_id FROM vaga WHERE codigo = %s AND status = 'LIVRE' FOR UPDATE",
            (vaga_codigo,),
        ).fetchone()
        if not vaga:
            raise ValueError(f"Vaga {vaga_codigo} não existe ou não está livre")

        veiculo = conn.execute(
            "SELECT veiculo_id FROM veiculo WHERE placa = %s", (placa,)
        ).fetchone()
        if not veiculo:
            raise ValueError(f"Veículo {placa} não cadastrado")

        op = conn.execute(
            "SELECT operador_id FROM operador WHERE identificacao_acesso = %s",
            (settings.default_operador,),
        ).fetchone()
        if not op:
            raise ValueError(f"Operador {settings.default_operador} não encontrado")

        _call_registrar_entrada(conn, veiculo["veiculo_id"], vaga["vaga_id"], op["operador_id"])

        mov = conn.execute(
            DETALHE_MOV + " WHERE m.veiculo_id = %s AND m.saida IS NULL",
            (veiculo["veiculo_id"],),
        ).fetchone()
        return dict(mov) if mov else {}


def registrar_saida(placa: str) -> dict:
    """Register vehicle exit and calculate charge. Returns movement dict with value."""
    placa = placa.upper().replace("-", "").replace(" ", "")
    with tx() as conn:
        veiculo = conn.execute(
            "SELECT veiculo_id FROM veiculo WHERE placa = %s", (placa,)
        ).fetchone()
        if not veiculo:
            raise ValueError(f"Veículo {placa} não cadastrado")

        op = conn.execute(
            "SELECT operador_id FROM operador WHERE identificacao_acesso = %s",
            (settings.default_operador,),
        ).fetchone()
        if not op:
            raise ValueError(f"Operador {settings.default_operador} não encontrado")

        ativa = conn.execute(
            "SELECT movimentacao_id FROM movimentacao WHERE veiculo_id = %s AND saida IS NULL FOR UPDATE",
            (veiculo["veiculo_id"],),
        ).fetchone()
        if not ativa:
            raise ValueError("Nenhuma movimentação ativa para este veículo")

        _call_registrar_saida(conn, veiculo["veiculo_id"], op["operador_id"])

        mov = conn.execute(
            DETALHE_MOV + " WHERE m.movimentacao_id = %s",
            (ativa["movimentacao_id"],),
        ).fetchone()
        if mov and mov["valor_cobrado"] and mov["valor_cobrado"] > 0:
            conn.execute(
                """
                INSERT INTO pagamento (tenant_id, movimentacao_id, valor)
                SELECT %s, %s, %s
                 WHERE NOT EXISTS (SELECT 1 FROM pagamento WHERE movimentacao_id = %s)
                """,
                (settings.tenant_id, mov["movimentacao_id"], mov["valor_cobrado"], mov["movimentacao_id"]),
            )
        return dict(mov) if mov else {}


def listar_vagas_livres(categoria_id: int = None) -> list:
    """List free parking spots, optionally filtered by category."""
    with tx() as conn:
        if categoria_id:
            rows = conn.execute(
                """
                SELECT v.vaga_id, v.codigo, v.setor, c.descricao AS categoria
                  FROM vaga v
                  JOIN categoria_vaga c ON c.categoria_id = v.categoria_id
                 WHERE v.status = 'LIVRE' AND v.categoria_id = %s
                 ORDER BY v.setor, v.codigo
                """,
                (categoria_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT v.vaga_id, v.codigo, v.setor, c.descricao AS categoria
                  FROM vaga v
                  JOIN categoria_vaga c ON c.categoria_id = v.categoria_id
                 WHERE v.status = 'LIVRE'
                 ORDER BY c.descricao, v.setor, v.codigo
                """
            ).fetchall()
        return [dict(r) for r in rows]


def relatorio_faturamento(inicio: date, fim: date) -> dict:
    """Revenue report between dates (inclusive)."""
    with tx() as conn:
        rows = conn.execute(
            """
            SELECT cv.descricao AS categoria, DATE_TRUNC('day', p.data_pagamento) AS data,
                   COUNT(*) AS qtd, SUM(p.valor) AS total
              FROM pagamento p
              JOIN movimentacao m ON m.movimentacao_id = p.movimentacao_id
              JOIN vaga v ON v.vaga_id = m.vaga_id
              JOIN categoria_vaga cv ON cv.categoria_id = v.categoria_id
             WHERE p.deleted_at IS NULL
               AND p.data_pagamento >= %s
               AND p.data_pagamento <= %s + INTERVAL '1 day'
               AND p.tenant_id = %s
             GROUP BY cv.descricao, DATE_TRUNC('day', p.data_pagamento)
             ORDER BY data, cv.descricao
            """,
            (inicio, fim, settings.tenant_id),
        ).fetchall()

        total = Decimal("0")
        qtd = 0
        for r in rows:
            total += r["total"] or Decimal("0")
            qtd += r["qtd"]

        return {"rows": [dict(r) for r in rows], "total": total, "qtd": qtd}


def _print_mov(mov: dict):
    if not mov:
        print("Nenhuma movimentação encontrada")
        return
    print(f"Movimentação: {mov.get('movimentacao_id')}")
    print(f"Placa: {mov.get('placa')} ({mov.get('modelo', '')} {mov.get('cor', '')})")
    print(f"Cliente: {mov.get('cliente')}")
    print(f"Vaga: {mov.get('vaga_codigo')} ({mov.get('setor')}) - {mov.get('categoria')}")
    print(f"Entrada: {mov.get('entrada')}")
    print(f"Saída: {mov.get('saida') or 'Em andamento'}")
    if mov.get("minutos_permanencia"):
        print(f"Permanência: {mov['minutos_permanencia']} min")
    if mov.get("valor_cobrado"):
        print(f"Valor: R$ {mov['valor_cobrado']}")
    elif mov.get("minutos_decorridos"):
        print(f"Tempo decorrido: {mov['minutos_decorridos']} min")


def main():
    parser = argparse.ArgumentParser(description="Estacionamento CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_ent = sub.add_parser("entrada", help="Registrar entrada")
    p_ent.add_argument("placa", help="Placa do veículo")
    p_ent.add_argument("vaga", help="Código da vaga")

    p_sai = sub.add_parser("saida", help="Registrar saída")
    p_sai.add_argument("placa", help="Placa do veículo")

    p_vagas = sub.add_parser("vagas", help="Listar vagas livres")
    p_vagas.add_argument("--categoria", type=int, help="Filtrar por categoria_id")

    p_rel = sub.add_parser("relatorio", help="Relatório de faturamento")
    p_rel.add_argument("inicio", help="Data início (YYYY-MM-DD)")
    p_rel.add_argument("fim", help="Data fim (YYYY-MM-DD)")

    args = parser.parse_args()

    try:
        if args.cmd == "entrada":
            mov = registrar_entrada(args.placa, args.vaga)
            print("✓ Entrada registrada")
            _print_mov(mov)

        elif args.cmd == "saida":
            mov = registrar_saida(args.placa)
            print("✓ Saída registrada")
            _print_mov(mov)

        elif args.cmd == "vagas":
            vagas = listar_vagas_livres(args.categoria)
            if not vagas:
                print("Nenhuma vaga livre")
            for v in vagas:
                print(f"{v['codigo']} - Setor {v['setor']} - {v['categoria']}")

        elif args.cmd == "relatorio":
            inicio = date.fromisoformat(args.inicio)
            fim = date.fromisoformat(args.fim)
            rel = relatorio_faturamento(inicio, fim)
            print(f"Período: {inicio} a {fim}")
            print(f"Total: R$ {rel['total']} ({rel['qtd']} pagamentos)")
            for r in rel["rows"]:
                print(f"  {r['data'].date()} - {r['categoria']}: {r['qtd']} x R$ {r['total']}")

    except Exception as e:
        print(f"Erro: {e}", file=sys.stderr)
        sys.exit(1)
    finally:
        # Close pool on exit
        from parking_control.db import close_pool
        close_pool()


if __name__ == "__main__":
    main()