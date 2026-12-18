"""Authentication and session management."""
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class AuthService:
    """Handles login/logout and tracks the currently logged-in user."""

    def __init__(self):
        self.current_user = None
        # True once an explicit logout has happened; used to reject borrowing after logout.
        self.session_ended = False

    def login(self, student_id, password):
        """Authenticate a user. Returns (bool success, str message)."""
        valid, error = validator.validate_student_id(student_id)
        if not valid:
            return False, error
        if not password:
            return False, "Password cannot be empty."
        sid = str(student_id).strip()
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return False, "Login is unavailable due to a database error. Please try again later."
        from utils.encrypt import encryptor as _enc
        if not rows or rows[0]["Password"] != _enc.md5_hash(password):
            log_operation("LOGIN_FAILED", sid, "Invalid credentials")
            return False, "Invalid student ID or password."
        user = rows[0]
        self.current_user = user
        self.session_ended = False
        log_operation("LOGIN", sid, "Login successful")
        role = "administrator" if self.is_admin() else "regular user"
        return True, f"Welcome, {user['Name']}! You are logged in as {role}."

    def logout(self):
        """End the current session."""
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user["StudentId"], "Logout")
        self.current_user = None
        self.session_ended = True

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1

    def operator_id(self):
        """Student ID of the logged-in user for audit logs ('system' when nobody is logged in)."""
        return self.current_user["StudentId"] if self.current_user else "system"

    def refresh_current_user(self):
        """Reload the current user's record from the database."""
        if self.current_user is None:
            return
        try:
            rows = db_manager.execute_query(
                "SELECT * FROM user WHERE StudentId = ?", (self.current_user["StudentId"],)
            )
        except DatabaseError:
            return
        if rows:
            self.current_user = rows[0]


auth_service = AuthService()
