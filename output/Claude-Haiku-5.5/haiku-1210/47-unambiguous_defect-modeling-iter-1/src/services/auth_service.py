"""Authentication: login, logout and the currently logged-in user."""
import hmac

from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        sid = (student_id or "").strip()
        if not sid or not password:
            return False, "Student ID and password are required."
        user = user_service.get_user_by_id(sid)
        if user is None or not hmac.compare_digest(
            str(user.password), encryptor.md5_hash(password)
        ):
            log_operation("LOGIN_FAILED", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        role = "administrator" if user.is_administrator else "regular user"
        log_operation("LOGIN", sid, f"success role={role}")
        return True, f"Login successful. Welcome, {user.name}! ({role})"

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.student_id, "session ended")
        self.current_user = None

    def is_logged_in(self) -> bool:
        return self.current_user is not None

    def is_admin(self) -> bool:
        return self.current_user is not None and self.current_user.is_administrator

    def actor_id(self) -> str:
        return self.current_user.student_id if self.current_user is not None else "system"


auth_service = AuthService()
