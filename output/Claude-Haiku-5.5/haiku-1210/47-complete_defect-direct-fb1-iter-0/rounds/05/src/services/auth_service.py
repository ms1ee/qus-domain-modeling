"""Authentication: login, logout and the currently logged-in user."""
from services.user_service import user_service
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Keeps track of the logged-in user (current_user is None when logged out)."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        ok, _error = validator.validate_student_id(student_id)
        if not ok:
            return False, "Invalid student ID or password."
        user = user_service.verify_credentials(student_id.strip(), password)
        if user is None:
            log_operation("LOGIN_FAILED", student_id, "Invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        role = "administrator" if int(user.get("IsAdmin") or 0) == 1 else "regular user"
        log_operation("LOGIN", user["StudentId"], f"Logged in as {role}")
        return True, f"Login successful. Welcome, {user['Name']} ({role})."

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user["StudentId"], "Logged out")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1

    def current_student_id(self):
        return self.current_user["StudentId"] if self.current_user else None


auth_service = AuthService()
