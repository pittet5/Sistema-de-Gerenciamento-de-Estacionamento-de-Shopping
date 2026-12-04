"""Regras de uso do banco: consultas e chamadas às procedures.

As regras de negócio (RN01 a RN05) vivem no banco: constraints, triggers e as procedures
registrar_entrada e registrar_saida. Este módulo apenas as chama e traduz os erros.
Todo SQL usa parâmetros vinculados (%s), nunca concatenação de valores.
"""
import re
from datetime import date

from flask import current_app

from .db import consultar, consultar_um, transacao, um
from .errors import BusinessError
from .pricing import calcular_valor

PLACA_RE = re.compile(r"^[A-Z]{3}[0-9][A-Z0-9][0-9]{2}$")  # ABC1234 ou ABC1D23 (Mercosul)

DETALHE_MOV = """
SELECT m.movimentacao_id, m.entrada, m.saida, m.minutos_permanencia, m.valor_cobrado,
       ve.placa, ve.modelo, ve.cor, cl.nome AS cliente,
       v.codigo AS vaga, v.setor, c.descricao AS categoria,
       c.valor_primeira_hora, c.valor_fracao_30min,
       floor(extract(epoch FROM (now() - m.entrada)) / 60)::int AS minutos_decorridos
  FROM movimentacao m
  JOIN veiculo ve ON ve.veiculo_id = m.veiculo_id
  JOIN cliente cl ON cl.cliente_id = ve.cliente_id
  JOIN vaga v ON v.vaga_id = m.vaga_id
  JOIN categoria_vaga c ON c.categoria_id = v.categoria_id
"""


def normalizar_placa(texto):
    placa = re.sub(r"[^A-Za-z0-9]", "", texto or "").upper()
    if not PLACA_RE.match(placa):
        raise BusinessError("Placa inválida. Use o formato ABC1234 ou ABC1D23.")
    return placa


def _com_estimativa(mov):
    if mov and mov["saida"] is None:
        mov["valor_estimado"] = calcular_valor(
            mov["minutos_decorridos"], mov["valor_primeira_hora"], mov["valor_fracao_30min"]
        )
    return mov


# ---------------------------------------------------------------- painel e vagas
def resumo_vagas():
    return consultar_um(
        """SELECT count(*) AS total,
                  count(*) FILTER (WHERE status = 'LIVRE') AS livres,
                  count(*) FILTER (WHERE status = 'OCUPADA') AS ocupadas,
                  count(*) FILTER (WHERE status = 'BLOQUEADA') AS bloqueadas
             FROM vaga"""
    )


def listar_vagas(setor=None, status=None):
    where, params = ["1=1"], []
    if setor:
        where.append("v.setor = %s")
        params.append(setor)
    if status:
        where.append("v.status = %s")
        params.append(status)
    return consultar(
        f"""SELECT v.vaga_id, v.codigo, v.setor, v.status, c.descricao AS categoria,
                   ve.placa, m.entrada
              FROM vaga v
              JOIN categoria_vaga c ON c.categoria_id = v.categoria_id
              LEFT JOIN movimentacao m ON m.vaga_id = v.vaga_id AND m.saida IS NULL
              LEFT JOIN veiculo ve ON ve.veiculo_id = m.veiculo_id
             WHERE {' AND '.join(where)}
             ORDER BY v.setor, v.codigo""",
        params,
    )


def listar_setores():
    return [r["setor"] for r in consultar("SELECT DISTINCT setor FROM vaga ORDER BY setor")]


def alterar_status_vaga(vaga_id, novo_status):
    """Bloqueio administrativo (RN05). Só vaga LIVRE pode ser bloqueada; só BLOQUEADA, liberada."""
    if novo_status not in ("BLOQUEADA", "LIVRE"):
        raise BusinessError("Status inválido.")
    esperado = "LIVRE" if novo_status == "BLOQUEADA" else "BLOQUEADA"
    with transacao() as conn:
        vaga = um(
            conn,
            "UPDATE vaga SET status = %s WHERE vaga_id = %s AND status = %s RETURNING codigo",
            (novo_status, vaga_id, esperado),
        )
        if not vaga:
            raise BusinessError(
                "A vaga precisa estar livre para ser bloqueada, ou bloqueada para ser liberada."
            )
        return vaga["codigo"]


