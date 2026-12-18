"""Login, logout and permission checks for the current session."""

from services.common import clean
from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation

REGULAR_PERMISSIONS = frozenset({"borrow", "return", "reserve", "query"})
ADMIN_PERMISSIONS = REGULAR_PERMISSIONS | frozenset(
    {"user_management", "book_management", "circulation_management", "statistics", "data_export"}
)


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        sid = clean(student_id)
        if not sid:
            return False, "Student ID cannot be empty."
        if not password:
            return False, "Password cannot be empty."
        user = user_service.get_user_by_id(sid)
        if user is None or user.password != encryptor.md5_hash(password):
            log_operation("login_failed", sid, "Failed login attempt")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("login", user.student_id, f"Logged in as {user.role_name}")
        return True, f"Welcome, {user.name}! ({user.role_name})"

    def logout(self):
        if self.current_user is not None:
            log_operation("logout", self.current_user.student_id, "Logged out")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user.is_admin == 1

    def has_permission(self, permission):
        if self.current_user is None:
            return False
        allowed = ADMIN_PERMISSIONS if self.is_admin() else REGULAR_PERMISSIONS
        return permission in allowed


auth_service = AuthService()
