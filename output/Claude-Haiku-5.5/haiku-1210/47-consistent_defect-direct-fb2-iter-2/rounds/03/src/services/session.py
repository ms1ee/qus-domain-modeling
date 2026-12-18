"""Session helper that gives services the current operator without circular imports."""


def current_operator_id():
    """Return the logged-in student ID, or 'anonymous' when nobody is logged in."""
    from services.auth_service import auth_service  # lazy import avoids a cycle

    user = auth_service.current_user
    return user["StudentId"] if user else "anonymous"
