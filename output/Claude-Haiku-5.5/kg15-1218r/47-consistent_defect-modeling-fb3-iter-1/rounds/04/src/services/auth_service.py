"""Authentication: login, logout and the current session."""
from services.user_service import user_service
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Holds the logged-in user for the current session."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password) -> tuple:
        ok, _ = validator.validate_student_id(student_id)
        if not ok or not password:
            log_operation("login_failed", str(student_id), "Malformed credentials")
            return False, "Invalid student ID or password."
        user = user_service.get_user_by_id(student_id)
        if user is None or not user_service.verify_password(user, password):
            log_operation("login_failed", str(student_id).strip(), "Invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("login", user.student_id, f"Logged in as {user.role}")
        return True, f"Welcome, {user.name}! You are logged in as {user.role}."

    def logout(self) -> None:
        if self.current_user is not None:
            log_operation("logout", self.current_user.student_id, "Logged out")
        self.current_user = None

    def is_logged_in(self) -> bool:
        return self.current_user is not None

    def is_admin(self) -> bool:
        return self.current_user is not None and self.current_user.is_admin_user


auth_service = AuthService()
