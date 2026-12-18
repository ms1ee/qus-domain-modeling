"""Authentication service: login, logout and current session state."""
import hmac

from services.common import clean_text
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation


class AuthService:
    """Holds the logged-in user for the current session."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Verify credentials. Returns (bool success, str message)."""
        sid = clean_text(student_id)
        if not sid or not password:
            return False, "Student ID and password are required."
        rows = db_manager.execute_query(
            "SELECT StudentId, Name, Password, IsAdmin, tel FROM user WHERE StudentId = ?", (sid,)
        )
        if not rows:
            log_operation("login failed", sid, "unknown student ID")
            return False, "Invalid student ID or password."
        row = rows[0]
        supplied = encryptor.md5_hash(password).encode("utf-8")
        stored = str(row["Password"]).encode("utf-8")
        if not hmac.compare_digest(stored, supplied):
            log_operation("login failed", sid, "incorrect password")
            return False, "Invalid student ID or password."
        self.current_user = {
            "StudentId": row["StudentId"],
            "Name": row["Name"],
            "IsAdmin": int(row["IsAdmin"] or 0),
            "tel": row["tel"],
        }
        log_operation("login", sid, "success")
        return True, f"Login successful. Welcome, {row['Name']}!"

    def logout(self):
        """End the current session."""
        if self.current_user is not None:
            log_operation("logout", self.current_user["StudentId"], "session ended")
        self.current_user = None
        return True

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user["IsAdmin"] == 1

    def current_student_id(self):
        return self.current_user["StudentId"] if self.current_user else None


auth_service = AuthService()
