"""Login authentication and session state."""
from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator
from services.common import clean


class AuthService:
    """Holds the currently logged-in user (current_user is None when logged out)."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        sid = clean(student_id)
        ok, _ = validator.validate_student_id(sid)
        if not ok or not password:
            log_operation("login_failed", sid or "unknown", "malformed credentials")
            return False, "Invalid student ID or password."
        user = user_service.get_user_by_id(sid)
        if user is None or user.password != encryptor.md5_hash(password):
            log_operation("login_failed", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        role = "administrator" if user.is_admin else "regular user"
        log_operation("login", user.student_id, f"role={role}")
        return True, f"Login successful. Welcome, {user.name}!"

    def logout(self):
        if self.current_user is not None:
            log_operation("logout", self.current_user.student_id, "session ended")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user.is_admin

    def refresh_current_user(self):
        """Reload the logged-in user's record from the database."""
        if self.current_user is not None:
            refreshed = user_service.get_user_by_id(self.current_user.student_id)
            self.current_user = refreshed


auth_service = AuthService()
