"""Authentication: login, logout and role checks."""

import hmac

from models.user import User
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation


class AuthService:
    def __init__(self) -> None:
        self.current_user: User | None = None

    def login(self, student_id, password) -> tuple[bool, str]:
        sid = str(student_id or "").strip()
        if not sid:
            return False, "Student ID cannot be empty."
        if not password:
            return False, "Password cannot be empty."
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        if not rows:
            log_operation("LOGIN_FAILED", sid, "unknown student ID")
            return False, "Invalid student ID or password."
        user = User.from_row(rows[0])
        if not hmac.compare_digest(user.password, encryptor.md5_hash(password)):
            log_operation("LOGIN_FAILED", sid, "wrong password")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("LOGIN", sid, f"role={user.role_name}")
        return True, f"Login successful. Welcome, {user.name}!"

    def logout(self) -> None:
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.student_id, "session ended")
        self.current_user = None

    def is_logged_in(self) -> bool:
        return self.current_user is not None

    def is_admin(self) -> bool:
        return self.current_user is not None and self.current_user.admin

    def require_admin(self) -> bool:
        """Permission check used by the menus before administrator operations."""
        return self.is_admin()


def current_operator() -> str:
    """Student ID of the logged-in user, used for audit logs."""
    user = auth_service.current_user
    return user.student_id if user is not None else "system"


auth_service = AuthService()
