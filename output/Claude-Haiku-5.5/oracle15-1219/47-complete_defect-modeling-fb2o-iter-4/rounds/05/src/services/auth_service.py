"""Authentication service: login, logout and the current session."""
import hmac

from models.entities import User
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.errors import DatabaseError
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Manages the logged-in session."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Authenticate a user. Returns (bool success, str message)."""
        ok, message = validator.validate_student_id(student_id)
        if not ok:
            return False, message
        if password is None or str(password) == "":
            return False, "Password cannot be empty."
        sid = str(student_id).strip()
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError as exc:
            return False, str(exc)
        if not rows:
            log_operation("login_failed", sid, "unknown account")
            return False, "Invalid student ID or password."
        user = User.from_row(rows[0])
        expected = (user.password or "").encode("utf-8")
        provided = encryptor.md5_hash(password).encode("utf-8")
        if not hmac.compare_digest(expected, provided):
            log_operation("login_failed", sid, "wrong password")
            return False, "Invalid student ID or password."
        self.current_user = user
        role = "administrator" if user.is_admin else "regular user"
        log_operation("login", sid, f"role={role}")
        return True, f"Login successful. Welcome, {user.name}!"

    def logout(self):
        """End the current session."""
        if self.current_user is not None:
            log_operation("logout", self.current_user.studentId, "session ended")
        self.current_user = None

    def is_logged_in(self) -> bool:
        return self.current_user is not None


auth_service = AuthService()