# ---------------------------------------------------------------- operação
def categorias_com_disponibilidade():
    return consultar(
        """SELECT c.categoria_id, c.descricao, c.valor_primeira_hora, c.valor_fracao_30min,
                  count(v.vaga_id) AS total,
                  count(v.vaga_id) FILTER (WHERE v.status = 'LIVRE') AS livres
             FROM categoria_vaga c
             LEFT JOIN vaga v ON v.categoria_id = c.categoria_id
            GROUP BY c.categoria_id, c.descricao, c.valor_primeira_hora, c.valor_fracao_30min
            ORDER BY c.descricao"""
    )


def vagas_livres():
    return consultar(
        """SELECT v.vaga_id, v.codigo, v.setor, c.descricao AS categoria
             FROM vaga v JOIN categoria_vaga c ON c.categoria_id = v.categoria_id
            WHERE v.status = 'LIVRE'
            ORDER BY c.descricao, v.setor, v.codigo"""
    )


def listar_operadores():
    return consultar("SELECT operador_id, nome, identificacao_acesso FROM operador ORDER BY nome")


def buscar_veiculo(placa):
    return consultar_um(
        """SELECT ve.veiculo_id, ve.placa, ve.modelo, ve.cor, cl.nome AS cliente
             FROM veiculo ve JOIN cliente cl ON cl.cliente_id = ve.cliente_id
            WHERE ve.placa = %s""",
        (placa,),
    )


def registrar_entrada(placa, operador_id, categoria_id=None, vaga_id=None, novo=None):
    """Cadastra o veículo se preciso, escolhe a vaga e chama a procedure registrar_entrada.

    Sem vaga informada, pega a primeira vaga livre da categoria, travando a linha com
    FOR UPDATE SKIP LOCKED para que dois operadores não recebam a mesma vaga.
    """
    placa = normalizar_placa(placa)
    if not operador_id:
        raise BusinessError("Selecione o operador responsável.")
    if not vaga_id and not categoria_id:
        raise BusinessError("Escolha uma categoria ou uma vaga específica.")

    with transacao() as conn:
        veiculo = um(conn, "SELECT veiculo_id FROM veiculo WHERE placa = %s", (placa,))
        if not veiculo:
            novo = novo or {}
            nome, documento = (novo.get("nome") or "").strip(), (novo.get("documento") or "").strip()
            if not nome or not documento:
                raise BusinessError(
                    "Veículo não cadastrado. Informe o nome e o documento do cliente para cadastrá-lo."
                )
            cliente = um(conn, "SELECT cliente_id FROM cliente WHERE documento = %s", (documento,))
            if not cliente:
                cliente = um(
                    conn,
                    "INSERT INTO cliente (nome, documento) VALUES (%s, %s) RETURNING cliente_id",
                    (nome, documento),
                )
            veiculo = um(
                conn,
                """INSERT INTO veiculo (placa, modelo, cor, cliente_id)
                   VALUES (%s, %s, %s, %s) RETURNING veiculo_id""",
                (placa, (novo.get("modelo") or "").strip() or None,
                 (novo.get("cor") or "").strip() or None, cliente["cliente_id"]),
            )

        if vaga_id:
            vaga = um(conn, "SELECT vaga_id, codigo, status FROM vaga WHERE vaga_id = %s FOR UPDATE",
                      (vaga_id,))
            if not vaga:
                raise BusinessError("Vaga inexistente.")
            if vaga["status"] != "LIVRE":
                raise BusinessError(f"A vaga {vaga['codigo']} não está livre ({vaga['status'].lower()}).")
        else:
            vaga = um(
                conn,
                """SELECT vaga_id, codigo FROM vaga
                    WHERE status = 'LIVRE' AND categoria_id = %s
                    ORDER BY setor, codigo
                    LIMIT 1 FOR UPDATE SKIP LOCKED""",
                (categoria_id,),
            )
            if not vaga:
                raise BusinessError("Não há vagas livres nesta categoria.")

        # RN03, RN04 e RN05 são validadas pela procedure e pelo trigger; o erro volta como BusinessError.
        conn.execute(
            "CALL registrar_entrada(%s::int, %s::int, %s::int)",
            (veiculo["veiculo_id"], vaga["vaga_id"], operador_id),
        )
        return um(conn, DETALHE_MOV + " WHERE m.veiculo_id = %s AND m.saida IS NULL",
                  (veiculo["veiculo_id"],))


