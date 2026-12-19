"""Login, logout and session state."""

import hmac

from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation


class AuthService:
    """Keeps track of the logged-in user (current_user is None when logged out)."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        sid = str(student_id or "").strip()
        user = user_service.get_user_by_id(sid)
        if user is None or not hmac.compare_digest(user.password, encryptor.md5_hash(password)):
            log_operation("login_failed", sid or "unknown", "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        role = "administrator" if user.is_admin_user else "regular user"
        log_operation("login", user.student_id, f"logged in as {role}")
        return True, f"Login successful. Welcome, {user.name} ({role})."

    def logout(self):
        if self.current_user is not None:
            log_operation("logout", self.current_user.student_id, "logged out")
        self.current_user = None

    def is_logged_in(self) -> bool:
        return self.current_user is not None

    def is_admin(self) -> bool:
        return self.current_user is not None and self.current_user.is_admin_user

    def actor_id(self) -> str:
        return self.current_user.student_id if self.current_user else "anonymous"


auth_service = AuthService()
