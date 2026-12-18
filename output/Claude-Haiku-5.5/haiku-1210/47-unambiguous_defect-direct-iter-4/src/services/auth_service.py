"""Authentication: login, logout and current session state."""
from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Keeps track of the logged-in user (current_user is None when logged out)."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Authenticate with MD5-hashed password comparison. Returns (success, message)."""
        sid = validator.clean(student_id)
        if not sid or not password:
            return False, "Student ID and password are required."
        record = user_service.get_user_for_login(sid)
        if record is None or record["Password"] != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", sid, "Invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = {k: v for k, v in record.items() if k != "Password"}
        role = "administrator" if self.is_admin() else "regular user"
        log_operation("LOGIN", sid, f"Logged in as {role}")
        return True, f"Login successful. Welcome, {record['Name']}!"

    def logout(self):
        """End the current session."""
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user["StudentId"], "Logged out")
        self.current_user = None

    def is_logged_in(self) -> bool:
        return self.current_user is not None

    def is_admin(self) -> bool:
        return self.current_user is not None and int(self.current_user.get("IsAdmin", 0)) == 1


auth_service = AuthService()
