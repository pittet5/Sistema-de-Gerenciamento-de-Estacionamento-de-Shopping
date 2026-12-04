"""Pricing logic (RN01 and RN02) - matches DB procedure calcular_valor_cobrado.

Used for PREVIEW in CLI/Web. Official value is computed by DB procedure.
"""

import math
from decimal import ROUND_HALF_UP, Decimal

# RN01: Carência de 15 minutos
CARENCIA_MIN = 15

# RN02: Primeira hora + frações de 30 min
PRIMEIRA_HORA_MIN = 60
FRACAO_MIN = 30

# RN02: Teto de diária (12 horas = 720 min)
TETO_MIN = 12 * 60
TETO_VALOR = Decimal("98.00")


def calcular_valor(
    minutos: int, valor_primeira_hora: Decimal, valor_fracao_30min: Decimal
) -> Decimal:
    """
    Calculate parking charge preview.

    Matches the logic in DB function calcular_valor_cobrado:
    - ≤ 15 min: isento (R$ 0,00)
    - ≤ 60 min: valor_primeira_hora
    - > 60 min: valor_primeira_hora + ceil((min - 60) / 30) * valor_fracao_30min
    - Cap at TETO_VALOR (R$ 98,00) for ≥ 12h
    """
    minutos = max(0, int(minutos))

    if minutos <= CARENCIA_MIN:
        return Decimal("0.00")

    cobrados = min(minutos, TETO_MIN)

    if cobrados <= PRIMEIRA_HORA_MIN:
        total = valor_primeira_hora
    else:
        fracoes = math.ceil((cobrados - PRIMEIRA_HORA_MIN) / FRACAO_MIN)
        total = valor_primeira_hora + (valor_fracao_30min * fracoes)

    # Apply daily cap
    if total > TETO_VALOR:
        total = TETO_VALOR

    return total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def calcular_valor_previa(
    minutos: int, valor_primeira_hora: Decimal, valor_fracao_30min: Decimal
) -> Decimal:
    """Alias for clarity - this is a preview, official value comes from DB."""
    return calcular_valor(minutos, valor_primeira_hora, valor_fracao_30min)