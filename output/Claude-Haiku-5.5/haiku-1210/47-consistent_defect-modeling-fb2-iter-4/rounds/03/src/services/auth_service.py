"""Login, logout and role checks."""
import hmac

from services.common import clean
from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Tracks the logged-in user for the current session."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        sid = clean(student_id)
        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return False, msg
        if not password:
            return False, "Password cannot be empty."
        user = user_service.get_user_by_id(sid)
        expected = (user.password_hash or "") if user is not None else ""
        if user is None or not hmac.compare_digest(expected, encryptor.md5_hash(password)):
            log_operation("LOGIN_FAILED", sid, "invalid student ID or password")
            return False, "Invalid student ID or password."
        self.current_user = user
        role = "administrator" if user.is_administrator else "regular user"
        log_operation("LOGIN", sid, f"login success as {role}")
        return True, f"Login successful. Welcome, {user.name} ({role})."

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.student_id, "logout")
        self.current_user = None

    def is_logged_in(self) -> bool:
        return self.current_user is not None

    def is_admin(self) -> bool:
        return self.is_logged_in() and self.current_user.is_administrator


auth_service = AuthService()
