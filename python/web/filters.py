from decimal import Decimal


def moeda(valor):
    if valor is None:
        return "—"
    texto = f"{Decimal(valor):,.2f}"
    return "R$ " + texto.replace(",", "X").replace(".", ",").replace("X", ".")


def datahora(valor, formato="%d/%m/%Y %H:%M"):
    return valor.strftime(formato) if valor else "—"


def duracao(minutos):
    if minutos is None:
        return "—"
    horas, resto = divmod(int(minutos), 60)
    return f"{horas}h {resto:02d}min" if horas else f"{resto}min"


def register(app):
    app.add_template_filter(moeda, "moeda")
    app.add_template_filter(datahora, "datahora")
    app.add_template_filter(duracao, "duracao")
