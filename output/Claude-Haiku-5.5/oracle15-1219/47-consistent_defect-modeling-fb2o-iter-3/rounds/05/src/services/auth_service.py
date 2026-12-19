"""Authentication: login, logout and current session state."""
import hmac

from models.entities import User
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation


class AuthService:
    """Holds the logged-in user for the current session."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Verify credentials. Returns (bool success, str message)."""
        sid = "" if student_id is None else str(student_id).strip()
        if not sid or not password:
            return False, "Student ID and password are required."
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return False, "Login is temporarily unavailable due to a system error."
        if not rows:
            log_operation("login_failed", sid, "unknown student ID")
            return False, "Invalid student ID or password."
        user = User.from_row(rows[0])
        if not hmac.compare_digest(user.password, encryptor.md5_hash(password)):
            log_operation("login_failed", sid, "wrong password")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("login", sid, f"login success; role={user.role_name}")
        return True, f"Welcome, {user.name}! ({user.role_name})"

    def logout(self) -> None:
        """End the current session."""
        if self.current_user is not None:
            log_operation("logout", self.current_user.student_id, "logout")
        self.current_user = None

    def is_logged_in(self) -> bool:
        return self.current_user is not None

    def is_admin(self) -> bool:
        return self.current_user is not None and self.current_user.is_administrator

    def operator_id(self) -> str:
        """Student ID of the operator for audit logging."""
        return self.current_user.student_id if self.current_user else "system"


auth_service = AuthService()
