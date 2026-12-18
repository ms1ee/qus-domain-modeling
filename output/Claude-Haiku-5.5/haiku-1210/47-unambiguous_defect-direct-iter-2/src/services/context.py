"""Helpers that describe the current session context."""


def current_actor():
    """Return the student ID of the logged-in user, or 'system' when nobody is logged in."""
    # Imported lazily to avoid a circular import between services.
    from services.auth_service import auth_service

    user = auth_service.current_user
    return user["StudentId"] if user else "system"
