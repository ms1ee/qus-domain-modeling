"""Authentication: login, logout and current session state."""

from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import clean_text, validator


class AuthService:
    """Holds the logged-in user for the current session."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Verify credentials. Returns (bool success, str message)."""
        sid = clean_text(student_id)
        ok, error = validator.validate_student_id(sid)
        if not ok:
            return False, error
        if not password:
            return False, "Password cannot be empty."
        rows = db_manager.execute_query(
            "SELECT StudentId, Name, Password, IsAdmin, tel FROM user WHERE StudentId = ?", (sid,))
        if not rows or rows[0]["Password"] != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", sid, "invalid student ID or password")
            return False, "Invalid student ID or password."
        self.current_user = rows[0]
        role = "administrator" if self.is_admin() else "regular user"
        log_operation("LOGIN", sid, f"login success ({role})")
        return True, f"Welcome, {rows[0]['Name']}! Logged in as {role}."

    def logout(self):
        """End the current session."""
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_student_id(), "logout")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1

    def current_student_id(self):
        if self.current_user is None:
            return "anonymous"
        return self.current_user["StudentId"]

    def refresh_current_user(self):
        """Reload the logged-in user's record (e.g. after a privilege change)."""
        if self.current_user is None:
            return
        rows = db_manager.execute_query(
            "SELECT StudentId, Name, Password, IsAdmin, tel FROM user WHERE StudentId = ?",
            (self.current_user["StudentId"],))
        if rows:
            self.current_user = rows[0]
        else:
            self.current_user = None


auth_service = AuthService()
