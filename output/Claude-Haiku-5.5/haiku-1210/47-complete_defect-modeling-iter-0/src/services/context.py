"""Helpers shared by services."""


def current_actor():
    """Return the student ID of the logged-in user, or 'guest' when nobody is logged in."""
    from services.auth_service import auth_service  # lazy import avoids circular dependency

    user = auth_service.current_user
    return user.student_id if user is not None else "guest"
