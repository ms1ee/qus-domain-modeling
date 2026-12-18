"""Authentication and session management."""

import hmac

from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Tracks the logged-in user. current_user is None when logged out."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        sid = str(student_id or "").strip()
        ok, _ = validator.validate_student_id(sid)
        if not ok or not password:
            log_operation("LOGIN_FAILED", sid or "-", "malformed credentials")
            return False, "Invalid student ID or password."
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return False, "Login is unavailable because of a database error."
        if not rows:
            log_operation("LOGIN_FAILED", sid, "unknown account")
            return False, "Invalid student ID or password."
        expected = str(rows[0]["Password"])
        supplied = encryptor.md5_hash(password)
        if not hmac.compare_digest(expected, supplied):
            log_operation("LOGIN_FAILED", sid, "wrong password")
            return False, "Invalid student ID or password."
        user = dict(rows[0])
        user.pop("Password", None)
        self.current_user = user
        role = "administrator" if self.is_admin() else "regular user"
        log_operation("LOGIN", sid, f"logged in as {role}")
        return True, f"Login successful. Welcome, {user['Name']}!"

    def logout(self):
        if self.current_user:
            log_operation("LOGOUT", self.current_user.get("StudentId"), "logged out")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return bool(self.current_user) and int(self.current_user.get("IsAdmin") or 0) == 1

    def current_student_id(self):
        return self.current_user.get("StudentId") if self.current_user else None

    def refresh_current_user(self):
        """Reload the logged-in user's record from the database."""
        if not self.current_user:
            return
        rows = db_manager.execute_query(
            "SELECT * FROM user WHERE StudentId = ?", (self.current_user["StudentId"],)
        )
        if rows:
            user = dict(rows[0])
            user.pop("Password", None)
            self.current_user = user


auth_service = AuthService()
