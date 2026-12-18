"""Authentication and role-based permission control."""
from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator

PERMISSIONS = {
    "regular": {"borrow", "return", "reserve", "query"},
    "admin": {"borrow", "return", "reserve", "query", "user_manage", "book_manage",
              "circulation_manage", "statistics", "data_export"},
}


class AuthService:
    """Tracks the logged-in user and answers permission questions."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        sid = "" if student_id is None else str(student_id).strip()
        ok, message = validator.validate_student_id(sid)
        if not ok:
            return False, message
        if not password:
            return False, "Password cannot be empty."
        user = user_service.get_user_by_id(sid)
        if user is None or user.password != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("LOGIN", sid, "success")
        role = "administrator" if user.is_admin_user else "regular user"
        return True, f"Welcome, {user.name}! You are logged in as {role}."

    def logout(self) -> None:
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.student_id, "session ended")
        self.current_user = None

    def is_logged_in(self) -> bool:
        return self.current_user is not None

    def is_admin(self) -> bool:
        return self.current_user is not None and self.current_user.is_admin_user

    def has_permission(self, permission: str) -> bool:
        if self.current_user is None:
            return False
        role = "admin" if self.current_user.is_admin_user else "regular"
        return permission in PERMISSIONS[role]

    def actor_id(self) -> str:
        """Identifier of the logged-in user for audit logs."""
        return self.current_user.student_id if self.current_user else "system"


auth_service = AuthService()
