"""Authentication: login, logout, session state and password change."""
import hmac

from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator

INVALID_CREDENTIALS = "Invalid student ID or password."


def _password_matches(plain_password, stored_hash):
    if plain_password is None or stored_hash is None:
        return False
    return hmac.compare_digest(encryptor.md5_hash(plain_password), str(stored_hash))


class AuthService:
    """Holds the logged-in user for the current session."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        sid = validator.clean(student_id)
        ok, _ = validator.validate_student_id(sid)
        if not ok or not password:
            log_operation("LOGIN_FAILED", sid or "-", "missing or malformed credentials")
            return False, INVALID_CREDENTIALS
        user = user_service.get_user_by_id(sid)
        if user is None or not _password_matches(password, user.password):
            log_operation("LOGIN_FAILED", sid, "credential mismatch")
            return False, INVALID_CREDENTIALS
        self.current_user = user
        role = "administrator" if user.is_admin else "user"
        log_operation("LOGIN", sid, f"role={role}")
        return True, f"Welcome, {user.name}!"

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.studentId, "session ended")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user.is_admin

    def change_password(self, old_password, new_password):
        if self.current_user is None:
            return False, "You must be logged in to change your password."
        if not _password_matches(old_password, self.current_user.password):
            return False, "Current password is incorrect."
        ok, msg = validator.validate_password(new_password)
        if not ok:
            return False, msg
        ok, msg = user_service.update_user(self.current_user.studentId, password=new_password)
        if not ok:
            return False, msg
        refreshed = user_service.get_user_by_id(self.current_user.studentId)
        if refreshed is not None:
            self.current_user = refreshed
        return True, "Password changed successfully."


auth_service = AuthService()
