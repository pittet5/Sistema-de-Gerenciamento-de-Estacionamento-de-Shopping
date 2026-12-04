"""parking-control: Sistema de Gerenciamento de Estacionamento de Shopping."""

__version__ = "1.0.0"
__package_name__ = "parking-control"

from .config import settings
from .db import get_pool, tx, close_pool
from .errors import BusinessError, translate_db_error
from .pricing import calcular_valor, calcular_valor_previa

__all__ = [
    "settings",
    "get_pool",
    "tx",
    "close_pool",
    "BusinessError",
    "translate_db_error",
    "calcular_valor",
    "calcular_valor_previa",
]