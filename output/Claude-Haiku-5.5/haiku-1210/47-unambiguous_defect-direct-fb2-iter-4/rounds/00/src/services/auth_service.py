"""Authentication and session management."""
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Holds the logged-in user and verifies credentials."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        ok, _ = validator.validate_student_id(student_id)
        if not ok or not password:
            return False, "Invalid student ID or password."
        sid = str(student_id).strip()
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return False, "Login is temporarily unavailable. Please try again later."
        if not rows or rows[0]["Password"] != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = rows[0]
        role = "administrator" if self.is_admin() else "regular user"
        log_operation("LOGIN", sid, f"success ({role})")
        return True, f"Login successful. Welcome, {rows[0]['Name']} ({role})."

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user["StudentId"], "session ended")
        self.current_user = None

    def is_logged_in(self) -> bool:
        return self.current_user is not None

    def is_admin(self) -> bool:
        if not self.current_user:
            return False
        return int(self.current_user.get("IsAdmin") or 0) == 1

    def current_student_id(self) -> str:
        return self.current_user["StudentId"] if self.current_user else "SYSTEM"


auth_service = AuthService()
