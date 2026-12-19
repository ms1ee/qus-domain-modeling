"""Login, logout and privilege checks for the current session."""
from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Keeps track of the logged-in user (None when logged out)."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return False, msg
        ok, msg = validator.validate_password(password)
        if not ok:
            return False, msg

        sid = student_id.strip()
        user = user_service.get_user_by_id(sid)
        if user is None or user.get("Password") != encryptor.md5_hash(password):
            log_operation("login_failed", sid, "invalid credentials")
            return False, "Invalid student ID or password."

        self.current_user = {key: value for key, value in user.items() if key != "Password"}
        log_operation("login", sid, "success")
        return True, f"Welcome, {user['Name']}!"

    def logout(self):
        if self.current_user is not None:
            log_operation("logout", self.current_user.get("StudentId"), "session ended")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1


auth_service = AuthService()
