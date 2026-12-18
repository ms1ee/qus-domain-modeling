"""Helper that reports which account is performing the current operation (for audit logs)."""


def current_operator():
    # Local import avoids a circular dependency with the authentication service.
    from services.auth_service import auth_service

    user = auth_service.current_user
    return user["StudentId"] if user else "anonymous"
