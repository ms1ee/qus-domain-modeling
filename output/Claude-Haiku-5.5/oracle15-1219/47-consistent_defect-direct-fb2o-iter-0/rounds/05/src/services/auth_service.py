"""Authentication: login, logout and current session state."""
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Manages the logged-in user session."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Verify credentials. Returns (bool success, str message)."""
        valid, error = validator.validate_student_id(student_id)
        if not valid:
            return False, error
        sid = str(student_id).strip()
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        if not rows:
            log_operation("user login failed", sid, "unknown student ID")
            return False, "Invalid student ID or password."
        user = rows[0]
        if user["Password"] != encryptor.md5_hash(password):
            log_operation("user login failed", sid, "wrong password")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("user login", sid, "login successful")
        role = "administrator" if user["IsAdmin"] == 1 else "regular user"
        return True, f"Welcome, {user['Name']}! You are logged in as {role}."

    def logout(self):
        """Clear the current session."""
        if self.current_user is not None:
            log_operation("user logout", self.current_user["StudentId"], "logout")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user.get("IsAdmin") == 1

    def current_actor_id(self):
        """Student ID of the logged-in user, or 'anonymous' for log entries."""
        if self.current_user is None:
            return "anonymous"
        return self.current_user["StudentId"]


auth_service = AuthService()
