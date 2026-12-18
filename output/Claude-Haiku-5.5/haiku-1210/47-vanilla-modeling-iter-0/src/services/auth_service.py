"""Authentication: login, logout and the currently logged-in user."""
import hmac

from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import clean_text


class AuthService:
    """Tracks the logged-in user. current_user is None when logged out."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        student_id = clean_text(student_id)
        if not student_id or not password:
            return False, "Student ID and password are required."
        if self.current_user is not None:
            return False, "You are already logged in. Please log out first."
        user = user_service.get_user_by_id(student_id)
        digest = encryptor.md5_hash(password)
        if user is None or not hmac.compare_digest(user.password, digest):
            log_operation("LOGIN_FAILED", student_id, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        role = "administrator" if user.is_admin else "regular user"
        log_operation("LOGIN", user.studentId, f"login succeeded ({role})")
        return True, f"Login successful. Welcome, {user.name}!"

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.studentId, "user logged out")
        self.current_user = None
        return True

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user.is_admin

    def refresh_current_user(self):
        if self.current_user is not None:
            refreshed = user_service.get_user_by_id(self.current_user.studentId)
            if refreshed is not None:
                self.current_user = refreshed
        return self.current_user


auth_service = AuthService()
