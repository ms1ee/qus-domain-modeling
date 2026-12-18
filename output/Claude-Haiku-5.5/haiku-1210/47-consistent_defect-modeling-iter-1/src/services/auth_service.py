"""Authentication service: login, logout and the current session."""
from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Verify credentials. Returns (bool success, str message)."""
        student_id = (student_id or "").strip()
        if not student_id or not password:
            return False, "Student ID and password are required."
        user = user_service.get_user_by_id(student_id)
        if user is None or user.password != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", student_id, "Invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("LOGIN", user.student_id, f"Login succeeded (role={user.role_label})")
        return True, f"Login successful. Welcome, {user.name}!"

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.student_id, "User logged out")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user.is_administrator


auth_service = AuthService()
