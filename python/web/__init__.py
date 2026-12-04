import hmac
import secrets

from markupsafe import Markup
from flask import (Flask, abort, flash, jsonify, redirect, render_template, request,
                   session, url_for)

from . import filters
from .config import Config
from .db import close_conn
from .errors import BusinessError


def create_app(config=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if config:
        app.config.update(config)

    app.teardown_appcontext(close_conn)
    filters.register(app)

    @app.before_request
    def proteger_csrf():
        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_hex(16)
        if request.method == "POST":
            enviado = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token") or ""
            if not hmac.compare_digest(enviado, session["csrf_token"]):
                abort(400, "Sessão expirada. Recarregue a página e tente de novo.")

    app.jinja_env.globals["csrf_token"] = lambda: session.get("csrf_token", "")
    app.jinja_env.globals["csrf_field"] = lambda: Markup(
        '<input type="hidden" name="csrf_token" value="%s">' % session.get("csrf_token", ""))

    from .views import cadastros, main, operacao, relatorios

    for modulo in (main, operacao, cadastros, relatorios):
        app.register_blueprint(modulo.bp)

    @app.errorhandler(BusinessError)
    def erro_de_negocio(exc):
        if request.path.startswith("/api/"):
            return jsonify(erro=str(exc)), 422
        flash(str(exc), "erro")
        return redirect(request.referrer or url_for("main.dashboard"))

    @app.errorhandler(400)
    @app.errorhandler(404)
    def erro_cliente(exc):
        if request.path.startswith("/api/"):
            return jsonify(erro=exc.description), exc.code
        return render_template("erro.html", codigo=exc.code, mensagem=exc.description), exc.code

    @app.errorhandler(Exception)
    def erro_inesperado(exc):
        if hasattr(exc, "code") and isinstance(exc.code, int) and exc.code < 500:
            return exc
        app.logger.exception("Erro inesperado")
        if request.path.startswith("/api/"):
            return jsonify(erro="Erro interno."), 500
        return render_template(
            "erro.html", codigo=500,
            mensagem="Algo deu errado do nosso lado. Confira se o banco está no ar e tente de novo."), 500

    return app


app = create_app()