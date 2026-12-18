"""Authentication: login, logout and the current session."""
import hmac

from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Holds the logged-in user for the current session."""

    def __init__(self) -> None:
        self.current_user = None

    def login(self, student_id: str, password: str) -> tuple[bool, str]:
        student_id = "" if student_id is None else str(student_id).strip()
        valid, message = validator.validate_student_id(student_id)
        if not valid:
            return False, message
        if not password:
            return False, "Password cannot be empty."
        user = user_service.get_user_by_id(student_id)
        if user is None or not hmac.compare_digest(user.password, encryptor.md5_hash(password)):
            log_operation("login_failed", student_id, "Invalid student ID or password")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("login", user.student_id, f"Login succeeded (role={user.role})")
        return True, f"Login successful. Welcome, {user.name}!"

    def logout(self) -> None:
        if self.current_user is not None:
            log_operation("logout", self.current_user.student_id, "User logged out")
        self.current_user = None

    def is_logged_in(self) -> bool:
        return self.current_user is not None

    def is_admin(self) -> bool:
        return self.current_user is not None and bool(self.current_user.is_admin)


auth_service = AuthService()
