"""Session management for the logged-in user."""
from services.user_service import user_service
from utils.logger import log_operation


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        user = user_service.verify_login(student_id, password)
        if user is None:
            log_operation("login_failed", str(student_id), "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("login", user.student_id, "login successful")
        return True, f"Login successful. Welcome, {user.name}!"

    def logout(self):
        if self.current_user is not None:
            log_operation("logout", self.current_user.student_id, "logout")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user.admin


auth_service = AuthService()
