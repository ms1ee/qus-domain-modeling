"""Shared helpers for services: input cleaning, actor lookup and error guarding."""
import functools

from services.auth_service import auth_service
from utils.logger import log_error

GENERIC_ERROR = "A system error occurred. Please try again later."


def clean(value):
    return "" if value is None else str(value).strip()


def current_actor():
    user = auth_service.current_user
    return user.student_id if user else "anonymous"


def guarded(kind="result"):
    """Catch unexpected exceptions and return a safe fallback.

    kind: "result" -> (False, message); "list" -> []; "bool" -> False; "optional" -> None.
    """
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            try:
                return func(*args, **kwargs)
            except Exception as exc:
                log_error(func.__qualname__, f"{type(exc).__name__}: {exc}")
                if kind == "list":
                    return []
                if kind == "bool":
                    return False
                if kind == "optional":
                    return None
                return False, GENERIC_ERROR
        return wrapper
    return decorator
