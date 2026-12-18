"""Authentication service: login, logout and session state."""
import hmac

from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Holds the logged-in user (current_user) and verifies credentials."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        sid = "" if student_id is None else str(student_id).strip()
        ok, err = validator.validate_student_id(sid)
        if not ok:
            return False, err
        ok, err = validator.validate_password(password)
        if not ok:
            return False, err
        user = user_service.get_user_by_id(sid)
        digest = encryptor.md5_hash(password)
        if user is None or not hmac.compare_digest(user.password.encode("utf-8"), digest.encode("utf-8")):
            log_operation("login_failed", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        role = "administrator" if user.is_administrator else "regular user"
        log_operation("login", sid, f"role={role}")
        return True, f"Login successful. Welcome, {user.name} ({role})."

    def logout(self):
        if self.current_user is not None:
            log_operation("logout", self.current_user.student_id, "session ended")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user.is_administrator


auth_service = AuthService()
