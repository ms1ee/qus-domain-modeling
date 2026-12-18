"""Login, logout and current-session management."""
import hmac

from services.user_service import user_service
from utils.database import DatabaseError  # noqa: F401  (kept for callers catching service errors)
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Tracks the logged-in user in the attribute current_user."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        ok, error = validator.validate_student_id(student_id)
        if not ok:
            return False, error
        ok, error = validator.validate_password(password)
        if not ok:
            return False, error

        sid = str(student_id).strip()
        user = user_service.get_user_by_id(sid)
        if user is None or not hmac.compare_digest(user.password, encryptor.md5_hash(password)):
            log_operation("LOGIN_FAILED", sid, "Invalid credentials")
            return False, "Invalid student ID or password."

        self.current_user = user
        log_operation("LOGIN", user, "Login successful")
        role = "administrator" if user.is_administrator else "regular user"
        return True, f"Login successful. Welcome, {user.name} ({role})."

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user, "Logged out")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user.is_administrator


auth_service = AuthService()
