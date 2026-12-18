"""Authentication: login, logout and the currently logged-in user."""
import hmac

from models.user import User
from utils.database import DB_ERROR_MESSAGE, db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import clean_text


class AuthService:
    """Keeps track of the logged-in user (current_user is None when logged out)."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Verify credentials. Returns (bool success, str message)."""
        sid = clean_text(student_id)
        pwd = "" if password is None else str(password)
        if not sid or not pwd:
            return False, "Student ID and password are required."
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except Exception as exc:
            log_error("login", str(exc))
            return False, DB_ERROR_MESSAGE
        if not rows:
            log_operation("login_failed", sid, "Unknown student ID")
            return False, "Invalid student ID or password."
        user = User.from_row(rows[0])
        if not hmac.compare_digest(user.password, encryptor.md5_hash(pwd)):
            log_operation("login_failed", sid, "Wrong password")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("login", sid, f"Login success as {user.role}")
        return True, f"Welcome, {user.name}! You are logged in as {user.role}."

    def logout(self) -> None:
        """Log the current user out."""
        if self.current_user is not None:
            log_operation("logout", self.current_user.student_id, "Logout")
        self.current_user = None

    def is_logged_in(self) -> bool:
        return self.current_user is not None

    def is_admin(self) -> bool:
        return self.current_user is not None and bool(self.current_user.is_admin)

    def actor_id(self) -> str:
        """Identifier of the current actor for audit logs."""
        return self.current_user.student_id if self.current_user is not None else "system"


auth_service = AuthService()
