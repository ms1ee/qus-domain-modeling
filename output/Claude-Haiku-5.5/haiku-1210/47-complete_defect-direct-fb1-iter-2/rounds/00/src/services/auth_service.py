"""Authentication: login, logout and the currently logged-in user."""
from services.user_service import user_service
from utils.database import DB_ERROR_MESSAGE, guarded
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Tracks the logged-in user."""

    def __init__(self):
        self.current_user = None

    @guarded(lambda: (False, DB_ERROR_MESSAGE))
    def login(self, student_id, password):
        ok, error = validator.validate_student_id(student_id)
        if not ok:
            return False, error
        ok, error = validator.validate_password(password)
        if not ok:
            return False, error
        key = str(student_id).strip()
        user = user_service.get_user_by_id(key)
        if user is None or user.password != encryptor.md5_hash(password):
            log_operation("login_failed", key, "Invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("login", key, f"Logged in as {user.role}")
        return True, f"Login successful. Welcome, {user.name}!"

    def logout(self):
        if self.current_user is not None:
            log_operation("logout", self.current_user.student_id, "Logged out")
        self.current_user = None

    def is_admin(self):
        return self.current_user is not None and self.current_user.is_admin

    def actor(self):
        """Return the student ID of the logged-in user for audit logging."""
        return self.current_user.student_id if self.current_user is not None else "system"


auth_service = AuthService()
