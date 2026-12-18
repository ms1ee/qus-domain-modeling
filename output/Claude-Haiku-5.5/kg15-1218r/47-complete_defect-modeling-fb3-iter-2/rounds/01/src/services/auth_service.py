"""Authentication service: login, logout and the current session."""
from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Tracks the logged-in user. current_user is None when logged out."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return False, msg
        ok, msg = validator.validate_password(password)
        if not ok:
            return False, msg

        sid = str(student_id).strip()
        user = user_service.get_user_by_id(sid)
        if user is None or user["Password"] != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", sid, "invalid credentials")
            return False, "Invalid student ID or password."

        self.current_user = user
        role = "administrator" if self.is_admin() else "regular user"
        log_operation("LOGIN", sid, f"logged in as {role}")
        return True, f"Welcome back, {user['Name']}!"

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user["StudentId"], "logged out")
        self.current_user = None
        return True

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1


auth_service = AuthService()
