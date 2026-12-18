"""Authentication and session management."""
import hmac

from models.user import User  # noqa: F401  (documented return type)
from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation


class AuthService:
    """Holds the logged-in user for the current session."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        sid = "" if student_id is None else str(student_id).strip()
        if not sid or not password:
            return False, "Student ID and password are required."
        user = user_service.get_user_by_id(sid)
        if user is None or not hmac.compare_digest(user.password, encryptor.md5_hash(password)):
            log_operation("LOGIN_FAILED", sid or "unknown", "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("LOGIN", user.studentId, "login successful")
        role = "administrator" if user.is_admin else "regular user"
        return True, f"Welcome, {user.name}! Logged in as {role}."

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.studentId, "logout")
        self.current_user = None

    def refresh_current_user(self):
        """Reload the logged-in user's record from the database."""
        if self.current_user is not None:
            refreshed = user_service.get_user_by_id(self.current_user.studentId)
            if refreshed is not None:
                self.current_user = refreshed

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user.isAdmin == 1

    def actor_id(self):
        return self.current_user.studentId if self.current_user else "system"


auth_service = AuthService()
