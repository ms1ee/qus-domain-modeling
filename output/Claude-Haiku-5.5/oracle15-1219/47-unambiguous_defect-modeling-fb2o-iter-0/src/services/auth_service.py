"""Authentication service: login, logout and current session state."""
import hmac

from models.entities import User
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Keeps track of the logged-in user (current_user is None when logged out)."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        sid = (student_id or "").strip()
        valid, _ = validator.validate_student_id(sid)
        if not valid or not password:
            log_operation("login_failed", sid or "unknown", "invalid input format")
            return False, "Invalid student ID or password."
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        if not rows:
            log_operation("login_failed", sid, "unknown account")
            return False, "Invalid student ID or password."
        user = User.from_row(rows[0])
        if not hmac.compare_digest(user.password, encryptor.md5_hash(password)):
            log_operation("login_failed", sid, "wrong password")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("login", sid, f"role={user.role_name}")
        return True, f"Login successful. Welcome, {user.name}! ({user.role_name})"

    def logout(self):
        if self.current_user is not None:
            log_operation("logout", self.current_user.student_id, "session ended")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user.is_administrator

    def current_actor(self):
        """Return the student ID of the logged-in user, or 'system' when nobody is logged in."""
        return self.current_user.student_id if self.current_user else "system"


auth_service = AuthService()
