"""Login, logout and current-session management."""
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import clean_text, validator


class AuthService:
    def __init__(self):
        self.current_user = None

    def login(self, student_id, password):
        sid = clean_text(student_id)
        ok, _msg = validator.validate_student_id(sid)
        if not ok:
            return False, "Invalid student ID or password."
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        if not rows:
            log_operation("login_failed", sid, "unknown student ID")
            return False, "Invalid student ID or password."
        user = rows[0]
        if user["Password"] != encryptor.md5_hash(password):
            log_operation("login_failed", sid, "wrong password")
            return False, "Invalid student ID or password."
        self.current_user = user
        log_operation("login", sid, "login successful")
        return True, f"Welcome, {user['Name']}!"

    def logout(self):
        if self.current_user is not None:
            log_operation("logout", self.current_user["StudentId"], "logged out")
        self.current_user = None

    def is_logged_in(self):
        return self.current_user is not None

    def is_admin(self):
        return bool(self.current_user and int(self.current_user.get("IsAdmin") or 0))

    def refresh_current_user(self):
        if self.current_user is None:
            return
        rows = db_manager.execute_query(
            "SELECT * FROM user WHERE StudentId = ?", (self.current_user["StudentId"],)
        )
        if rows:
            self.current_user = rows[0]


auth_service = AuthService()
