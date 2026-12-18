"""Authentication service: login, logout and current-user tracking."""
import hmac

from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Keeps track of the logged-in user."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Authenticate a user. Returns (bool success, str message)."""
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return False, msg
        if password is None or str(password) == "":
            return False, "Password cannot be empty."
        sid = str(student_id).strip()
        user = user_service.get_user_by_id(sid)
        if user is None or not hmac.compare_digest(user.password or "",
                                                   encryptor.md5_hash(password)):
            log_operation("LOGIN_FAILED", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("LOGIN", sid, f"role={user.role_name}")
        return True, f"Login successful. Welcome, {user.name}! ({user.role_name})"

    def logout(self):
        """Log out the current user."""
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.student_id, "session ended")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user.is_administrator

    def operator_id(self):
        """Identifier of the operator for audit logs."""
        return self.current_user.student_id if self.current_user else "system"

    def refresh_current_user(self):
        """Reload the current user from the database (e.g. after a role change)."""
        if self.current_user is None:
            return
        refreshed = user_service.get_user_by_id(self.current_user.student_id)
        self.current_user = refreshed


auth_service = AuthService()
