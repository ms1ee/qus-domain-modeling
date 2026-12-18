"""Authentication: login, logout and current session state."""

from models.entities import User
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password) -> tuple:
        """Authenticate a user against the MD5 password hash."""
        sid = (student_id or "").strip()
        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return False, msg
        if not password:
            return False, "Password cannot be empty."
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return False, "Login is unavailable because the database cannot be accessed."
        if not rows or rows[0]["Password"] != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        user = User.from_row(rows[0])
        self.current_user = user
        log_operation("LOGIN", user.studentId, f"role={user.role}")
        return True, f"Welcome, {user.name}! Role: {user.role}."

    def logout(self) -> None:
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.studentId, "session ended")
        self.current_user = None

    def is_logged_in(self) -> bool:
        return self.current_user is not None

    def is_admin(self) -> bool:
        return self.current_user is not None and self.current_user.is_admin

    def operator_id(self) -> str:
        return self.current_user.studentId if self.current_user else "system"


auth_service = AuthService()
