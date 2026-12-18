"""Authentication and session state for the logged-in user."""
from typing import Optional, Tuple

from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Holds the current session. current_user is None when logged out."""

    def __init__(self) -> None:
        self.current_user = None

    def login(self, student_id, password) -> Tuple[bool, str]:
        ok, msg = validator.validate_student_id(student_id or "")
        if not ok:
            return False, msg
        user = user_service.get_user_by_id(student_id)
        if user is None or not encryptor.verify(password, user.password):
            log_operation("LOGIN_FAILED", student_id, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        role = "administrator" if user.is_administrator else "regular user"
        log_operation("LOGIN", user.student_id, f"role={role}")
        return True, f"Welcome, {user.name}! You are logged in as a {role}."

    def logout(self) -> None:
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.student_id, "session ended")
        self.current_user = None

    def is_logged_in(self) -> bool:
        return self.current_user is not None

    def is_admin(self) -> bool:
        return self.current_user is not None and self.current_user.is_administrator

    def current_student_id(self) -> Optional[str]:
        return self.current_user.student_id if self.current_user is not None else None


auth_service = AuthService()
