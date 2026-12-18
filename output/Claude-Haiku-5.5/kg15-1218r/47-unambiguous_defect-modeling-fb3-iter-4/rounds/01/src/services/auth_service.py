"""Authentication: login, logout and the current session user."""
from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Authenticate a user. Returns (bool success, str message)."""
        sid = (student_id or "").strip()
        user = user_service.get_user_by_id(sid)
        if user is None or user.password != encryptor.md5_hash(password or ""):
            log_operation("LOGIN_FAILED", sid or "unknown", "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        role = "administrator" if user.admin else "regular user"
        log_operation("LOGIN", sid, f"role={role}")
        return True, f"Welcome, {user.name}! You are logged in as {role}."

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.student_id, "session ended")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user.admin

    def operator_id(self):
        return self.current_user.student_id if self.current_user is not None else "system"


auth_service = AuthService()
