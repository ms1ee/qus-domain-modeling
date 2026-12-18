"""Helpers shared by several services."""


def current_actor_id():
    """Return the student ID of the logged-in user, or 'anonymous'."""
    # Local import avoids a circular dependency between services.
    from services.auth_service import auth_service
    user = auth_service.current_user
    return user.student_id if user is not None else "anonymous"


def clean(value):
    """Convert a value to a stripped string ('' for None)."""
    return "" if value is None else str(value).strip()
