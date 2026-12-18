"""Helpers shared by services (actor identification)."""


def current_actor():
    """Return the student ID of the logged-in user, or 'guest' when nobody is logged in."""
    from services.auth_service import auth_service  # lazy import avoids a circular dependency
    user = auth_service.current_user
    return user["StudentId"] if user else "guest"
