"""Authentication and session management."""
from services.user_service import user_service
from utils.logger import log_operation


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Authenticate a user and start a session. Returns (success, message)."""
        sid = (student_id or "").strip()
        if not sid or not password:
            return False, "Student ID and password are required."
        user = user_service.authenticate(sid, password)
        if user is None:
            log_operation("LOGIN_FAILED", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("LOGIN", user.student_id, f"role={user.role_name}")
        return True, f"Welcome, {user.name}! Logged in as {user.role_name}."

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.student_id, "session ended")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user.is_administrator


auth_service = AuthService()


def current_actor():
    """Return the logged-in student ID for audit logs, or 'system'."""
    user = auth_service.current_user
    return user.student_id if user is not None else "system"
