"""Session management: login, logout and role checks."""
import hmac

from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import to_text


class AuthService:
    def __init__(self):
        self.current_user = None

    @property
    def current_user_id(self):
        return self.current_user.student_id if self.current_user is not None else None

    def login(self, student_id, password):
        sid = to_text(student_id)
        if not sid or not password:
            return False, "Student ID and password are required."
        user = user_service.get_user_by_id(sid)
        hashed = encryptor.md5_hash(password)
        if user is None or not hmac.compare_digest(user.password.encode("utf-8"), hashed.encode("utf-8")):
            log_operation("login_failed", sid, "Invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("login", sid, f"Logged in as {user.role_name}")
        return True, f"Welcome, {user.name}! Logged in as {user.role_name}."

    def logout(self):
        if self.current_user is not None:
            log_operation("logout", self.current_user.student_id, "Logged out")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user.is_admin_user

    def refresh_current_user(self):
        """Reload the logged-in user from the database (e.g. after a role change)."""
        if self.current_user is None:
            return
        self.current_user = user_service.get_user_by_id(self.current_user.student_id)


auth_service = AuthService()
