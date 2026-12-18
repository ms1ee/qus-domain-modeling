"""Login session management and role-based permission checks."""
import hmac

from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation

USER_PERMISSIONS = frozenset({"borrow", "return", "reserve", "query"})
ADMIN_PERMISSIONS = USER_PERMISSIONS | frozenset({
    "user_management", "book_management", "circulation_management",
    "statistics", "data_export",
})


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        sid = "" if student_id is None else str(student_id).strip()
        user = user_service.get_user_by_id(sid)
        if user is None or not hmac.compare_digest(user["Password"], encryptor.md5_hash(password or "")):
            log_operation("login_failed", sid or "unknown", "Invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = {
            "StudentId": user["StudentId"],
            "Name": user["Name"],
            "IsAdmin": int(user["IsAdmin"] or 0),
            "tel": user["tel"],
        }
        log_operation("login", sid, "Login successful")
        return True, f"Login successful. Welcome, {user['Name']}!"

    def logout(self):
        if self.current_user is not None:
            log_operation("logout", self.current_user["StudentId"], "Logged out")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user["IsAdmin"] == 1

    def student_id(self):
        return self.current_user["StudentId"] if self.current_user else None

    def has_permission(self, permission):
        if self.current_user is None:
            return False
        allowed = ADMIN_PERMISSIONS if self.is_admin() else USER_PERMISSIONS
        return permission in allowed


auth_service = AuthService()
