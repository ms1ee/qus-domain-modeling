"""Login session handling."""
from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import clean


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        sid = clean(student_id)
        if not sid or not password:
            return False, "Student ID and password are required."
        user = user_service.get_user_by_id(sid)
        if user is None or user.password != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", sid, "Invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        role = "administrator" if user.is_admin else "regular user"
        log_operation("LOGIN", sid, f"Logged in as {role}")
        return True, f"Welcome, {user.name}! Logged in as {role}."

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.studentId, "Logged out")
        self.current_user = None

    def is_logged_in(self) -> bool:
        return self.current_user is not None

    def is_admin(self) -> bool:
        return self.current_user is not None and self.current_user.is_admin

    def refresh_current_user(self):
        if self.current_user is None:
            return
        fresh = user_service.get_user_by_id(self.current_user.studentId)
        self.current_user = fresh


auth_service = AuthService()
