"""Authentication: login, logout and the currently logged-in user."""
import hmac
import sqlite3

from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Authenticate a user. Returns (success, message)."""
        ok, _ = validator.validate_student_id(student_id)
        if not ok or not password:
            log_operation("LOGIN_FAILED", "unknown", "malformed credentials")
            return False, "Invalid student ID or password."
        try:
            user = user_service.get_user_by_id(student_id)
        except sqlite3.Error as exc:
            log_error("LOGIN", str(exc))
            return False, "Login is temporarily unavailable due to a database error."
        expected = encryptor.md5_hash(password)
        stored = (user.password or "") if user is not None else ""
        if user is None or not hmac.compare_digest(stored.encode("utf-8"), expected.encode("utf-8")):
            log_operation("LOGIN_FAILED", str(student_id).strip(), "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("LOGIN", user, "successful login")
        return True, f"Login successful. Welcome, {user.name}!"

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user, "logged out")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user.is_admin_user


auth_service = AuthService()
