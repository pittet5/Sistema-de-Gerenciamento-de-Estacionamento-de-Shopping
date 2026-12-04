from flask import Blueprint, flash, redirect, render_template, request, url_for

from .. import services
from ..errors import BusinessError
from .helpers import inteiro

bp = Blueprint("operacao", __name__)


@bp.route("/entrada", methods=["GET", "POST"])
def entrada():
    form = request.form if request.method == "POST" else request.args
    if request.method == "POST":
        try:
            mov = services.registrar_entrada(
                placa=form.get("placa", ""),
                operador_id=inteiro(form.get("operador_id")),
                categoria_id=inteiro(form.get("categoria_id")),
                vaga_id=inteiro(form.get("vaga_id")),
                novo={k: form.get(k) for k in ("nome", "documento", "modelo", "cor")},
            )
            flash(f"Entrada registrada. Vaga {mov['vaga']}.", "ok")
            return redirect(url_for("operacao.detalhe", movimentacao_id=mov["movimentacao_id"]))
        except BusinessError as exc:
            flash(str(exc), "erro")
    return render_template(
        "entrada.html", form=form,
        categorias=services.categorias_com_disponibilidade(),
        vagas_livres=services.vagas_livres(), operadores=services.listar_operadores())


@bp.route("/saida", methods=["GET", "POST"])
def saida():
    if request.method == "POST":
        try:
            mov = services.registrar_saida(inteiro(request.form.get("movimentacao_id")),
                                           inteiro(request.form.get("operador_id")))
            flash("Saída registrada e vaga liberada.", "ok")
            return redirect(url_for("operacao.detalhe", movimentacao_id=mov["movimentacao_id"]))
        except BusinessError as exc:
            flash(str(exc), "erro")
    ativa, placa = None, (request.values.get("placa") or "").strip()
    if placa:
        try:
            ativa = services.buscar_ativa_por_placa(services.normalizar_placa(placa))
            if not ativa:
                flash("Esse veículo não tem permanência ativa.", "erro")
        except BusinessError as exc:
            flash(str(exc), "erro")
    return render_template("saida.html", placa=placa, ativa=ativa,
                           operadores=services.listar_operadores(),
                           ativas=services.movimentacoes_ativas())


@bp.get("/movimentacoes/<int:movimentacao_id>")
def detalhe(movimentacao_id):
    mov = services.detalhe_movimentacao(movimentacao_id)
    if not mov:
        flash("Movimentação não encontrada.", "erro")
        return redirect(url_for("operacao.movimentacoes"))
    return render_template("movimentacao.html", mov=mov)


@bp.get("/movimentacoes")
def movimentacoes():
    filtros = {
        "placa": request.args.get("placa", "").strip(),
        "situacao": request.args.get("situacao", ""),
        "data_ini": request.args.get("data_ini", ""),
        "data_fim": request.args.get("data_fim", ""),
    }
    pagina = inteiro(request.args.get("pagina")) or 1
    linhas, total = services.listar_movimentacoes(
        placa=filtros["placa"] or None, situacao=filtros["situacao"] or None,
        data_ini=services.parse_data(filtros["data_ini"]),
        data_fim=services.parse_data(filtros["data_fim"]), pagina=pagina)
    from flask import current_app
    tamanho = current_app.config["PAGINA_TAMANHO"]
    return render_template("movimentacoes.html", linhas=linhas, total=total, pagina=pagina,
                           paginas=max(1, -(-total // tamanho)), filtros=filtros)
