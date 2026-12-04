from flask import Blueprint, render_template

from .. import services

bp = Blueprint("relatorios", __name__, url_prefix="/relatorios")


@bp.get("/")
def index():
    dados = services.relatorios()
    pico = max((h["entradas"] for h in dados["horario_pico"]), default=1)
    return render_template("relatorios.html", pico=pico, **dados)
