"""Authentication service: login, logout and the current session."""
import hmac

from models.user import User
from utils.database import db_manager, db_safe
from utils.encrypt import encryptor
from utils.logger import log_operation


class AuthService:
    def __init__(self):
        self.current_user = None

    @db_safe((False, "Login failed because of a database error."))
    def login(self, student_id, password):
        student_id = (student_id or "").strip()
        if not student_id or password is None:
            return False, "Student ID and password are required."
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (student_id,))
        if not rows:
            log_operation("login_failed", student_id, "unknown student ID")
            return False, "Invalid student ID or password."
        user = User.from_row(rows[0])
        if not hmac.compare_digest(user.password, encryptor.md5_hash(password)):
            log_operation("login_failed", student_id, "wrong password")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("login", student_id, f"login success as {user.role_name}")
        return True, f"Welcome, {user.name}! (Role: {user.role_name})"

    def logout(self):
        if self.current_user is not None:
            log_operation("logout", self.current_user.student_id, "logout")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return bool(self.current_user and self.current_user.is_administrator)

    @db_safe(None)
    def refresh_current_user(self):
        if self.current_user is None:
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?",
                                        (self.current_user.student_id,))
        if rows:
            self.current_user = User.from_row(rows[0])
        return self.current_user


auth_service = AuthService()


def current_actor_id():
    """Return the logged-in student ID for logging, or 'anonymous'."""
    if auth_service.current_user is not None:
        return auth_service.current_user.student_id
    return "anonymous"
