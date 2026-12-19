"""Authentication and session management."""
from services.user_service import user_service
from utils.database import db_safe
from utils.encrypt import encryptor
from utils.logger import log_operation, set_current_operator


class AuthService:
    """Keeps track of the logged-in user (current_user is None when logged out)."""

    def __init__(self):
        self.current_user = None

    @db_safe(kind="msg")
    def login(self, student_id, password):
        """Verify credentials against MD5-hashed passwords and start a session."""
        sid = (student_id or "").strip()
        if not sid or not password:
            return False, "Student ID and password are required."
        user = user_service.get_user_by_id(sid)
        if user is None or user.password != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        set_current_operator(user.student_id)
        log_operation("LOGIN", user.student_id, f"login success role={user.role_name}")
        return True, f"Welcome, {user.name}! Logged in as {user.role_name}."

    def logout(self):
        """End the current session."""
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.student_id, "logout")
        self.current_user = None
        set_current_operator(None)

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return bool(self.current_user and self.current_user.is_administrator)


auth_service = AuthService()
