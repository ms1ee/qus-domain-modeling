"""Authentication and session management."""

from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Verify credentials. Returns (success, message)."""
        sid = "" if student_id is None else str(student_id).strip()
        ok, error = validator.validate_student_id(sid)
        if not ok:
            return False, error
        if not password:
            return False, "Password cannot be empty."
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return False, "The database is unavailable. Please try again later."

        if not rows or rows[0]["Password"] != encryptor.md5_hash(password):
            log_operation("login_failed", sid, "invalid credentials")
            return False, "Invalid student ID or password."

        user = {key: value for key, value in rows[0].items() if key != "Password"}
        self.current_user = user
        role = "administrator" if self.is_admin() else "regular user"
        log_operation("login", sid, f"role={role}")
        return True, f"Login successful. Welcome, {user['Name']}!"

    def logout(self):
        if self.current_user is not None:
            log_operation("logout", self.current_user["StudentId"], "session ended")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1


auth_service = AuthService()
