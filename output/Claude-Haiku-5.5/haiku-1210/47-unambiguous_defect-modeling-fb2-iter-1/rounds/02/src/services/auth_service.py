"""Authentication and session management."""
import hmac

from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    def __init__(self) -> None:
        self.current_user = None

    def login(self, student_id, password) -> tuple[bool, str]:
        from services.user_service import user_service  # lazy import avoids a cycle

        sid = "" if student_id is None else str(student_id).strip()
        ok, _ = validator.validate_student_id(sid)
        if not ok or not password:
            return False, "Invalid student ID or password."
        user = user_service.get_user_by_id(sid)
        if user is None or not hmac.compare_digest(user.password, encryptor.md5_hash(password)):
            log_operation("LOGIN_FAILED", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        role = "administrator" if user.is_admin_user else "regular user"
        log_operation("LOGIN", sid, f"role={role}")
        return True, f"Welcome, {user.name}! You are logged in as {role}."

    def logout(self) -> None:
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.student_id, "session ended")
        self.current_user = None

    def is_logged_in(self) -> bool:
        return self.current_user is not None

    def is_admin(self) -> bool:
        return self.current_user is not None and self.current_user.is_admin_user


auth_service = AuthService()
