"""Authentication: login, logout and the currently logged-in user."""

import hmac

from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation


class AuthService:
    """Keeps track of the logged-in user (current_user is None when logged out)."""

    def __init__(self):
        self.current_user = None

    @property
    def is_logged_in(self):
        return self.current_user is not None

    @property
    def is_admin_user(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1

    def actor_id(self):
        return self.current_user["StudentId"] if self.current_user else "system"

    def login(self, student_id, password):
        """Authenticate a user. Returns (bool success, str message)."""
        sid = str(student_id or "").strip()
        if not sid or not password:
            return False, "Student ID and password are required."
        user = user_service.get_user_by_id(sid)
        expected = user.get("Password", "") if user else ""
        supplied = encryptor.md5_hash(password)
        if user is None or not hmac.compare_digest(expected, supplied):
            log_operation("LOGIN_FAILED", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = {k: v for k, v in user.items() if k != "Password"}
        role = "administrator" if self.is_admin_user else "regular user"
        log_operation("LOGIN", sid, f"success role={role}")
        return True, f"Welcome, {user.get('Name')}! You are logged in as {role}."

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user["StudentId"], "session ended")
        self.current_user = None


auth_service = AuthService()
