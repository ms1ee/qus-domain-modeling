"""Authentication and session handling."""
from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Verify credentials against MD5 hashes. Returns (bool success, str message)."""
        sid = str(student_id or "").strip()
        user = user_service.get_user_by_id(sid) if sid else None
        if user is None or user["Password"] != encryptor.md5_hash(password or ""):
            log_operation("login_failed", sid or "unknown", "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        role = "administrator" if user["IsAdmin"] else "regular user"
        log_operation("login", sid, f"role={role}")
        return True, f"Login successful. Welcome, {user['Name']} ({role})."

    def logout(self):
        """End the current session."""
        if self.current_user is not None:
            log_operation("logout", self.current_user["StudentId"], "session ended")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and bool(self.current_user["IsAdmin"])


auth_service = AuthService()


def current_operator():
    """Student ID of the logged-in user, or 'system' when nobody is logged in."""
    user = auth_service.current_user
    return user["StudentId"] if user else "system"
