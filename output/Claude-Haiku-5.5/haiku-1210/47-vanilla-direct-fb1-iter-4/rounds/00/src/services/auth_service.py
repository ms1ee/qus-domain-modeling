"""Authentication service: login, logout, and the currently logged-in user."""
from services.user_service import user_service
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Authenticate a user. Returns (success, message)."""
        if self.current_user is not None:
            return False, "A user is already logged in. Log out first."
        ok, _ = validator.validate_student_id(student_id)
        if not ok:
            log_operation("login failed", str(student_id), "invalid student ID format")
            return False, "Invalid student ID or password."
        user = user_service.authenticate(student_id, password or "")
        if user is None:
            log_operation("login failed", student_id, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        role = "administrator" if user["IsAdmin"] else "regular user"
        log_operation("user login", student_id, f"role={role}")
        return True, f"Welcome, {user['Name']}!"

    def logout(self):
        if self.current_user is not None:
            log_operation("user logout", self.current_user["StudentId"], "logged out")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and bool(self.current_user["IsAdmin"])


auth_service = AuthService()
