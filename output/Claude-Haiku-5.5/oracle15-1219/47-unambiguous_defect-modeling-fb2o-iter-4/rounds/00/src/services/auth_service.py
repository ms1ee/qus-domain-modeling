"""Authentication and session management."""
from services.user_service import user_service
from utils.logger import log_operation


class AuthService:
    """Keeps the currently logged-in user (current_user is None when logged out)."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Verify credentials. Returns (bool success, str message)."""
        sid = (student_id or "").strip()
        if not sid or not password:
            return False, "Student ID and password are required."
        user = user_service.verify_login(sid, password)
        if user is None:
            log_operation("login_failed", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = {key: value for key, value in user.items() if key != "Password"}
        role = "administrator" if self.is_admin() else "regular user"
        log_operation("login", sid, f"role={role}")
        return True, f"Login successful. Welcome, {user['Name']} ({role})."

    def logout(self):
        if self.current_user is not None:
            log_operation("logout", self.current_user, "session ended")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1

    def current_student_id(self):
        return self.current_user["StudentId"] if self.current_user else None


auth_service = AuthService()
