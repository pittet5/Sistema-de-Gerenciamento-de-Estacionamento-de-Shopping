from decimal import Decimal

import pytest

from app.pricing import calcular_valor

PRIMEIRA, FRACAO = Decimal("10.00"), Decimal("4.00")


@pytest.mark.parametrize("minutos, esperado", [
    (0, "0.00"),
    (15, "0.00"),      # RN01: 15 minutos ainda é isento
    (16, "10.00"),     # passou da carência: primeira hora
    (60, "10.00"),
    (61, "14.00"),     # primeira fração de 30 min
    (90, "14.00"),
    (91, "18.00"),
    (720, "98.00"),    # 12 h: primeira hora + 22 frações
    (5000, "98.00"),   # RN02: teto de diária, não cresce mais
])
def test_calcular_valor(minutos, esperado):
    assert calcular_valor(minutos, PRIMEIRA, FRACAO) == Decimal(esperado)


def test_minutos_negativos_nao_cobram():
    assert calcular_valor(-5, PRIMEIRA, FRACAO) == Decimal("0.00")
