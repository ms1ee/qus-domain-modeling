"""Login, logout and current-session state."""
from models.entities import User
from utils.database import db_manager, DatabaseError
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator

GENERIC_LOGIN_ERROR = "Invalid student ID or password."


class AuthService:
    def __init__(self):
        self.current_user = None

    def _load_user(self, student_id):
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (student_id,))
        except DatabaseError:
            return None
        return User.from_row(rows[0]) if rows else None

    def login(self, student_id, password):
        """Authenticate a user. Returns (success, message)."""
        sid = (student_id or "").strip()
        if not validator.validate_student_id(sid)[0] or not validator.validate_password(password)[0]:
            log_operation("LOGIN_FAILED", sid or "unknown", "malformed credentials")
            return False, GENERIC_LOGIN_ERROR
        user = self._load_user(sid)
        if user is None or user.password.lower() != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", sid, "invalid credentials")
            return False, GENERIC_LOGIN_ERROR
        self.current_user = user
        log_operation("LOGIN", sid, f"success role={user.role_name}")
        return True, f"Login successful. Welcome, {user.name}! ({user.role_name})"

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.studentId, "logged out")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and bool(self.current_user.isAdmin)

    def actor_id(self):
        return self.current_user.studentId if self.current_user else "system"

    def refresh(self):
        """Reload the current user from the database (after privilege or data changes)."""
        if self.current_user is None:
            return
        reloaded = self._load_user(self.current_user.studentId)
        self.current_user = reloaded


auth_service = AuthService()
