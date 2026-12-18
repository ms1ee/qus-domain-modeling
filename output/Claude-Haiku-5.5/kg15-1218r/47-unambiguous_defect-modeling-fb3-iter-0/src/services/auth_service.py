"""Authentication and session management."""

import hmac

from models.user import User
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation


class AuthService:
    def __init__(self):
        self.current_user = None
        # True once a session has been ended by logout(); borrowing then requires a new login.
        self.session_closed = False

    def login(self, student_id, password):
        sid = (student_id or "").strip()
        if not sid or not password:
            return False, "Student ID and password are required."
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError as exc:
            return False, str(exc)
        if not rows:
            log_operation("LOGIN_FAILED", sid, "unknown student ID")
            return False, "Invalid student ID or password."
        user = User.from_row(rows[0])
        if not hmac.compare_digest(user.password, encryptor.md5_hash(password)):
            log_operation("LOGIN_FAILED", sid, "wrong password")
            return False, "Invalid student ID or password."
        self.current_user = user
        self.session_closed = False
        log_operation("LOGIN", sid, f"role={user.role_name}")
        return True, f"Login successful. Welcome, {user.name} ({user.role_name})!"

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.student_id, "session ended")
        self.current_user = None
        self.session_closed = True

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user.is_administrator

    def current_student_id(self):
        return self.current_user.student_id if self.current_user is not None else None


auth_service = AuthService()
