"""Login session management."""
import hmac

from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Authenticates users and keeps track of the logged-in user."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        if not isinstance(student_id, str) or not isinstance(password, str):
            return False, "Invalid student ID or password."
        sid = student_id.strip()
        valid, _ = validator.validate_student_id(sid)
        if not valid or not password:
            log_operation("user_login_failed", sid or "unknown", "malformed credentials")
            return False, "Invalid student ID or password."

        user = user_service.get_user_by_id(sid)
        supplied_hash = encryptor.md5_hash(password)
        if user is None or not hmac.compare_digest(user.password, supplied_hash):
            log_operation("user_login_failed", sid, "invalid credentials")
            return False, "Invalid student ID or password."

        self.current_user = user
        log_operation("user_login", user.student_id, f"login succeeded, role={user.role_name}")
        return True, f"Login successful. Welcome, {user.name}!"

    def logout(self):
        if self.current_user is not None:
            log_operation("user_logout", self.current_user.student_id, "logged out")
        self.current_user = None
        return True

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user.is_administrator


auth_service = AuthService()
