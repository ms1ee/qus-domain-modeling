"""Authentication service: login, logout and current session state."""
import hmac

from models.user import User
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Authenticate a user. Returns (success, message)."""
        try:
            sid = "" if student_id is None else str(student_id).strip()
            ok, msg = validator.validate_student_id(sid)
            if not ok:
                return False, msg
            if not password:
                return False, "Password cannot be empty."
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
            if not rows:
                log_operation("user login failed", sid, "unknown student ID")
                return False, "Invalid student ID or password."
            user = User.from_row(rows[0])
            if not hmac.compare_digest(user.password, encryptor.md5_hash(password)):
                log_operation("user login failed", sid, "wrong password")
                return False, "Invalid student ID or password."
            self.current_user = user
            role = "administrator" if user.is_administrator else "regular user"
            log_operation("user login", user.student_id, f"role={role}")
            return True, f"Welcome, {user.name}! You are logged in as a {role}."
        except Exception as exc:
            log_error("login", f"{type(exc).__name__}: {exc}")
            return False, "Login is temporarily unavailable. Please try again later."

    def logout(self):
        if self.current_user is not None:
            log_operation("user logout", self.current_user.student_id, "logged out")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user.is_administrator

    def refresh_current_user(self):
        """Reload the logged-in user's record from the database."""
        if self.current_user is None:
            return
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?",
                                            (self.current_user.student_id,))
            self.current_user = User.from_row(rows[0]) if rows else None
        except Exception as exc:
            log_error("refresh user", f"{type(exc).__name__}: {exc}")


auth_service = AuthService()
