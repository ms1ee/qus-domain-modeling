"""Login session management."""
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.errors import DatabaseError
from utils.logger import log_operation, log_error
from utils.validators import validator


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        """Authenticate a user. Returns (success, message)."""
        ok, err = validator.validate_student_id(student_id)
        if not ok:
            return False, err
        if not password:
            return False, "Password cannot be empty."
        sid = student_id.strip()
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError as exc:
            return False, str(exc)
        user = rows[0] if rows else None
        if user is None or user["Password"] != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", sid, "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = user
        role = "administrator" if user["IsAdmin"] else "regular user"
        log_operation("LOGIN", sid, f"login success as {role}")
        return True, f"Welcome, {user['Name']}!"

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user["StudentId"], "logout")
        self.current_user = None
        return True

    def refresh_current_user(self):
        """Reload the logged-in user's record from the database."""
        if self.current_user is None:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?",
                                            (self.current_user["StudentId"],))
        except DatabaseError as exc:
            log_error("REFRESH_USER", str(exc))
            return self.current_user
        if rows:
            self.current_user = rows[0]
        else:
            self.current_user = None
        return self.current_user

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and bool(self.current_user["IsAdmin"])

    def current_actor(self):
        return self.current_user["StudentId"] if self.current_user else "system"


auth_service = AuthService()
