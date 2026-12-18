"""Authentication service: login, logout and current-user tracking."""

import hmac

from services.user_service import user_service
from utils.database import DatabaseError
from utils.encrypt import encryptor
from utils.logger import log_operation, set_current_actor
from utils.validators import validate_password, validate_student_id


class AuthService:
    """Tracks the logged-in user and verifies MD5-hashed passwords."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Authenticate a user. Returns (success, message)."""
        sid = (student_id or "").strip()
        valid, error = validate_student_id(sid)
        if not valid:
            return False, error
        valid, error = validate_password(password)
        if not valid:
            return False, error
        try:
            record = user_service.get_user_credentials(sid)
        except DatabaseError:
            return False, "Login failed: the database is unavailable."
        if record is None or not hmac.compare_digest(record["Password"], encryptor.md5_hash(password)):
            log_operation("LOGIN_FAILED", sid, "Invalid student ID or password")
            return False, "Invalid student ID or password."
        self.current_user = {k: v for k, v in record.items() if k != "Password"}
        self.current_user["IsAdmin"] = int(record["IsAdmin"] or 0)
        set_current_actor(sid)
        role = "administrator" if self.is_admin() else "regular user"
        log_operation("LOGIN", sid, f"Login successful ({role})")
        return True, f"Welcome, {record['Name']}!"

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.get("StudentId"), "User logged out")
        self.current_user = None
        set_current_actor("anonymous")

    def is_admin(self):
        return bool(self.current_user) and int(self.current_user.get("IsAdmin", 0)) == 1

    def current_user_id(self):
        if self.current_user:
            return self.current_user.get("StudentId")
        return None


auth_service = AuthService()
