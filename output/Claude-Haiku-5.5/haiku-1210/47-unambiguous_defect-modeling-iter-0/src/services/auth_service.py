"""Authentication and session management."""
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        ok, error = validator.validate_student_id(student_id)
        if not ok:
            return False, "Invalid student ID or password."
        try:
            rows = db_manager.execute_query(
                "SELECT * FROM user WHERE StudentId = ?", (str(student_id).strip(),)
            )
        except DatabaseError as exc:
            log_error("login", str(exc))
            return False, "The system is temporarily unavailable. Please try again later."
        if not rows or rows[0]["Password"] != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", str(student_id).strip(), "invalid credentials")
            return False, "Invalid student ID or password."
        self.current_user = rows[0]
        role = "administrator" if self.is_admin() else "regular user"
        log_operation("LOGIN", rows[0], f"login successful as {role}")
        return True, f"Login successful. Welcome, {rows[0]['Name']} ({role})!"

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user, "logged out")
        self.current_user = None

    def is_admin(self):
        return bool(self.current_user) and int(self.current_user.get("IsAdmin") or 0) == 1

    def current_student_id(self):
        return self.current_user["StudentId"] if self.current_user else None

    def refresh_current_user(self):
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
        else:
            self.current_user = None


auth_service = AuthService()
