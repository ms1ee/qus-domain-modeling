"""Authentication: login verification and the currently logged-in user."""
import hmac

from models.entities import User  # noqa: F401  (kept for type clarity)
from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import clean_text, validator


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        sid = clean_text(student_id)
        ok, message = validator.validate_student_id(sid)
        if not ok:
            return False, message
        ok, message = validator.validate_password(password)
        if not ok:
            return False, message
        user = user_service.get_user_by_id(sid)
        supplied = encryptor.md5_hash(password)
        if user is None or not hmac.compare_digest(user.password_hash, supplied):
            log_operation("LOGIN_FAILED", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("LOGIN", sid, "login successful")
        role = "administrator" if user.is_admin else "regular user"
        return True, f"Welcome, {user.name}! You are logged in as {role}."

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.student_id, "logout")
        self.current_user = None

    def is_admin(self):
        return bool(self.current_user and self.current_user.is_admin)

    def operator_id(self):
        return self.current_user.student_id if self.current_user else "system"


auth_service = AuthService()
