"""Authentication service: login, logout and current session."""

from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Authenticate a user. Returns (bool success, str message)."""
        sid = "" if student_id is None else str(student_id).strip()
        user = user_service.get_user_by_id(sid) if sid else None
        if user is None or user.password != encryptor.md5_hash(password or ""):
            log_operation("login", sid or "-", "failed")
            return False, "Invalid student ID or password."
        self.current_user = user
        role = "administrator" if user.is_admin else "regular user"
        log_operation("login", sid, f"success ({role})")
        return True, f"Login successful. Welcome, {user.name}!"

    def logout(self):
        """Clear the current session."""
        if self.current_user is not None:
            log_operation("logout", self.current_user.student_id, "success")
        self.current_user = None
        return True

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and bool(self.current_user.is_admin)

    def refresh_current_user(self):
        """Reload the logged-in user's record from the database."""
        if self.current_user is not None:
            refreshed = user_service.get_user_by_id(self.current_user.student_id)
            if refreshed is None:
                self.current_user = None
            else:
                self.current_user = refreshed
        return self.current_user


auth_service = AuthService()
