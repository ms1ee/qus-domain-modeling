"""Authentication service: login, logout and current session state."""

from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from models.user import User


class AuthService:
    """Keeps track of the logged-in user in `current_user`."""

    def __init__(self) -> None:
        self.current_user = None

    def login(self, student_id, password):
        """Check credentials. Returns (success, message)."""
        sid = (student_id or "").strip()
        if not sid or not password:
            return False, "Student ID and password are required."
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        if not rows:
            log_operation("LOGIN_FAILED", sid, "unknown student ID")
            return False, "Invalid student ID or password."
        user = User.from_row(rows[0])
        if user.password != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", sid, "wrong password")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("LOGIN", sid, f"role={user.role_name}")
        return True, f"Login successful. Welcome, {user.name}!"

    def logout(self) -> None:
        """End the current session."""
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.student_id, "session ended")
        self.current_user = None

    def is_logged_in(self) -> bool:
        return self.current_user is not None

    def is_admin(self) -> bool:
        return self.current_user is not None and self.current_user.admin


auth_service = AuthService()
