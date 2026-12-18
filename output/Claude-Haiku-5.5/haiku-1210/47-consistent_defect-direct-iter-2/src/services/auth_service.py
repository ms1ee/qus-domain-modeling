"""Authentication: login, logout and the currently logged-in user."""
import hmac

from utils.database import db_manager
from utils.encrypt import encryptor
from utils.errors import DatabaseError
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Authenticate a user. Returns (success, message)."""
        sid = (student_id or "").strip()
        ok, error = validator.validate_student_id(sid)
        if not ok:
            return False, error
        ok, error = validator.validate_password(password)
        if not ok:
            return False, error
        try:
            rows = db_manager.execute_query(
                "SELECT StudentId, Name, Password, IsAdmin, tel FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return False, "Login is temporarily unavailable (database error). Please try again."
        if not rows or not hmac.compare_digest(rows[0]["Password"], encryptor.md5_hash(password)):
            log_operation("LOGIN_FAILED", sid, "invalid student ID or password")
            return False, "Invalid student ID or password."
        record = rows[0]
        record.pop("Password", None)
        record["IsAdmin"] = int(record.get("IsAdmin") or 0)
        self.current_user = record
        log_operation("LOGIN", sid, f"login successful (administrator={bool(record['IsAdmin'])})")
        return True, f"Welcome, {record['Name']}!"

    def logout(self):
        """Clear the logged-in user."""
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user["StudentId"], "logout")
        self.current_user = None
        return True

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return bool(self.current_user and self.current_user.get("IsAdmin"))


auth_service = AuthService()