def buscar_ativa_por_placa(placa):
    return _com_estimativa(
        consultar_um(DETALHE_MOV + " WHERE ve.placa = %s AND m.saida IS NULL", (placa,))
    )


def registrar_saida(movimentacao_id, operador_id):
    """Chama a procedure registrar_saida (calcula permanência e valor, libera a vaga)."""
    if not operador_id:
        raise BusinessError("Selecione o operador responsável.")
    with transacao() as conn:
        ativa = um(
            conn,
            "SELECT movimentacao_id FROM movimentacao WHERE movimentacao_id = %s AND saida IS NULL FOR UPDATE",
            (movimentacao_id,),
        )
        if not ativa:
            raise BusinessError("Movimentação não encontrada ou já encerrada.")
        conn.execute("CALL registrar_saida(%s::int, %s::int)", (movimentacao_id, operador_id))
        mov = um(conn, DETALHE_MOV + " WHERE m.movimentacao_id = %s", (movimentacao_id,))
        if current_app.config["REGISTRAR_PAGAMENTO"] and mov["valor"] and mov["valor"] > 0:
            conn.execute(
                """INSERT INTO pagamento (valor, data_pagamento, movimentacao_id)
                   SELECT %s, now(), %s
                    WHERE NOT EXISTS (SELECT 1 FROM pagamento WHERE movimentacao_id = %s)""",
                (mov["valor"], movimentacao_id, movimentacao_id),
            )
        return mov


def detalhe_movimentacao(movimentacao_id):
    mov = _com_estimativa(consultar_um(DETALHE_MOV + " WHERE m.movimentacao_id = %s", (movimentacao_id,)))
    if mov:
        mov["equipe"] = consultar(
            """SELECT o.nome, mo.papel
                 FROM movimentacao_operador mo JOIN operador o ON o.operador_id = mo.operador_id
                WHERE mo.movimentacao_id = %s ORDER BY o.nome""",
            (movimentacao_id,),
        )
    return mov


def movimentacoes_ativas():
    return [_com_estimativa(m) for m in consultar(DETALHE_MOV + " WHERE m.saida IS NULL ORDER BY m.entrada")]


def listar_movimentacoes(placa=None, situacao=None, data_ini=None, data_fim=None, pagina=1):
    where, params = ["1=1"], []
    if placa:
        where.append("ve.placa ILIKE %s")
        params.append(f"%{re.sub(r'[^A-Za-z0-9]', '', placa)}%")
    if situacao == "ativas":
        where.append("m.saida IS NULL")
    elif situacao == "encerradas":
        where.append("m.saida IS NOT NULL")
    if data_ini:
        where.append("m.entrada >= %s")
        params.append(data_ini)
    if data_fim:
        where.append("m.entrada < %s::date + 1")
        params.append(data_fim)
    tamanho = current_app.config["PAGINA_TAMANHO"]
    filtro = " AND ".join(where)
    total = consultar_um(
        f"""SELECT count(*) AS n
              FROM movimentacao m
              JOIN veiculo ve ON ve.veiculo_id = m.veiculo_id
             WHERE {filtro}""",
        params,
    )["n"]
    linhas = consultar(
        DETALHE_MOV + f" WHERE {filtro} ORDER BY m.entrada DESC LIMIT %s OFFSET %s",
        params + [tamanho, (max(pagina, 1) - 1) * tamanho],
    )
    return linhas, total


def parse_data(texto):
    try:
        return date.fromisoformat(texto) if texto else None
    except ValueError:
        return None


# ---------------------------------------------------------------- cadastros
def listar_clientes():
    return consultar(
        """SELECT cl.cliente_id, cl.nome, cl.documento, count(ve.veiculo_id) AS veiculos
             FROM cliente cl LEFT JOIN veiculo ve ON ve.cliente_id = cl.cliente_id
            GROUP BY cl.cliente_id, cl.nome, cl.documento ORDER BY cl.nome"""
    )


def criar_cliente(nome, documento):
    nome, documento = (nome or "").strip(), (documento or "").strip()
    if not nome or not documento:
        raise BusinessError("Informe nome e documento.")
    with transacao() as conn:
        um(conn, "INSERT INTO cliente (nome, documento) VALUES (%s, %s) RETURNING cliente_id",
           (nome, documento))


