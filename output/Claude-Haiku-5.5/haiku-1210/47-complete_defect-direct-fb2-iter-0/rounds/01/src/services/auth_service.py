"""Authentication and session management."""
import hmac

from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation


class AuthService:
    """Holds the currently logged-in user (current_user is None when logged out)."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Verify credentials against the MD5 hash stored in the database. Returns (bool, str)."""
        sid = "" if student_id is None else str(student_id).strip()
        if not sid or password is None:
            return False, "Invalid student ID or password."
        rows = db_manager.execute_query(
            "SELECT StudentId, Name, Password, IsAdmin, tel, CreateTime, UpdateTime "
            "FROM user WHERE StudentId = ?",
            (sid,),
        )
        if not rows:
            log_operation("LOGIN_FAILED", sid, "unknown account")
            return False, "Invalid student ID or password."
        row = rows[0]
        stored = str(row["Password"]).encode("utf-8")
        supplied = encryptor.md5_hash(password).encode("utf-8")
        if not hmac.compare_digest(stored, supplied):
            log_operation("LOGIN_FAILED", sid, "wrong password")
            return False, "Invalid student ID or password."
        self.current_user = {
            "StudentId": row["StudentId"],
            "Name": row["Name"],
            "IsAdmin": int(row["IsAdmin"] or 0),
            "tel": row["tel"],
            "CreateTime": row["CreateTime"],
            "UpdateTime": row["UpdateTime"],
        }
        log_operation("LOGIN", sid, "success")
        return True, f"Login successful. Welcome, {row['Name']}!"

    def logout(self):
        """End the current session."""
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.get("StudentId"), "session ended")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin", 0)) == 1


auth_service = AuthService()


def current_operator_id():
    """Return the logged-in student ID for audit logging, or 'system' when nobody is logged in."""
    user = auth_service.current_user
    if user is None:
        return "system"
    return user.get("StudentId", "system")
