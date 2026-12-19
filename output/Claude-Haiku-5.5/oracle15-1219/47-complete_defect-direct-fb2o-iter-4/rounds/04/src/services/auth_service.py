"""Authentication service: login, logout and the current session."""
from services.user_service import user_service
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        ok, message = validator.validate_student_id(student_id)
        if not ok:
            return False, message
        # Login only requires a non-empty password; strength rules apply to new passwords.
        if password is None or not str(password).strip():
            return False, "Password cannot be empty."
        sid = student_id.strip()
        user = user_service.authenticate(sid, password)
        if user is None:
            log_operation("LOGIN_FAILED", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        role = "administrator" if user.is_admin else "regular user"
        log_operation("LOGIN", sid, f"role={role}")
        return True, f"Login successful. Welcome, {user.name}! ({user.role})"

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.student_id, "session ended")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return bool(self.current_user is not None and self.current_user.is_admin)


auth_service = AuthService()
