"""Authentication: login, logout and the current session."""
import hmac

from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Holds the logged-in user. current_user is None when nobody is logged in."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Verify credentials against the MD5 hash. Returns (bool success, str message)."""
        student_id = (student_id or "").strip()
        ok, _ = validator.validate_student_id(student_id)
        if not ok:
            log_operation("login_failed", student_id, "malformed student ID")
            return False, "Invalid student ID or password."
        try:
            rows = db_manager.execute_query(
                "SELECT StudentId, Name, Password, IsAdmin, tel, CreateTime, UpdateTime "
                "FROM user WHERE StudentId = ?",
                (student_id,),
            )
        except DatabaseError:
            return False, "Login is temporarily unavailable due to a database error."
        if not rows:
            log_operation("login_failed", student_id, "unknown student ID")
            return False, "Invalid student ID or password."
        record = rows[0]
        if not hmac.compare_digest(str(record["Password"]), encryptor.md5_hash(password or "")):
            log_operation("login_failed", student_id, "wrong password")
            return False, "Invalid student ID or password."
        self.current_user = {key: value for key, value in record.items() if key != "Password"}
        log_operation("login", student_id, "success")
        return True, f"Login successful. Welcome, {record['Name']}!"

    def logout(self):
        """End the current session."""
        if self.current_user is not None:
            log_operation("logout", self.current_user["StudentId"], "session ended")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        """True when the logged-in user is an administrator."""
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1

    def current_actor(self):
        """Student ID of the logged-in user, or 'system' when nobody is logged in."""
        return self.current_user["StudentId"] if self.current_user else "system"


auth_service = AuthService()
