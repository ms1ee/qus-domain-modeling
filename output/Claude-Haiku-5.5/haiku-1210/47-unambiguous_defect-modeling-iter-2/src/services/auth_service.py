"""Authentication: login, logout, and the currently logged-in user."""
import hmac

from models.entities import User
from utils.database import db_manager, DatabaseError
from utils.encrypt import encryptor
from utils.logger import log_operation


class AuthService:
    """Tracks the logged-in user and verifies credentials."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        sid = "" if student_id is None else str(student_id).strip()
        if not sid or not password:
            return False, "Student ID and password are required."
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError as exc:
            return False, f"Login failed due to a database problem: {exc}"
        if not rows:
            log_operation("login_failed", sid, "Unknown student ID")
            return False, "Invalid student ID or password."
        user = User.from_row(rows[0])
        if not hmac.compare_digest(user.password, encryptor.md5_hash(password)):
            log_operation("login_failed", sid, "Wrong password")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("login", sid, f"Logged in as {user.role_name}")
        return True, f"Welcome, {user.name}! You are logged in as {user.role_name}."

    def logout(self) -> None:
        if self.current_user is not None:
            log_operation("logout", self.current_user, "Logged out")
        self.current_user = None

    def is_logged_in(self) -> bool:
        return self.current_user is not None

    def is_admin(self) -> bool:
        return self.current_user is not None and self.current_user.is_administrator


auth_service = AuthService()
