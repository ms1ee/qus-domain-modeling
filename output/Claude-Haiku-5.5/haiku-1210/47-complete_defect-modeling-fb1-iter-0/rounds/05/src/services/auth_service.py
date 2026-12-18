"""Authentication and session management."""
from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import clean_text


class AuthService:
    """Holds the logged-in session. current_user is None when logged out."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        sid = clean_text(student_id)
        if not sid or password is None or str(password) == "":
            return False, "Student ID and password are required."
        user = user_service.get_user_by_id(sid)
        if user is None or user.password != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("LOGIN", sid, f"success (role={user.role})")
        return True, f"Login successful. Welcome, {user.name}!"

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.studentId, "session ended")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user.is_admin

    def current_student_id(self):
        return self.current_user.studentId if self.current_user is not None else None


auth_service = AuthService()
