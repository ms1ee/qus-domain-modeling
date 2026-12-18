"""Authentication and session handling."""
from services.user_service import user_service
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Tracks the logged-in user in `current_user` (None when logged out)."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        student_id = (student_id or "").strip()
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return False, msg
        if not password:
            return False, "Password cannot be empty."
        user = user_service.verify_credentials(student_id, password)
        if user is None:
            log_operation("login_failed", student_id, "invalid student ID or password")
            return False, "Invalid student ID or password."
        self.current_user = user
        role = "administrator" if user["IsAdmin"] else "regular user"
        log_operation("login", student_id, f"role={role}")
        return True, f"Login successful. Welcome, {user['Name']} ({role})."

    def logout(self):
        if self.current_user is not None:
            log_operation("logout", self.current_user["StudentId"], "session ended")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and bool(self.current_user.get("IsAdmin"))


auth_service = AuthService()
