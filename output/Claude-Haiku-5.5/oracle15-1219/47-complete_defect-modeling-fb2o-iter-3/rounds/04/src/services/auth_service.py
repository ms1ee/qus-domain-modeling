"""Authentication and session management."""
import hmac

from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Authenticate a user. Returns (success, message)."""
        valid, msg = validator.validate_student_id(student_id)
        if not valid:
            return False, msg
        valid, msg = validator.validate_password(password)
        if not valid:
            return False, msg
        sid = str(student_id).strip()
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        if not rows:
            log_operation("login_failed", sid, "unknown student ID")
            return False, "Invalid student ID or password."
        user = rows[0]
        if not hmac.compare_digest(str(user["Password"]), encryptor.md5_hash(password)):
            log_operation("login_failed", sid, "wrong password")
            return False, "Invalid student ID or password."
        self.current_user = user
        role = "administrator" if self.is_admin() else "regular user"
        log_operation("login", sid, f"role={role}")
        return True, f"Login successful. Welcome, {user['Name']} ({role})."

    def logout(self):
        if self.current_user is not None:
            log_operation("logout", self.actor_id(), "session ended")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1

    def actor_id(self):
        return self.current_user["StudentId"] if self.current_user else "system"


auth_service = AuthService()
