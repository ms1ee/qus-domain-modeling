"""Shared helpers for services: input cleaning, operator lookup and error guard."""
import functools

from utils.database import DatabaseError
from utils.logger import log_error

DB_ERROR_MSG = "A database error occurred. Please try again later."


def clean(value):
    """Convert to a stripped string; None becomes an empty string."""
    return "" if value is None else str(value).strip()


def current_operator():
    """Return the logged-in student ID, or 'system' when nobody is logged in."""
    from services.auth_service import auth_service

    user = auth_service.current_user
    return user["StudentId"] if user else "system"


def db_guard(func):
    """Convert DatabaseError raised by a write method into a (False, message) result."""

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except DatabaseError as exc:
            log_error(func.__name__, str(exc))
            return False, DB_ERROR_MSG

    return wrapper
