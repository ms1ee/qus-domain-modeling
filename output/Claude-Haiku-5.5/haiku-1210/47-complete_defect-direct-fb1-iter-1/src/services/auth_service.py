"""Login, logout and current-session tracking."""
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator


class AuthService:
    """Keeps the logged-in user for the current session."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return False, msg
        if password is None or str(password) == "":
            return False, "Password cannot be empty."
        sid = str(student_id).strip()
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return False, "Unable to access the database. Please try again later."
        if not rows:
            log_operation("LOGIN_FAILED", sid, "Unknown student ID")
            return False, "Invalid student ID or password."
        record = rows[0]
        if record["Password"] != encryptor.md5_hash(password):
            log_operation("LOGIN_FAILED", sid, "Wrong password")
            return False, "Invalid student ID or password."
        self.current_user = {key: value for key, value in record.items() if key != "Password"}
        log_operation("LOGIN", sid, "Login successful")
        return True, f"Welcome, {record['Name']}!"

    def logout(self):
        if self.current_user is not None:
            log_operation("LOGOUT", self.current_user, "Logout")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        if not self.current_user:
            return False
        try:
            return int(self.current_user.get("IsAdmin") or 0) == 1
        except (TypeError, ValueError) as exc:
            log_error("AUTH_ROLE", str(exc))
            return False


auth_service = AuthService()
