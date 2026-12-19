"""Authentication and session state."""
import hmac

from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        student_id = (student_id or "").strip()
        if not student_id or not password:
            return False, "Student ID and password are required."
        user = user_service.get_user_by_id(student_id)
        if user is None or not hmac.compare_digest(user.password or "", encryptor.md5_hash(password)):
            log_operation("login_failed", student_id or "unknown", "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("login", user.student_id, f"role={user.role_name}")
        return True, f"Login successful. Welcome, {user.name}! ({user.role_name})"

    def logout(self):
        if self.current_user is not None:
            log_operation("logout", self.current_user.student_id, "session ended")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user.is_administrator


def get_actor_id():
    """Identifier of the logged-in user for audit logs."""
    return auth_service.current_user.student_id if auth_service.current_user else "system"


auth_service = AuthService()
