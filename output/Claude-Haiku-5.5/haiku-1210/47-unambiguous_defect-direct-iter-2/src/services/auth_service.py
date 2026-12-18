"""Authentication and session management."""
from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation


class AuthService:
    """Holds the logged-in user for the current session."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        sid = str(student_id or "").strip()
        if not sid or not password:
            return False, "Student ID and password are required."
        user = user_service.get_user_by_id(sid)
        if user is None or user["Password"] != encryptor.md5_hash(password):
            log_operation("login failed", sid or "unknown", "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        role = "administrator" if self.is_admin() else "regular user"
        log_operation("login", sid, f"role={role}")
        return True, f"Login successful. Welcome, {user['Name']} ({role})."

    def logout(self):
        if self.current_user is not None:
            log_operation("logout", self.current_user["StudentId"], "session ended")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return bool(self.current_user) and int(self.current_user.get("IsAdmin") or 0) == 1

    def refresh_current_user(self):
        """Reload the logged-in user's record from the database."""
        if self.current_user is not None:
            user = user_service.get_user_by_id(self.current_user["StudentId"])
            if user is not None:
                self.current_user = user


auth_service = AuthService()
