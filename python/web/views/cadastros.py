from flask import Blueprint, flash, redirect, render_template, request, url_for

from .. import services
from .helpers import inteiro

bp = Blueprint("cadastros", __name__)


@bp.route("/clientes", methods=["GET", "POST"])
def clientes():
    if request.method == "POST":
        services.criar_cliente(request.form.get("nome"), request.form.get("documento"))
        flash("Cliente cadastrado.", "ok")
        return redirect(url_for("cadastros.clientes"))
    return render_template("clientes.html", clientes=services.listar_clientes())


@bp.route("/veiculos", methods=["GET", "POST"])
def veiculos():
    if request.method == "POST":
        services.criar_veiculo(request.form.get("placa"), request.form.get("modelo"),
                               request.form.get("cor"), inteiro(request.form.get("cliente_id")))
        flash("Veículo cadastrado.", "ok")
        return redirect(url_for("cadastros.veiculos"))
    return render_template("veiculos.html", veiculos=services.listar_veiculos(),
                           clientes=services.listar_clientes())


@bp.route("/operadores", methods=["GET", "POST"])
def operadores():
    if request.method == "POST":
        services.criar_operador(request.form.get("nome"), request.form.get("identificacao"))
        flash("Operador cadastrado.", "ok")
        return redirect(url_for("cadastros.operadores"))
    return render_template("operadores.html", operadores=services.listar_operadores())


@bp.get("/categorias")
def categorias():
    return render_template("categorias.html", categorias=services.categorias_com_disponibilidade())
