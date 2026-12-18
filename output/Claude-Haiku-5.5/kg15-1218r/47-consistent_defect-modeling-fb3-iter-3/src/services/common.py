"""Helpers shared by the service layer."""


class ServiceRejected(Exception):
    """Raised inside a service operation when a business rule rejects the request."""


def clean(value):
    """Convert a value to a stripped string ('' for None)."""
    return "" if value is None else str(value).strip()


def like_escape(keyword):
    """Escape LIKE wildcards; the escape character is '!'."""
    return keyword.replace("!", "!!").replace("%", "!%").replace("_", "!_")


def like_pattern(keyword):
    return f"%{like_escape(keyword)}%"


def current_operator():
    """Return the student ID of the logged-in user, or None."""
    from services.auth_service import auth_service  # lazy import avoids cycles

    user = auth_service.current_user
    return user.student_id if user is not None else None
