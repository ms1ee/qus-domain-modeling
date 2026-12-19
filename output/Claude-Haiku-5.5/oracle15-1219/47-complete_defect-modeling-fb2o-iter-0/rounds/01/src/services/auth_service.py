"""Authentication and role-based access control."""
from services.user_service import user_service
from utils.logger import log_operation

USER_PERMISSIONS = frozenset({"borrow", "return", "reserve", "query"})
ADMIN_PERMISSIONS = USER_PERMISSIONS | frozenset({
    "user_management",
    "book_management",
    "circulation_management",
    "system_statistics",
    "data_export",
})


class AuthService:
    """Tracks the logged-in user and answers permission questions."""

    def __init__(self):
        self.current_user = None

    @property
    def is_logged_in(self):
        return self.current_user is not None

    @property
    def is_admin(self):
        return self.current_user is not None and self.current_user.is_administrator

    def login(self, student_id, password):
        if not student_id or not password:
            return False, "Student ID and password are required."
        user = user_service.authenticate(student_id, password)
        if user is None:
            log_operation("login_failed", student_id, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("login", user.student_id, f"role={user.role_name}")
        return True, f"Login successful. Welcome, {user.name} ({user.role_name})."

    def logout(self):
        if self.current_user is not None:
            log_operation("logout", self.current_user.student_id, "session ended")
        self.current_user = None

    def refresh_current_user(self):
        """Reload the logged-in user's record from the database."""
        if self.current_user is None:
            return
        refreshed = user_service.get_user_by_id(self.current_user.student_id)
        if refreshed is None:
            self.current_user = None
        else:
            self.current_user = refreshed

    def has_permission(self, feature):
        if self.current_user is None:
            return False
        permissions = ADMIN_PERMISSIONS if self.is_admin else USER_PERMISSIONS
        return feature in permissions


auth_service = AuthService()
