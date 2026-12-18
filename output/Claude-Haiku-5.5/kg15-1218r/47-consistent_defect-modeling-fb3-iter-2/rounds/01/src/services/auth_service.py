"""Authentication and session management."""

from services.user_service import user_service
from utils.logger import log_operation
from utils.validators import clean_text


class AuthService:
    """Keeps track of the logged-in user for the current session."""

    def __init__(self) -> None:
        self.current_user = None

    def login(self, student_id, password) -> tuple[bool, str]:
        sid = clean_text(student_id)
        if not sid or not password:
            return False, "Student ID and password are required."
        user = user_service.authenticate(sid, password)
        if user is None:
            log_operation("LOGIN_FAILED", sid, "Invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        role = "administrator" if user.is_admin else "regular user"
        log_operation("LOGIN", user.studentId, f"Logged in as {role}")
        return True, f"Welcome, {user.name}! You are logged in as {role}."

    def logout(self) -> None:
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.studentId, "Logged out")
        self.current_user = None

    def is_logged_in(self) -> bool:
        return self.current_user is not None

    def is_admin(self) -> bool:
        return self.current_user is not None and self.current_user.is_admin

    def current_actor(self) -> str:
        return self.current_user.studentId if self.current_user else "anonymous"


auth_service = AuthService()
