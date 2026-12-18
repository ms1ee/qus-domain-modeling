"""Authentication: login, logout and the current session."""
import hmac

from models.user import User
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import normalize, validator


class AuthService:
    """Keeps track of the logged-in user."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Authenticate a user. Returns (bool success, str message)."""
        sid = normalize(student_id)
        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return False, msg
        ok, msg = validator.validate_password(password)
        if not ok:
            return False, msg

        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        user = User.from_row(rows[0]) if rows else None
        if user is None or not hmac.compare_digest(
            str(user.password or ""), encryptor.md5_hash(password)
        ):
            log_operation("LOGIN_FAILED", sid, "invalid credentials")
            return False, "Invalid student ID or password."

        self.current_user = user
        role = "administrator" if user.is_admin_user else "regular user"
        log_operation("LOGIN", sid, f"role={role}")
        return True, f"Login successful. Welcome, {user.name} ({role})."

    def logout(self):
        """End the current session."""
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.student_id, "session ended")
        self.current_user = None
        return True

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user.is_admin_user

    def actor_id(self):
        """Identifier of the current actor for audit logs."""
        return self.current_user.student_id if self.current_user else "system"


auth_service = AuthService()
