"""Session management: login, logout and role checks."""
from services.user_service import user_service
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Tracks the currently logged-in user."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        if self.current_user is not None:
            return False, "A user is already logged in. Logout first."
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return False, msg
        user = user_service.verify_credentials((student_id or "").strip(), password or "")
        if user is None:
            log_operation("login_failed", student_id, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        role = "administrator" if int(user.get("IsAdmin") or 0) == 1 else "regular user"
        log_operation("login", user["StudentId"], f"login success ({role})")
        return True, f"Welcome back, {user['Name']}! You are signed in as {role}."

    def logout(self) -> None:
        if self.current_user is not None:
            log_operation("logout", self.current_user["StudentId"], "logout")
        self.current_user = None

    def is_logged_in(self) -> bool:
        return self.current_user is not None

    def is_admin(self) -> bool:
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1


auth_service = AuthService()
