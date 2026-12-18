"""Authentication and session management."""
import hmac

from models.user import User
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator

INVALID_CREDENTIALS = "Invalid student ID or password."


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        student_id = (student_id or "").strip()
        password = password or ""
        valid, _ = validator.validate_student_id(student_id)
        if not valid or not password:
            return False, INVALID_CREDENTIALS
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (student_id,))
        if not rows:
            log_operation("LOGIN_FAILED", student_id, "unknown student ID")
            return False, INVALID_CREDENTIALS
        user = User.from_row(rows[0])
        expected = (user.password or "").lower().encode("utf-8")
        actual = encryptor.md5_hash(password).encode("utf-8")
        if not hmac.compare_digest(expected, actual):
            log_operation("LOGIN_FAILED", student_id, "wrong password")
            return False, INVALID_CREDENTIALS
        self.current_user = user
        log_operation("LOGIN", user.student_id, f"role={user.role_name}")
        return True, f"Login successful. Welcome, {user.name}!"

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.student_id, "session ended")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user.admin

    def operator_id(self):
        return self.current_user.student_id if self.current_user is not None else "system"

    def require_login(self):
        if not self.is_logged_in():
            return False, "You must log in first to use this function."
        return True, ""

    def require_admin(self):
        ok, message = self.require_login()
        if not ok:
            return ok, message
        if not self.is_admin():
            return False, "This function is restricted to administrators."
        return True, ""


auth_service = AuthService()
