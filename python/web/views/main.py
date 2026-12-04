from flask import Blueprint, flash, jsonify, redirect, render_template, request, url_for

from .. import services
from ..db import consultar_um
from .helpers import inteiro

bp = Blueprint("main", __name__)


def _grade():
    return {"resumo": services.resumo_vagas(), "vagas": services.listar_vagas()}


@bp.get("/")
def dashboard():
    return render_template("dashboard.html", setores=services.listar_setores(),
                           ativas=services.movimentacoes_ativas(), **_grade())


@bp.get("/dashboard/grade")
def grade():
    """Fragmento HTML da grade de vagas; o JS o recarrega a cada 15 segundos."""
    return render_template("_grade.html", **_grade())


@bp.get("/vagas")
def vagas():
    setor, status = request.args.get("setor") or None, request.args.get("status") or None
    return render_template("vagas.html", vagas=services.listar_vagas(setor, status),
                           setores=services.listar_setores(), setor=setor, status=status)


@bp.post("/vagas/<int:vaga_id>/status")
def alterar_status(vaga_id):
    codigo = services.alterar_status_vaga(vaga_id, request.form.get("novo_status", ""))
    acao = "bloqueada" if request.form.get("novo_status") == "BLOQUEADA" else "liberada"
    flash(f"Vaga {codigo} {acao}.", "ok")
    return redirect(request.referrer or url_for("main.vagas"))


@bp.get("/health")
def health():
    consultar_um("SELECT 1 AS ok")
    return jsonify(status="ok")


@bp.get("/api/vagas")
def api_vagas():
    dados = _grade()
    return jsonify(resumo=dados["resumo"], vagas=[
        {**v, "entrada": v["entrada"].isoformat() if v["entrada"] else None} for v in dados["vagas"]])


@bp.get("/api/veiculo")
def api_veiculo():
    placa = services.normalizar_placa(request.args.get("placa", ""))
    veiculo = services.buscar_veiculo(placa)
    ativa = services.buscar_ativa_por_placa(placa) if veiculo else None
    return jsonify(placa=placa, encontrado=bool(veiculo),
                   cliente=veiculo["cliente"] if veiculo else None,
                   modelo=veiculo["modelo"] if veiculo else None,
                   ja_estacionado=bool(ativa), vaga=ativa["vaga"] if ativa else None)


@bp.get("/api/saida/previa")
def api_previa_saida():
    ativa = services.buscar_ativa_por_placa(services.normalizar_placa(request.args.get("placa", "")))
    if not ativa:
        return jsonify(encontrado=False)
    return jsonify(encontrado=True, movimentacao_id=ativa["movimentacao_id"], vaga=ativa["vaga"],
                   minutos=ativa["minutos_decorridos"], valor_estimado=str(ativa["valor_estimado"]))
