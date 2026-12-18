"""Login, logout and session state."""
import hmac

from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Manages the currently logged-in user."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Authenticate a user. Returns (success, message)."""
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return False, msg
        if password is None or password == "":
            return False, "Password cannot be empty."
        sid = str(student_id).strip()
        try:
            rows = db_manager.execute_query(
                "SELECT StudentId, Name, Password, IsAdmin, tel FROM user WHERE StudentId = ?", (sid,)
            )
        except DatabaseError:
            return False, "Login is unavailable because of a database error."
        digest = encryptor.md5_hash(password)
        if not rows or not hmac.compare_digest(rows[0]["Password"], digest):
            log_operation("login_failed", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        user = rows[0]
        user.pop("Password", None)
        self.current_user = user
        role = "administrator" if int(user["IsAdmin"] or 0) == 1 else "regular user"
        log_operation("login", sid, f"role={role}")
        return True, f"Welcome, {user['Name']}!"

    def logout(self):
        """End the current session."""
        if self.current_user is not None:
            log_operation("logout", self.current_user["StudentId"], "session ended")
        self.current_user = None
        return True

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1

    def current_student_id(self):
        return self.current_user["StudentId"] if self.current_user else None


auth_service = AuthService()
