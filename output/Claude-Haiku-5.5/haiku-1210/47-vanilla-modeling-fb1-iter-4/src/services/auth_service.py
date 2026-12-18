"""Authentication and session management."""
from services.user_service import user_service
from utils.logger import log_operation


class AuthService:
    """Keeps track of the logged-in user."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Authenticate a user. Returns (success, message)."""
        student_id = "" if student_id is None else str(student_id).strip()
        user = user_service.authenticate(student_id, password)
        if user is None:
            log_operation("LOGIN_FAILED", student_id or "-", "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("LOGIN", user.student_id, f"role={user.role_name}")
        return True, f"Welcome, {user.name}!"

    def logout(self):
        """End the current session."""
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.student_id, "session ended")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user.is_administrator


auth_service = AuthService()
