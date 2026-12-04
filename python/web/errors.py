"""Web errors - uses shared parking_control errors."""

from errors import BusinessError, translate_db_error

# Re-export for backward compatibility
__all__ = ["BusinessError", "translate_db_error"]