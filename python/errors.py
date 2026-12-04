"""Business errors and PostgreSQL error translation for parking-control."""

from psycopg import errors as pgerr


class BusinessError(Exception):
    """Regra de negócio violada: a mensagem é mostrada ao operador."""


def translate_db_error(exc):
    """Devolve BusinessError para erros que o operador pode corrigir; senão, o próprio erro."""
    diag = getattr(exc, "diag", None)
    mensagem = (getattr(diag, "message_primary", None) or str(exc)).strip()
    constraint = getattr(diag, "constraint_name", None) or "restrição"

    # RAISE EXCEPTION das procedures e do trigger (SQLSTATE P0001 ou classe P0).
    if isinstance(exc, pgerr.RaiseException) or (exc.sqlstate or "").startswith("P0"):
        return BusinessError(mensagem)
    if isinstance(exc, pgerr.UniqueViolation):
        return BusinessError(f"Já existe um registro com esses dados ({constraint}).")
    if isinstance(exc, pgerr.ForeignKeyViolation):
        return BusinessError(f"Registro relacionado inexistente ou em uso ({constraint}).")
    if isinstance(exc, pgerr.CheckViolation):
        return BusinessError(f"Valor fora do permitido ({constraint}).")
    if isinstance(exc, pgerr.NotNullViolation):
        return BusinessError("Há um campo obrigatório em branco.")
    return exc