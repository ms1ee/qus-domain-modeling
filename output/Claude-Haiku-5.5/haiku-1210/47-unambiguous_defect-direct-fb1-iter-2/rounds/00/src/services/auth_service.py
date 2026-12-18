"""Authentication and session management."""
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        student_id = (student_id or "").strip()
        valid, _ = validator.validate_student_id(student_id)
        if not valid or not password:
            return False, "Invalid student ID or password."
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (student_id,))
        if not rows:
            log_operation("LOGIN_FAILED", student_id, "unknown student ID")
            return False, "Invalid student ID or password."
        user = rows[0]
        if user["Password"] != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", student_id, "password mismatch")
            return False, "Invalid student ID or password."
        self.current_user = user
        role = "administrator" if self.is_admin() else "regular user"
        log_operation("LOGIN", student_id, f"role={role}")
        return True, f"Login successful. Welcome, {user['Name']}!"

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user["StudentId"], "session ended")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1

    def current_student_id(self):
        return self.current_user["StudentId"] if self.current_user else None

    def current_actor(self):
        """Identifier used in logs for the operation's initiator."""
        return self.current_user["StudentId"] if self.current_user else "SYSTEM"

    def refresh_current_user(self):
        if self.current_user is None:
            return
        rows = db_manager.execute_query(
            "SELECT * FROM user WHERE StudentId = ?", (self.current_user["StudentId"],)
        )
        if rows:
            self.current_user = rows[0]


auth_service = AuthService()
