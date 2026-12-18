"""Helpers shared by all services."""

DB_ERROR_MSG = "A database error occurred. Please try again later."


def clean(value) -> str:
    """Convert a value to a stripped string ('' for None)."""
    return "" if value is None else str(value).strip()


def current_actor() -> str:
    """Return the student ID of the logged-in user, or 'anonymous'."""
    # Imported lazily to avoid a circular import with the authentication service.
    from services.auth_service import auth_service

    user = auth_service.current_user
    return user.student_id if user is not None else "anonymous"
