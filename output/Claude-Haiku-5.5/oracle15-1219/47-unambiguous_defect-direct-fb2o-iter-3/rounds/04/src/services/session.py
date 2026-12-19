"""Shared session state for the currently logged-in user."""


class Session:
    def __init__(self):
        self.current_user = None


session = Session()


def actor():
    """Return the student ID of the logged-in user for audit logs."""
    user = session.current_user
    return user["StudentId"] if user else "anonymous"
