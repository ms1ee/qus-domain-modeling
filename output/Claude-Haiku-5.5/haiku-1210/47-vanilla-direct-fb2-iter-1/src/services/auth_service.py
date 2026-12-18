"""Authentication: login, logout and current-session state."""
import hmac

from services.user_service import user_service
from utils.database import DatabaseError
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Holds the currently logged-in user (dict without the password) or None."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        sid = "" if student_id is None else str(student_id).strip()
        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return False, msg
        if not password:
            return False, "Password cannot be empty."
        try:
            record = user_service.get_user_credentials(sid)
        except DatabaseError:
            return False, "Login is unavailable right now. Please try again later."
        if record is None or not hmac.compare_digest(record["Password"], encryptor.md5_hash(password)):
            log_operation("LOGIN_FAILED", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = {k: v for k, v in record.items() if k != "Password"}
        log_operation("LOGIN", sid, "login successful")
        return True, f"Login successful. Welcome, {record['Name']}!"

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user["StudentId"], "logged out")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and bool(self.current_user.get("IsAdmin"))

    def refresh_current_user(self):
        """Reload the current user's data from the database."""
        if self.current_user is None:
            return
        try:
            fresh = user_service.get_user_by_id(self.current_user["StudentId"])
        except DatabaseError:
            return
        if fresh is None:
            self.current_user = None
        else:
            self.current_user = fresh


auth_service = AuthService()
