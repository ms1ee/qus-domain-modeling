"""Authentication: login, logout and the current session state."""
import hmac

from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import clean_text, validator


class AuthService:
    """Holds the logged-in user (current_user is None when logged out)."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Authenticate a user. Returns (success, message)."""
        sid = clean_text(student_id)
        ok, _ = validator.validate_student_id(sid)
        if not ok:
            return False, "Invalid student ID or password."
        user = user_service.get_user_by_id(sid)
        if user is None:
            log_operation("login failed", sid, "unknown student ID")
            return False, "Invalid student ID or password."
        supplied_hash = encryptor.md5_hash(password or "")
        if not hmac.compare_digest(user.password, supplied_hash):
            log_operation("login failed", sid, "wrong password")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("login", user.student_id, f"login success, role={user.role_name}")
        return True, f"Welcome, {user.name}! Role: {user.role_name}."

    def logout(self):
        if self.current_user is not None:
            log_operation("logout", self.current_user.student_id, "session ended")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user.is_administrator

    def current_student_id(self):
        return self.current_user.student_id if self.current_user else "anonymous"


auth_service = AuthService()


def operator_id():
    """Student ID of the user performing the current operation (for logs)."""
    return auth_service.current_student_id()
