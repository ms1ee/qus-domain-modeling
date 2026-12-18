"""Shared exception type and guarded execution helper for the service layer."""
import sqlite3

from utils.logger import log_error

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."


class BusinessError(Exception):
    """A rule violation or invalid request whose message is shown to the user."""


def guarded(operation, func):
    """Run func() and convert outcomes into (success, message).

    func must return the success message. Business errors and database errors
    are converted into (False, message) without leaking internal details.
    """
    try:
        message = func()
    except BusinessError as exc:
        return False, str(exc)
    except sqlite3.IntegrityError as exc:
        log_error(operation, f"integrity: {exc}")
        return False, "The operation conflicts with existing data."
    except (sqlite3.Error, OSError) as exc:
        log_error(operation, f"{type(exc).__name__}: {exc}")
        return False, DB_ERROR_MESSAGE
    return True, message
