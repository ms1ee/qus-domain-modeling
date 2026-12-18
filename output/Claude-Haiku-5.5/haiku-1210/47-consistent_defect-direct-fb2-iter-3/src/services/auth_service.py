"""Authentication service: login, logout and the current session."""
from services.user_service import public_user
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator

GENERIC_FAILURE = "Invalid student ID or password."


class AuthService:
    """Keeps the logged-in user in ``current_user`` (None when logged out)."""

    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        sid = "" if student_id is None else str(student_id).strip()
        ok, error = validator.validate_student_id(sid)
        if not ok:
            return False, error
        pw = "" if password is None else str(password)

        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        if not rows:
            log_operation("login_failed", sid, "unknown student ID")
            return False, GENERIC_FAILURE
        row = rows[0]
        if row["Password"] != encryptor.md5_hash(pw):
            log_operation("login_failed", sid, "incorrect password")
            return False, GENERIC_FAILURE

        self.current_user = public_user(row)
        log_operation("login", sid, "login successful")
        return True, f"Welcome, {row['Name']}!"

    def logout(self):
        if self.current_user is not None:
            log_operation("logout", self.current_user["StudentId"], "logged out")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return self.current_user is not None and int(self.current_user.get("IsAdmin") or 0) == 1

    def current_student_id(self):
        return self.current_user["StudentId"] if self.current_user else None


auth_service = AuthService()