def listar_veiculos():
    return consultar(
        """SELECT ve.veiculo_id, ve.placa, ve.modelo, ve.cor, cl.nome AS cliente
             FROM veiculo ve JOIN cliente cl ON cl.cliente_id = ve.cliente_id
            ORDER BY ve.placa"""
    )


def criar_veiculo(placa, modelo, cor, cliente_id):
    placa = normalizar_placa(placa)
    if not cliente_id:
        raise BusinessError("Selecione o cliente.")
    with transacao() as conn:
        um(conn,
           "INSERT INTO veiculo (placa, modelo, cor, cliente_id) VALUES (%s, %s, %s, %s) RETURNING veiculo_id",
           (placa, (modelo or "").strip() or None, (cor or "").strip() or None, cliente_id))


def criar_operador(nome, identificacao):
    nome, identificacao = (nome or "").strip(), (identificacao or "").strip()
    if not nome or not identificacao:
        raise BusinessError("Informe nome e identificação de acesso.")
    with transacao() as conn:
        um(conn,
           "INSERT INTO operador (nome, identificacao_acesso) VALUES (%s, %s) RETURNING operador_id",
           (nome, identificacao))


# ---------------------------------------------------------------- relatórios
def relatorios():
    return {
        "ocupacao_setor": consultar(
            """SELECT setor, count(*) AS total,
                      count(*) FILTER (WHERE status = 'OCUPADA') AS ocupadas,
                      count(*) FILTER (WHERE status = 'BLOQUEADA') AS bloqueadas,
                      round(100.0 * count(*) FILTER (WHERE status = 'OCUPADA') / count(*), 1) AS pct
                 FROM vaga GROUP BY setor ORDER BY setor"""),
        "receita_diaria": consultar(
            """SELECT dia, saidas, receita, sum(receita) OVER (ORDER BY dia) AS acumulado
                 FROM (SELECT m.saida::date AS dia, count(*) AS saidas,
                              COALESCE(sum(m.valor), 0) AS receita
                         FROM movimentacao m
                        WHERE m.saida >= now() - interval '30 days'
                        GROUP BY m.saida::date) t
                ORDER BY dia"""),
        "permanencia_categoria": consultar(
            """SELECT c.descricao, count(*) AS saidas, round(avg(m.minutos_permanencia)) AS media_min,
                      max(m.minutos_permanencia) AS max_min, COALESCE(sum(m.valor_cobrado), 0) AS receita
                 FROM movimentacao m
                 JOIN vaga v ON v.vaga_id = m.vaga_id
                 JOIN categoria_vaga c ON c.categoria_id = v.categoria_id
                WHERE m.saida IS NOT NULL
                GROUP BY c.categoria_id, c.descricao ORDER BY receita DESC"""),
        "ranking_veiculos": consultar(
            """SELECT * FROM (
                   SELECT ve.placa, ve.modelo, count(*) AS visitas,
                          RANK() OVER (ORDER BY count(*) DESC) AS posicao
                     FROM movimentacao m JOIN veiculo ve ON ve.veiculo_id = m.veiculo_id
                    GROUP BY ve.veiculo_id, ve.placa, ve.modelo) t
                WHERE posicao <= 5 ORDER BY posicao, placa"""),
        "isencao": consultar_um(
            """SELECT count(*) FILTER (WHERE valor = 0) AS isentas, count(*) AS total
                 FROM movimentacao WHERE saida IS NOT NULL"""),
        "horario_pico": consultar(
            """SELECT extract(hour FROM entrada)::int AS hora, count(*) AS entradas
                 FROM movimentacao GROUP BY 1 ORDER BY 1"""),
        "vagas_sem_uso": consultar(
            """SELECT v.codigo, v.setor, c.descricao AS categoria
                 FROM vaga v JOIN categoria_vaga c ON c.categoria_id = v.categoria_id
                WHERE NOT EXISTS (SELECT 1 FROM movimentacao m
                                   WHERE m.vaga_id = v.vaga_id
                                     AND m.entrada >= now() - interval '30 days')
                ORDER BY v.setor, v.codigo LIMIT 50"""),
        "auditoria": consultar(
            """SELECT l.log_id, l.data_alteracao, v.codigo, l.status_anterior, l.status_novo
                 FROM log_auditoria_vaga l JOIN vaga v ON v.vaga_id = l.vaga_id
                ORDER BY l.data_alteracao DESC, l.log_id DESC LIMIT 20"""),
    }
