"""Login session management."""
from models.entities import User
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation


class AuthService:
    """Holds the currently logged-in user (current_user is None when logged out)."""

    def __init__(self):
        self.current_user = None

    def _find_user(self, student_id):
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (student_id,))
        except DatabaseError:
            return None
        return User.from_row(rows[0]) if rows else None

    def login(self, student_id, password):
        """Authenticate a user. Returns (success, message)."""
        student_id = (student_id or "").strip()
        if not student_id or not password:
            return False, "Student ID and password are required."
        user = self._find_user(student_id)
        if user is None or user.password_hash != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", student_id, "Invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("LOGIN", user.student_id, f"{user.role_name} logged in")
        return True, f"Login successful. Welcome, {user.name}!"

    def logout(self):
        """Log out the current user."""
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user.student_id, "User logged out")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and bool(self.current_user.is_admin)

    def actor_id(self):
        """Identifier of the operator for audit logs."""
        return self.current_user.student_id if self.current_user is not None else "anonymous"


auth_service = AuthService()
