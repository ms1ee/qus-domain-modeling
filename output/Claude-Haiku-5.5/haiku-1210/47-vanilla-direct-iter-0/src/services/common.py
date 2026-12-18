"""Helper functions shared by service modules."""

from typing import Any, Optional

from services.auth_service import auth_service


def clean(value: Any) -> Any:
    """Strip surrounding whitespace from strings; other values are returned unchanged."""
    return value.strip() if isinstance(value, str) else value


def first_error(*results) -> str:
    """Return the first error message from a sequence of (ok, message) tuples, or ''."""
    for ok, message in results:
        if not ok:
            return message
    return ""


def actor_id() -> str:
    """Identifier of the logged-in user for audit logs."""
    user = auth_service.current_user
    return user["StudentId"] if user else "system"


def to_int(value: Any, default: int = 0) -> int:
    """Convert a value to int. Callers must validate the value beforehand."""
    if value is None:
        return default
    if isinstance(value, str):
        value = value.strip()
        if value == "":
            return default
    return int(value)
