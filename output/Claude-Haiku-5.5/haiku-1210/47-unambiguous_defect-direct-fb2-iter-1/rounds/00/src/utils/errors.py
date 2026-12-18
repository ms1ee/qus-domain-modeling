"""Shared exception types and helpers for service results."""

import functools
import sqlite3


class BusinessError(Exception):
    """An expected business-rule violation. The message is user-facing."""


class DatabaseError(Exception):
    """A database failure that has already been logged; the message is user-facing."""


def safe_result(func):
    """Convert service method outcomes into (success, message) tuples.

    The wrapped function returns the success message. BusinessError and
    database failures are converted into (False, message).
    """

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        try:
            return True, func(*args, **kwargs)
        except BusinessError as exc:
            return False, str(exc)
        except (DatabaseError, sqlite3.Error):
            return False, "The operation could not be completed due to a database error. No changes were saved."

    return wrapper
