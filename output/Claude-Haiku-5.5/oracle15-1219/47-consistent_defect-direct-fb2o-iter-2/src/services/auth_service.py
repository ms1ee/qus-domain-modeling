"""Login session management for the current user."""

from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation, log_system_event, set_actor


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        sid = str(student_id or "").strip()
        if not sid or not password:
            return False, "Student ID and password are required."
        user = user_service.get_user_by_id(sid)
        if user is None or user.password != encryptor.md5_hash(password):
            log_operation("login_failed", sid or "unknown", "Invalid student ID or password")
            log_system_event("login_failed", f"Failed login attempt for student ID {sid or 'unknown'}")
            return False, "Invalid student ID or password."
        self.current_user = user
        set_actor(user.student_id)
        log_operation("login", user.student_id, f"role={user.role_name}")
        log_system_event("user_login", f"User {user.student_id} logged in as {user.role_name}")
        return True, f"Login successful. Welcome back, {user.name} ({user.role_name})."

    def logout(self):
        if self.current_user is not None:
            log_operation("logout", self.current_user.student_id, "Session ended")
        self.current_user = None
        set_actor("system")

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user.is_admin

    def refresh(self):
        """Reload the logged-in user's record from the database."""
        if self.current_user is not None:
            user = user_service.get_user_by_id(self.current_user.student_id)
            if user is not None:
                self.current_user = user


auth_service = AuthService()
