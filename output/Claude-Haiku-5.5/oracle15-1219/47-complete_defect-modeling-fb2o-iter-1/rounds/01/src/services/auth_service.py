"""Authentication service: login, logout and current session state."""
import hmac

from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Verify credentials against the MD5 password hash. Returns (success, message)."""
        sid = (student_id or "").strip()
        user = user_service.get_user_by_id(sid) if sid else None
        supplied_hash = encryptor.md5_hash(password or "")
        if user is None or not hmac.compare_digest(user.password, supplied_hash):
            log_operation("LOGIN_FAILED", sid or "unknown", "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("LOGIN", sid, "login successful")
        role = "administrator" if user.is_admin else "regular user"
        return True, f"Welcome, {user.name}! Logged in as {role}."

    def logout(self):
        """End the current session."""
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.student_id, "logout")
        self.current_user = None

    def is_logged_in(self) -> bool:
        return self.current_user is not None

    def is_admin(self) -> bool:
        return self.current_user is not None and bool(self.current_user.is_admin)


auth_service = AuthService()
