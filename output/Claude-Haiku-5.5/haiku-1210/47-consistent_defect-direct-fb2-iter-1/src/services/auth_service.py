"""Authentication and role-based permission checks."""
from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation

ROLE_PERMISSIONS = {
    "regular": {"borrow", "return", "reserve", "query"},
    "admin": {
        "user_management", "book_management", "circulation_management",
        "system_statistics", "data_export",
        "borrow", "return", "reserve", "query",
    },
}


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        sid = str(student_id or "").strip()
        user = user_service.get_user_by_id(sid) if sid else None
        if user is None or user["Password"] != encryptor.md5_hash(password or ""):
            log_operation("user login", sid or "unknown", "failed: invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        role = "administrator" if self.is_admin() else "regular user"
        log_operation("user login", sid, f"success ({role})")
        return True, f"Welcome, {user['Name']}!"

    def logout(self):
        if self.current_user is not None:
            log_operation("user logout", self.current_user["StudentId"], "logged out")
        self.current_user = None

    def refresh_current_user(self):
        if self.current_user is None:
            return
        self.current_user = user_service.get_user_by_id(self.current_user["StudentId"])

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1

    def role(self):
        return "admin" if self.is_admin() else "regular"

    def has_permission(self, permission):
        if not self.is_logged_in():
            return False
        return permission in ROLE_PERMISSIONS[self.role()]


auth_service = AuthService()
