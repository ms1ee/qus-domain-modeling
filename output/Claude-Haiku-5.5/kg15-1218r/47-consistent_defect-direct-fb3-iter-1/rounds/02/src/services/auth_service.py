"""Login, logout and current session state."""
import hmac

from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Manages the logged-in user session."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Authenticate a user. Returns (success, message)."""
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return False, msg
        if password is None or str(password) == "":
            return False, "Password cannot be empty."
        sid = str(student_id).strip()
        try:
            rows = db_manager.execute_query(
                "SELECT StudentId, Name, Password, IsAdmin, tel FROM user WHERE StudentId = ?", (sid,)
            )
        except DatabaseError:
            return False, "Login is temporarily unavailable. Please try again later."

        if not rows or not hmac.compare_digest(rows[0]["Password"], encryptor.md5_hash(password)):
            log_operation("login_failed", sid, "invalid credentials")
            return False, "Invalid student ID or password."

        row = rows[0]
        self.current_user = {
            "StudentId": row["StudentId"],
            "Name": row["Name"],
            "IsAdmin": int(row["IsAdmin"] or 0),
            "tel": row["tel"],
        }
        log_operation("login", sid, "login success")
        return True, f"Welcome, {row['Name']}!"

    def logout(self):
        """End the current session."""
        if self.current_user is not None:
            log_operation("logout", self.current_user["StudentId"], "logout")
        self.current_user = None
        return True, "You have been logged out."

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user.get("IsAdmin") == 1

    def current_actor(self):
        """Identifier of the operator for logging purposes."""
        if self.current_user is None:
            return "anonymous"
        return self.current_user["StudentId"]


auth_service = AuthService()
