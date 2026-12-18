"""Authentication service: login, logout and the current session."""
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Verify credentials. Returns (bool success, str message)."""
        ok, error = validator.validate_student_id(student_id)
        if not ok:
            return False, error
        sid = str(student_id).strip()
        if not password:
            return False, "Password cannot be empty."
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        if not rows:
            log_operation("LOGIN_FAILED", sid, "Unknown student ID")
            return False, "Invalid student ID or password."
        user = rows[0]
        if user["Password"] != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", sid, "Wrong password")
            return False, "Invalid student ID or password."
        self.current_user = user
        role = "administrator" if self.is_admin() else "regular user"
        log_operation("LOGIN", sid, f"Login successful as {role}")
        return True, f"Welcome, {user['Name']}!"

    def logout(self):
        """End the current session."""
        if self.current_user is not None:
            log_operation("LOGOUT", self.actor_id(), "User logged out")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        if self.current_user is None:
            return False
        try:
            return int(self.current_user.get("IsAdmin") or 0) == 1
        except (TypeError, ValueError):
            return False

    def actor_id(self):
        """Student ID of the logged-in user, used for audit logging."""
        if self.current_user is None:
            return "anonymous"
        return str(self.current_user.get("StudentId"))

    def refresh_current_user(self):
        """Reload the logged-in user's record from the database."""
        if self.current_user is None:
            return
        rows = db_manager.execute_query(
            "SELECT * FROM user WHERE StudentId = ?", (str(self.current_user.get("StudentId")),)
        )
        if rows:
            self.current_user = rows[0]


auth_service = AuthService()
