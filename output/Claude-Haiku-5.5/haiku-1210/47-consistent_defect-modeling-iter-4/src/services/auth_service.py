"""Authentication service: login, logout and the currently logged-in user."""
import hmac

from models.user import User
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Keeps track of the logged-in user (``current_user`` is None when logged out)."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Verify credentials. Returns (success, message)."""
        valid_id, _ = validator.validate_student_id(student_id)
        if not valid_id or not password:
            log_operation("login_failed", None, "malformed credentials")
            return False, "Invalid student ID or password."
        sid = student_id.strip()
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return False, "Login is temporarily unavailable. Please try again later."
        if not rows:
            log_operation("login_failed", None, "unknown account")
            return False, "Invalid student ID or password."
        user = User.from_row(rows[0])
        if not hmac.compare_digest(user.password_hash, encryptor.md5_hash(password)):
            log_operation("login_failed", user.student_id, "wrong password")
            return False, "Invalid student ID or password."
        self.current_user = user
        role = "administrator" if user.is_administrator else "regular user"
        log_operation("login", user.student_id, f"role={role}")
        return True, f"Login successful. Welcome, {user.name}!"

    def logout(self):
        """Log out the current user."""
        if self.current_user is not None:
            log_operation("logout", self.current_user.student_id, "logout")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user.is_administrator


auth_service = AuthService()


def current_operator():
    """Student ID of the logged-in user, or None."""
    return auth_service.current_user.student_id if auth_service.current_user else None
