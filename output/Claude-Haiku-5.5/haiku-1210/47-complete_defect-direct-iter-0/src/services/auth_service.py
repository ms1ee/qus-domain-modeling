"""Login, logout and session state."""
import hmac

from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        sid = (student_id or "").strip()
        if not sid or not password:
            return False, "Student ID and password are required."
        user = user_service.get_user_by_id(sid)
        if user is None or not hmac.compare_digest(user.password_hash, encryptor.md5_hash(password)):
            log_operation("LOGIN_FAILED", sid or "unknown", "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        role = "administrator" if user.is_administrator else "regular user"
        log_operation("LOGIN", sid, f"role={role}")
        return True, f"Welcome, {user.name}! You are logged in as {role}."

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.student_id, "session ended")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        """Re-read the role from the database so permission checks reflect the latest state."""
        if self.current_user is None:
            return False
        fresh = user_service.get_user_by_id(self.current_user.student_id)
        if fresh is None:
            self.logout()
            return False
        self.current_user = fresh
        return fresh.is_administrator


auth_service = AuthService()
