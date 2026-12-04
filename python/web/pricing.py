"""Web pricing - uses shared parking_control pricing for preview."""

from parking_control.pricing import calcular_valor, calcular_valor_previa

# Re-export for backward compatibility
__all__ = ["calcular_valor", "calcular_valor_previa"]