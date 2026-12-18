"""Authentication service: login, logout and the current session."""

from typing import Optional, Tuple

from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation


class AuthService:
    """Holds the logged-in user session."""

    def __init__(self) -> None:
        self.current_user: Optional[dict] = None

    def login(self, student_id, password) -> Tuple[bool, str]:
        student_id = str(student_id or "").strip()
        password = str(password or "")
        if not student_id or not password:
            return False, "Student ID and password are required."
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (student_id,))
        if not rows or rows[0]["Password"] != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", student_id, "Invalid credentials")
            return False, "Invalid student ID or password."
        user = dict(rows[0])
        user.pop("Password", None)
        self.current_user = user
        role = "administrator" if self.is_admin() else "regular user"
        log_operation("LOGIN", student_id, f"Logged in as {role}")
        return True, f"Login successful. Welcome, {user['Name']} ({role})."

    def logout(self) -> None:
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user["StudentId"], "User logged out")
        self.current_user = None

    def is_logged_in(self) -> bool:
        return self.current_user is not None

    def is_admin(self) -> bool:
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1

    def refresh_current_user(self) -> None:
        """Reload the session user from the database (e.g. after a role change)."""
        if self.current_user is None:
            return
        rows = db_manager.execute_query(
            "SELECT * FROM user WHERE StudentId = ?", (self.current_user["StudentId"],)
        )
        if rows:
            user = dict(rows[0])
            user.pop("Password", None)
            self.current_user = user
        else:
            self.current_user = None


auth_service = AuthService()
