"""Authentication: login, logout and current session state."""

from models.entities import User
from utils.database import DB_ERRORS, db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import clean_text


class AuthService:
    """Keeps track of the logged-in user."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Authenticate a user against the stored MD5 hash. Returns (success, message)."""
        sid = clean_text(student_id)
        if not sid:
            return False, "Student ID cannot be empty."
        if not password:
            return False, "Password cannot be empty."
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except DB_ERRORS as exc:
            log_error("login", str(exc))
            return False, "Login is unavailable because of a database error."
        if not rows:
            log_operation("login_failed", sid, "unknown student ID")
            return False, "Invalid student ID or password."
        user = User.from_row(rows[0])
        if user.password.lower() != encryptor.md5_hash(password):
            log_operation("login_failed", sid, "wrong password")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("login", user, "login succeeded")
        return True, f"Welcome, {user.name}! You are logged in as {user.role_label.lower()}."

    def logout(self) -> None:
        """Clear the current session."""
        if self.current_user is not None:
            log_operation("logout", self.current_user, "logged out")
        self.current_user = None

    def is_logged_in(self) -> bool:
        return self.current_user is not None

    def is_admin(self) -> bool:
        return self.current_user is not None and self.current_user.is_administrator

    def operator_id(self) -> str:
        """Identifier of the operator for audit logs."""
        return self.current_user.student_id if self.current_user else "system"


auth_service = AuthService()
