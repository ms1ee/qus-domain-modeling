"""Authentication and session management for the logged-in user."""
from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator

REGULAR_PERMISSIONS = frozenset({"borrow", "return", "reserve", "query"})
ADMIN_PERMISSIONS = REGULAR_PERMISSIONS | frozenset({
    "user_management",
    "book_management",
    "circulation_management",
    "system_statistics",
    "data_export",
})


class AuthService:
    """Keeps track of the logged-in user and checks role-based permissions."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        sid = "" if student_id is None else str(student_id).strip()
        ok, err = validator.validate_student_id(sid)
        if not ok:
            return False, err
        if not password:
            return False, "Password cannot be empty."
        user = user_service.get_user_by_id(sid)
        if user is None or user["Password"] != encryptor.md5_hash(password):
            log_operation("login_failed", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = {key: value for key, value in user.items() if key != "Password"}
        role = "administrator" if self.is_admin() else "regular user"
        log_operation("login", sid, f"role={role}")
        return True, f"Login successful. Welcome, {user['Name']}!"

    def logout(self):
        if self.current_user is not None:
            log_operation("logout", self.current_user["StudentId"], "session ended")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1

    def current_student_id(self):
        return self.current_user["StudentId"] if self.current_user else None

    def has_permission(self, permission):
        if not self.is_logged_in():
            return False
        allowed = ADMIN_PERMISSIONS if self.is_admin() else REGULAR_PERMISSIONS
        return permission in allowed


auth_service = AuthService()
