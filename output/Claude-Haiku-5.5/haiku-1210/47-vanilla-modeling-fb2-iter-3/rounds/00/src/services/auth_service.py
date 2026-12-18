"""Login session management."""
from models.user import User
from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    def __init__(self) -> None:
        self.current_user: User | None = None

    def login(self, student_id, password) -> tuple[bool, str]:
        valid, _ = validator.validate_student_id(student_id)
        if not valid or not password:
            return False, "Invalid student ID or password."
        sid = str(student_id).strip()
        user = user_service.get_user_by_id(sid)
        if user is None or user.password != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", sid, "Failed login attempt")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("LOGIN", user.student_id, f"Logged in as {user.role}")
        return True, f"Login successful. Welcome back, {user.name}!"

    def logout(self) -> None:
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.student_id, "Logged out")
        self.current_user = None

    def is_logged_in(self) -> bool:
        return self.current_user is not None

    def is_admin(self) -> bool:
        return self.current_user is not None and self.current_user.is_administrator

    def current_student_id(self) -> str | None:
        return self.current_user.student_id if self.current_user is not None else None


auth_service = AuthService()
