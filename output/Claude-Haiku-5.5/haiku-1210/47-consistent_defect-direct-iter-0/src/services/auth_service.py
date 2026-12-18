"""Authentication service: login, logout and current-session information."""
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation


class AuthService:
    """Keeps the logged-in user for the current session."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Authenticate a user. Returns (bool success, str message)."""
        student_id = (student_id or "").strip()
        password = password or ""
        if not student_id or not password:
            return False, "Student ID and password are required."
        rows = db_manager.execute_query(
            "SELECT StudentId, Name, Password, IsAdmin, tel FROM user WHERE StudentId = ?",
            (student_id,),
        )
        if not rows or rows[0]["Password"] != encryptor.md5_hash(password):
            log_operation("login_failed", student_id, "invalid credentials")
            return False, "Invalid student ID or password."
        user = rows[0]
        user.pop("Password", None)
        self.current_user = user
        role = "administrator" if self.is_admin() else "regular user"
        log_operation("login", student_id, f"role={role}")
        return True, f"Login successful. Welcome, {user['Name']} ({role})."

    def logout(self):
        """Log out the current user."""
        if self.current_user is not None:
            log_operation("logout", self.current_user["StudentId"], "session ended")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return bool(self.current_user) and int(self.current_user.get("IsAdmin") or 0) == 1

    def actor_id(self):
        """Identifier of the operator used in log records."""
        return self.current_user["StudentId"] if self.current_user else "anonymous"

    def refresh_current_user(self):
        """Reload the logged-in user's record from the database."""
        if self.current_user is None:
            return
        rows = db_manager.execute_query(
            "SELECT StudentId, Name, IsAdmin, tel FROM user WHERE StudentId = ?",
            (self.current_user["StudentId"],),
        )
        if rows:
            self.current_user = rows[0]
        else:
            self.current_user = None


auth_service = AuthService()
