"""Authentication: login, logout and the current session user."""
import hmac

from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Holds the logged-in user (current_user is None when logged out)."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Authenticate a user. Returns (success, message)."""
        # Imported lazily to avoid a circular import (user_service imports this module).
        from services.user_service import user_service

        valid, _ = validator.validate_student_id(student_id)
        if not valid or not password:
            log_operation("LOGIN_FAILED", str(student_id or "unknown"), "Malformed login attempt")
            return False, "Invalid student ID or password."
        user = user_service.get_user_by_id(student_id)
        if user is None or not hmac.compare_digest(user.password or "", encryptor.md5_hash(password)):
            log_operation("LOGIN_FAILED", student_id, "Failed login attempt")
            return False, "Invalid student ID or password."
        self.current_user = user
        role = "administrator" if user.is_administrator else "regular user"
        log_operation("LOGIN", student_id, f"Logged in as {role}")
        return True, f"Welcome, {user.name}! You are logged in as {role}."

    def logout(self):
        """Log out the current user."""
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.student_id, "Logged out")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user.is_administrator


auth_service = AuthService()


def current_operator_id():
    """Return the student ID of the logged-in operator, or 'anonymous'."""
    user = auth_service.current_user
    return user.student_id if user is not None else "anonymous"
