"""Authentication and session management."""
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Tracks the logged-in user. current_user is a user row dict, or None when logged out."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return False, msg
        if not password:
            return False, "Password cannot be empty."
        sid = str(student_id).strip()
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        if not rows or rows[0]["Password"] != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = rows[0]
        role = "administrator" if self.is_admin() else "regular user"
        log_operation("LOGIN", sid, f"login success ({role})")
        return True, f"Login successful. Welcome, {rows[0]['Name']}!"

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user["StudentId"], "logout")
        self.current_user = None

    def is_logged_in(self) -> bool:
        return self.current_user is not None

    def is_admin(self) -> bool:
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1


auth_service = AuthService()
