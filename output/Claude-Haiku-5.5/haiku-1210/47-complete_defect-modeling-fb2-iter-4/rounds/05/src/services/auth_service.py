"""Authentication service: login, logout, and session state."""
from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Holds the logged-in user in `current_user` (None when logged out)."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Verify credentials. Returns (success, message).

        Password strength rules apply only at registration; login checks only that a password was given.
        """
        sid = "" if student_id is None else str(student_id).strip()
        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return False, msg
        if password is None or not str(password).strip():
            return False, "Password cannot be empty."
        user = user_service.get_user_by_id(sid)
        if user is None or user["Password"] != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        role = "administrator" if self.is_admin() else "user"
        log_operation("LOGIN", sid, f"role={role}")
        return True, f"Login successful. Welcome, {user['Name']}!"

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.get("StudentId"), "session ended")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1


auth_service = AuthService()
