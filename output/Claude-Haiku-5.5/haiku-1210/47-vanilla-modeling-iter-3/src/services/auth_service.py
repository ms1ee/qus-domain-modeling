"""Authentication and session management."""
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import clean_text


def is_admin_user(user):
    """True if a user row (dict) has the administrator flag set."""
    if not user:
        return False
    try:
        return int(user.get("IsAdmin") or 0) == 1
    except (TypeError, ValueError):
        return False


class AuthService:
    """Keeps track of the logged-in user for the current session."""

    def __init__(self):
        self.current_user = None  # dict without the Password field, or None

    def login(self, student_id, password):
        """Verify credentials. Returns (success, message)."""
        student_id = clean_text(student_id)
        if not student_id or not password:
            return False, "Student ID and password are required."
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (student_id,))
        if not rows or rows[0]["Password"] != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", student_id, "invalid credentials")
            return False, "Invalid student ID or password."
        user = rows[0]
        self.current_user = {key: value for key, value in user.items() if key != "Password"}
        log_operation("LOGIN", student_id, "login successful")
        return True, f"Login successful. Welcome, {user['Name']}!"

    def logout(self):
        """End the current session."""
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.get("StudentId"), "logout")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.is_logged_in() and is_admin_user(self.current_user)

    def current_student_id(self):
        return self.current_user["StudentId"] if self.current_user else None

    def refresh_current_user(self):
        """Reload the logged-in user's record (e.g. after a privilege change)."""
        if self.current_user is None:
            return
        rows = db_manager.execute_query(
            "SELECT * FROM user WHERE StudentId = ?", (self.current_user["StudentId"],)
        )
        if rows:
            self.current_user = {k: v for k, v in rows[0].items() if k != "Password"}
        else:
            self.current_user = None


auth_service = AuthService()
