"""Authentication: login, logout and the currently logged-in user."""
from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation


class AuthService:
    """Keeps track of the logged-in user (current_user is None when logged out)."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        sid = (student_id or "").strip()
        if not sid or not password:
            return False, "Student ID and password are required."
        user = user_service.get_user_by_id(sid)
        if user is None or user.password != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", sid, "Failed login attempt")
            return False, "Invalid student ID or password."
        self.current_user = user
        role = "administrator" if user.admin else "regular user"
        log_operation("LOGIN", user.student_id, f"Login successful as {role}")
        return True, f"Welcome back, {user.name}! Logged in as {role}."

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.student_id, "User logged out")
        self.current_user = None
        return True

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user.admin


auth_service = AuthService()
