"""Testes da camada web SEM banco: os serviços são trocados por dados de exemplo.

Os testes das regras de negócio no banco (procedures, trigger, constraints) pertencem
à suíte do banco; aqui se confere CSRF, placas, rotas e renderização dos templates.
"""
from datetime import datetime
from decimal import Decimal

import pytest

from app import create_app, services
from app.errors import BusinessError

AGORA = datetime(2026, 11, 20, 14, 30)


def _mov(**extra):
    base = dict(movimentacao_id=7, entrada=AGORA, saida=None, minutos=None, valor=None,
                placa="ABC1D23", modelo="Onix", cor="Prata", cliente="Maria", vaga="A-01",
                setor="A", categoria="Comum", valor_primeira_hora=Decimal("10"),
                valor_fracao_30min=Decimal("4"), minutos_decorridos=75,
                valor_estimado=Decimal("14.00"), equipe=[])
    base.update(extra)
    return base


@pytest.fixture
def client(monkeypatch):
    vagas = [
        dict(vaga_id=1, codigo="A-01", setor="A", status="OCUPADA", categoria="Comum", placa="ABC1D23", entrada=AGORA),
        dict(vaga_id=2, codigo="A-02", setor="A", status="LIVRE", categoria="Comum", placa=None, entrada=None),
        dict(vaga_id=3, codigo="B-01", setor="B", status="BLOQUEADA", categoria="Coberta", placa=None, entrada=None),
    ]
    resumo = dict(total=3, livres=1, ocupadas=1, bloqueadas=1)
    categorias = [dict(categoria_id=1, descricao="Comum", valor_primeira_hora=Decimal("10"),
                       valor_fracao_30min=Decimal("4"), total=2, livres=1)]
    ops = [dict(operador_id=1, nome="Rita", identificacao_acesso="rita")]
    for nome, valor in {
        "resumo_vagas": resumo, "listar_vagas": vagas, "listar_setores": ["A", "B"],
        "movimentacoes_ativas": [_mov()], "categorias_com_disponibilidade": categorias,
        "vagas_livres": [dict(vaga_id=2, codigo="A-02", setor="A", categoria="Comum")],
        "listar_operadores": ops, "buscar_ativa_por_placa": _mov(),
        "detalhe_movimentacao": _mov(), "listar_clientes": [], "listar_veiculos": [],
    }.items():
        monkeypatch.setattr(services, nome, lambda *a, _v=valor, **k: _v)
    monkeypatch.setattr(services, "listar_movimentacoes", lambda **k: ([_mov(saida=AGORA, minutos=75, valor=Decimal("14"))], 1))
    monkeypatch.setattr(services, "relatorios", lambda: dict(
        ocupacao_setor=[dict(setor="A", total=2, ocupadas=1, bloqueadas=0, pct=Decimal("50.0"))],
        receita_diaria=[], permanencia_categoria=[], ranking_veiculos=[], isencao=None,
        horario_pico=[dict(hora=9, entradas=3)], vagas_sem_uso=[], auditoria=[]))
    app = create_app({"TESTING": True, "SECRET_KEY": "teste"})
    return app.test_client()


@pytest.mark.parametrize("rota", [
    "/", "/dashboard/grade", "/entrada", "/saida", "/saida?placa=ABC1D23", "/movimentacoes",
    "/movimentacoes/7", "/vagas", "/clientes", "/veiculos", "/operadores", "/categorias", "/relatorios/",
])
def test_paginas_renderizam(client, rota):
    resposta = client.get(rota)
    assert resposta.status_code == 200, rota


def test_painel_mostra_vagas_e_resumo(client):
    html = client.get("/").get_data(as_text=True)
    assert "baia--livre" in html and "baia--ocupada" in html and "baia--bloqueada" in html
    assert "33% de ocupação" in html


def test_post_sem_csrf_e_recusado(client):
    assert client.post("/vagas/2/status", data={"novo_status": "BLOQUEADA"}).status_code == 400


def test_post_com_csrf_chama_servico(client, monkeypatch):
    chamadas = []
    monkeypatch.setattr(services, "alterar_status_vaga", lambda i, s: chamadas.append((i, s)) or "A-02")
    client.get("/")
    with client.session_transaction() as sessao:
        token = sessao["csrf_token"]
    resposta = client.post("/vagas/2/status", data={"novo_status": "BLOQUEADA", "csrf_token": token})
    assert resposta.status_code == 302 and chamadas == [(2, "BLOQUEADA")]


def test_erro_de_negocio_da_entrada_volta_para_o_formulario(client, monkeypatch):
    def recusa(**kw):
        raise BusinessError("Veículo já possui movimentação ativa.")
    monkeypatch.setattr(services, "registrar_entrada", recusa)
    client.get("/")
    with client.session_transaction() as sessao:
        token = sessao["csrf_token"]
    resposta = client.post("/entrada", data={"placa": "ABC1D23", "operador_id": "1",
                                              "categoria_id": "1", "csrf_token": token})
    assert resposta.status_code == 200
    assert "Veículo já possui movimentação ativa." in resposta.get_data(as_text=True)


@pytest.mark.parametrize("texto, esperado", [("abc-1d23", "ABC1D23"), ("ABC1234", "ABC1234")])
def test_normalizar_placa_valida(texto, esperado):
    assert services.normalizar_placa(texto) == esperado


@pytest.mark.parametrize("texto", ["", "AB123", "1234567", "ABCD123"])
def test_normalizar_placa_invalida(texto):
    with pytest.raises(BusinessError):
        services.normalizar_placa(texto)
