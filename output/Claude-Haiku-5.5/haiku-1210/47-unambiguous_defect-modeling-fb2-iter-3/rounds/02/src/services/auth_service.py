"""Authentication service: login, logout and current session state."""
from models.user import User
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Keeps track of the logged-in user."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Authenticate a user. Returns (bool success, str message)."""
        sid = "" if student_id is None else str(student_id).strip()
        ok, err = validator.validate_student_id(sid)
        if not ok:
            return False, err
        if not password:
            return False, "Password cannot be empty."
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return False, "Login is temporarily unavailable due to a database error."
        if not rows or rows[0]["Password"] != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        user = User.from_row(rows[0])
        self.current_user = user
        log_operation("LOGIN", user, "login successful")
        return True, f"Welcome, {user.name}! Role: {user.role_name}."

    def logout(self):
        """Clear the current session."""
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user, "logout")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and self.current_user.is_admin


auth_service = AuthService()
