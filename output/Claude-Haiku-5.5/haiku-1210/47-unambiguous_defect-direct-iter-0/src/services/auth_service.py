"""Login and logout session management."""
from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Holds the logged-in user for the command-line session."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Authenticate with MD5-hashed password comparison. Returns (bool, message)."""
        valid, _ = validator.validate_student_id(student_id)
        if not valid:
            return False, "Invalid student ID or password."
        sid = str(student_id).strip()
        user = user_service.get_user_by_id(sid)
        if user is None or user["Password"] != encryptor.md5_hash(password or ""):
            log_operation("LOGIN_FAILED", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        role = "administrator" if self.is_admin() else "regular user"
        log_operation("LOGIN", user["StudentId"], f"role={role}")
        return True, f"Login successful. Welcome, {user['Name']} ({role})."

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user["StudentId"], "session ended")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1

    def refresh_current_user(self):
        """Reload the logged-in user's record from the database (e.g. after a restore)."""
        if self.current_user is None:
            return
        self.current_user = user_service.get_user_by_id(self.current_user["StudentId"])


auth_service = AuthService()
