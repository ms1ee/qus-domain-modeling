"""Authentication service: login, logout and role checks."""
import hmac

from services.user_service import user_service
from utils.database import db_failure, guarded
from utils.encrypt import encryptor
from utils.logger import log_operation


class AuthService:
    """Keeps track of the logged-in user."""

    def __init__(self):
        self.current_user = None

    @guarded(db_failure)
    def login(self, student_id, password):
        sid = "" if student_id is None else str(student_id).strip()
        if not sid or not password:
            return False, "Student ID and password are required."
        user = user_service.get_user_by_id(sid)
        supplied = encryptor.md5_hash(password)
        if user is None or not hmac.compare_digest(user.password or "", supplied):
            log_operation("LOGIN_FAILED", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("LOGIN", sid, f"role={user.role_name}")
        return True, f"Welcome, {user.name}! You are logged in as {user.role_name}."

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.student_id, "session ended")
        self.current_user = None
        return True

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user.is_admin == 1


auth_service = AuthService()
