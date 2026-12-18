"""Login, logout and the current session."""
import hmac

from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Authenticate a user. Returns (success, message)."""
        ok, error = validator.validate_student_id(student_id)
        if not ok:
            return False, error
        if password is None or str(password) == "":
            return False, "Password cannot be empty."
        sid = str(student_id).strip()
        user = user_service.get_user_by_id(sid)
        stored = (user.password or "") if user else ""
        if user is None or not hmac.compare_digest(stored, encryptor.md5_hash(password)):
            log_operation("LOGIN_FAILED", sid, "invalid credentials")
            return False, "Invalid student ID or password."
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
        return self.current_user is not None and self.current_user.is_admin == 1


auth_service = AuthService()


def current_actor():
    """Student ID of the logged-in user, or 'system' when nobody is logged in."""
    user = auth_service.current_user
    return user.student_id if user is not None else "system"
