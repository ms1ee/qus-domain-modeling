"""Authentication and session management."""
import hmac
import sqlite3

from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Authenticate a user. Returns (success, message)."""
        sid = (student_id or "").strip()
        if not sid or not password:
            return False, "Student ID and password are required."
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except sqlite3.Error:
            return False, "Login failed due to a database error. Please try again later."
        if not rows:
            log_operation("login_failed", sid, "unknown student ID")
            return False, "Invalid student ID or password."
        user = rows[0]
        if not hmac.compare_digest(str(user["Password"]), encryptor.md5_hash(password)):
            log_operation("login_failed", sid, "wrong password")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("login", sid, "login succeeded")
        return True, f"Welcome, {user['Name']}!"

    def logout(self):
        """Clear the current session. Returns True."""
        if self.current_user is not None:
            log_operation("logout", self.current_user["StudentId"], "logout")
        self.current_user = None
        return True

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1

    def actor_id(self):
        """Student ID of the logged-in user, used for logging."""
        return self.current_user["StudentId"] if self.current_user else "anonymous"

    def refresh_current_user(self):
        """Reload the current user's record (e.g. after a permission change)."""
        if self.current_user is None:
            return False
        try:
            rows = db_manager.execute_query(
                "SELECT * FROM user WHERE StudentId = ?", (self.current_user["StudentId"],)
            )
        except sqlite3.Error as exc:
            log_error("refresh_current_user", str(exc))
            return False
        if not rows:
            self.logout()
            return False
        self.current_user = rows[0]
        return True


auth_service = AuthService()
