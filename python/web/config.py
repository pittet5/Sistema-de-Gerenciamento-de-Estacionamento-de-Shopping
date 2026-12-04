"""Web application configuration using shared parking_control config."""

import os
from parking_control.config import settings


class Config:
    # Valores padrão são de laboratório; em qualquer outro ambiente use variáveis de ambiente.
    SECRET_KEY = os.getenv("SECRET_KEY", "chave-de-laboratorio-troque")
    DATABASE_URL = settings.dsn
    # Se a procedure registrar_saida já grava em PAGAMENTO, defina como "false".
    REGISTRAR_PAGAMENTO = os.getenv("REGISTRAR_PAGAMENTO", "true").lower() == "true"
    PAGINA_TAMANHO = 25
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"