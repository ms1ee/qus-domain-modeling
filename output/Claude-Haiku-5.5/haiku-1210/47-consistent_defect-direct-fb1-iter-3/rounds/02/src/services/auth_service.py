"""Authentication: login, logout and current-user tracking."""

from services.user_service import user_service
from utils.database import DatabaseError
from utils.encrypt import encryptor
from utils.logger import log_operation


class AuthService:
    """Keeps track of the logged-in user (current_user is None when logged out)."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Authenticate a user by student ID and MD5-hashed password."""
        sid = (student_id or "").strip()
        if not sid or not password:
            return False, "Student ID and password are required."
        try:
            user = user_service.get_user_by_id(sid)
        except DatabaseError as exc:
            return False, str(exc)
        if user is None or user["Password"] != encryptor.md5_hash(password):
            log_operation("login_failed", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = {key: value for key, value in user.items() if key != "Password"}
        role = "administrator" if self.is_admin() else "regular user"
        log_operation("login", sid, f"logged in as {role}")
        return True, f"Login successful. Welcome, {user['Name']}!"

    def logout(self):
        """Log out the current user."""
        if self.current_user is not None:
            log_operation("logout", self.current_user["StudentId"], "logged out")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return bool(self.current_user) and int(self.current_user.get("IsAdmin") or 0) == 1

    def actor_id(self):
        """Identifier of the current operator, used in logs."""
        return self.current_user["StudentId"] if self.current_user else "anonymous"


auth_service = AuthService()
