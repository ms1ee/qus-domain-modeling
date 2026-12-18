"""Authentication: login, logout and current session state."""
from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Holds the logged-in user for the current session."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        student_id = (student_id or "").strip()
        ok, message = validator.validate_student_id(student_id)
        if not ok:
            return False, message
        ok, message = validator.validate_password(password)
        if not ok:
            return False, message
        user = user_service.get_user_by_id(student_id)
        if user is None or user.password != encryptor.md5_hash(password):
            log_operation("login_failed", student_id, "Invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("login", student_id, f"role={user.role_name}")
        return True, f"Login successful. Welcome, {user.name} ({user.role_name})."

    def logout(self):
        if self.current_user is not None:
            log_operation("logout", self.current_user.student_id, "Session ended")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user.is_administrator


auth_service = AuthService()
