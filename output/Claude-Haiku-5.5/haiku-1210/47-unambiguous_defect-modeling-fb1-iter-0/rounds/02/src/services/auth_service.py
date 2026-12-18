"""Authentication and session management."""
import hmac

from models.entities import User
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Authenticate a user. Returns (success, message)."""
        sid = "" if student_id is None else str(student_id).strip()
        if not sid or not password:
            return False, "Student ID and password are required."
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError as exc:
            log_error("login", str(exc))
            return False, "Login is unavailable due to a database error. Please try again later."
        if not rows or not hmac.compare_digest(rows[0]["Password"], encryptor.md5_hash(password)):
            log_operation("login_failed", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        user = User.from_row(rows[0])
        self.current_user = user
        log_operation("login", sid, f"role={user.role_name}")
        return True, f"Login successful. Welcome, {user.name}! ({user.role_name})"

    def logout(self):
        if self.current_user is not None:
            log_operation("logout", self.current_user.student_id, "session ended")
        self.current_user = None

    def is_admin(self):
        return self.current_user is not None and bool(self.current_user.is_admin)

    def is_logged_in(self):
        return self.current_user is not None


auth_service = AuthService()
