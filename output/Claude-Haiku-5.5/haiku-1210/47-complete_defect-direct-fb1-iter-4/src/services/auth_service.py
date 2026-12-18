"""Authentication: login, logout and the current session."""

from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Holds the logged-in user. ``current_user`` is None when logged out."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        sid = "" if student_id is None else str(student_id).strip()
        valid_format, _ = validator.validate_student_id(sid)
        if not valid_format or not password:
            log_operation("LOGIN_FAILED", sid or "unknown", "invalid input format")
            return False, "Invalid student ID or password."

        user = user_service.get_user_by_id(sid)
        if user is None or user["Password"] != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", sid, "incorrect credentials")
            return False, "Invalid student ID or password."

        self.current_user = {key: value for key, value in user.items() if key != "Password"}
        log_operation("LOGIN", sid, "login successful")
        role = "administrator" if self.is_admin() else "regular user"
        return True, f"Login successful. Welcome, {user['Name']} ({role})."

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.get("StudentId"), "logged out")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        if not self.current_user:
            return False
        return int(self.current_user.get("IsAdmin") or 0) == 1


auth_service = AuthService()


def current_actor():
    """Return the student ID of the logged-in user, or 'system' when nobody is logged in."""
    user = auth_service.current_user
    return user["StudentId"] if user else "system"
